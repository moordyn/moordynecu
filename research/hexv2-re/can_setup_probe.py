"""USB-only CAN setup probe, with no vehicle frame transmission.

Protocol reference: https://git.010.ee/Alex/vcds/src/branch/master/docs/usb-protocol.md
Run with the OBD connector disconnected. No flash/configuration writes.
"""
import argparse
import functools
import operator
import secrets
import struct
import time

MASK = 0xffffffff
KEY = (0xA94D8185, 0xB99D1155, 0xC9EDA125, 0xD93D31F5)
ACK = bytes.fromhex("4D 04 FE B7")


def xor_checksum(data):
    return functools.reduce(operator.xor, data, 0)


def packet(payload):
    body = bytes((0x53, len(payload) + 3)) + payload
    return body + bytes((xor_checksum(body),))


def tea(block, key=KEY):
    a, b = struct.unpack("<2I", block)
    s = 0
    for _ in range(32):
        s = (s + 0x9e3779b9) & MASK
        a = (a + (((b << 4) + key[0]) ^ (b + s) ^ ((b >> 5) + key[1]))) & MASK
        b = (b + (((a << 4) + key[2]) ^ (a + s) ^ ((a >> 5) + key[3]))) & MASK
    return struct.pack("<2I", a, b)


def session_payload(iv, state):
    if len(iv) != 8 or len(state) != 16:
        raise ValueError("Invalid IV or state size")
    previous = iv
    ciphertext = b""
    for offset in (0, 8):
        previous = tea(bytes(a ^ b for a, b in zip(previous, state[offset:offset+8])))
        ciphertext += previous
    return bytes((0xb6, 2)) + iv + ciphertext


def commands(selector, iv, state):
    yield bytes((0xb0,))
    yield bytes((0xb1,))
    yield bytes((0xb2, selector, 0xb8, 5))
    for bank in range(2):
        yield bytes((0xb3, bank, 0, 0, 0, 0))
    for index in range(6):
        yield bytes((0xb4, index, 0, 0, 0, 0))
    yield bytes((0xb5, 0, 0x64))
    yield bytes((0xb5, 1, 0x60))
    yield session_payload(iv, state)
    yield bytes((0xa0,))


def selftest():
    assert tea(bytes(8), (0, 0, 0, 0)) == struct.pack("<2I", 0x41ea3a0a, 0x94baa940)
    assert packet(bytes((0xb0,))) == bytes.fromhex("53 04 B0 E7")
    sequence = list(commands(0, bytes(8), bytes(16)))
    assert len(sequence) == 15
    assert len(sequence[-2]) == 26
    assert all(xor_checksum(packet(c)) == 0 for c in sequence)
    print("Offline self-test passed")


def exchange(ftdi, payload):
    request = packet(payload)
    if ftdi.write_data(request) != len(request):
        raise RuntimeError("Short USB write; stop and reconnect")
    time.sleep(0.3)
    head = bytes(ftdi.read_data_bytes(2, 10))
    if len(head) != 2 or head[0] != 0x4d or not 4 <= head[1] <= 48:
        raise RuntimeError("Invalid or absent response header: " + head.hex(" "))
    reply = head + bytes(ftdi.read_data_bytes(head[1]-2, 10))
    if len(reply) != head[1] or xor_checksum(reply):
        raise RuntimeError("Invalid response frame: " + reply.hex(" "))
    label = "B6 session setup" if payload[0] == 0xb6 else payload.hex(" ").upper()
    print(label + ":", reply.hex(" ").upper(), flush=True)
    if reply != ACK:
        raise RuntimeError("Unexpected response; stop and reconnect")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--selftest", action="store_true")
    p.add_argument("--usb-only", action="store_true", help="Confirm OBD disconnected")
    p.add_argument("--selector", type=int, choices=(0, 1), default=0)
    args = p.parse_args()
    selftest()
    if args.selftest:
        return
    if not args.usb_only:
        p.error("Disconnect OBD and explicitly pass --usb-only")
    from pyftdi.ftdi import Ftdi
    Ftdi.add_custom_product(0x0403, 0xFA24, "hexusb")
    f = Ftdi()
    f.open_from_url("ftdi://ftdi:hexusb/1")
    try:
        f.set_baudrate(115200)
        f.set_line_property(8, 1, "N")
        f.set_dtr(False)
        f.set_rts(False)
        f.purge_buffers()
        count = 0
        for cmd in commands(args.selector, secrets.token_bytes(8), secrets.token_bytes(16)):
            exchange(f, cmd)
            count += 1
        print(f"Setup/cleanup acknowledgments: {count}/15")
        print("No CAN data frames transmitted; physical bus untested")
    finally:
        f.close()


if __name__ == "__main__":
    main()

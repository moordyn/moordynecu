"""Read-only USB probe for the ATmega162 HEX-USB-style adapter.

Run without a vehicle attached. No arbitrary command, reset, update, EEPROM
write, bootloader entry or vehicle transmit operation is exposed.
"""
import argparse
import functools
import hashlib
import json
import operator
from pathlib import Path
import time


def xor(data):
    return functools.reduce(operator.xor, data, 0)


def packet(payload):
    frame = bytes([0x53, len(payload) + 3]) + payload
    return frame + bytes([xor(frame)])


def validate(frame, opcode):
    if len(frame) < 4 or frame[0] != 0x4D or len(frame) != frame[1] or xor(frame):
        raise ValueError("Invalid HC response: " + frame.hex(" "))
    if frame[2] not in (opcode, 0xFF):
        raise ValueError("Unexpected response: " + frame.hex(" "))
    return frame


def query(ftdi, payload):
    ftdi.write_data(packet(payload))
    time.sleep(0.3)
    header = bytes(ftdi.read_data_bytes(2, 10))
    if len(header) != 2 or header[0] != 0x4D or not 4 <= header[1] <= 48:
        raise ValueError("Missing or invalid response header: " + header.hex(" "))
    return validate(header + bytes(ftdi.read_data_bytes(header[1]-2, 10)), payload[0])


def selftest():
    assert packet(bytes([2])) == bytes.fromhex("53 04 02 55")
    assert packet(bytes([0x82])) == bytes.fromhex("53 04 82 D5")
    assert validate(bytes.fromhex("4D 07 02 01 60 46 6F"), 2)
    assert validate(bytes.fromhex("4D 05 0D 02 47"), 0x0D)
    try:
        validate(bytes.fromhex("4D 05 0D 02 46"), 0x0D)
    except ValueError:
        pass
    else:
        raise AssertionError("Corrupt checksum accepted")
    print("Offline self-test passed")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--selftest", action="store_true")
    p.add_argument("--backup", type=Path, help="Save private local configuration backup")
    args = p.parse_args()
    if args.selftest:
        selftest()
        return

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
        for label, opcode in (("VERSION", 2), ("BOOT STATE", 0x0D), ("K-LINE STATUS", 0x82)):
            result = query(f, bytes([opcode]))
            print(label + ":", result.hex(" ").upper())
        if args.backup:
            pages = []
            for pass_number in range(2):
                current = [query(f, bytes([0x0B, i, 0])) for i in range(8)]
                if any(len(frame) != 44 or frame[2] != 0x0B for frame in current):
                    raise ValueError("Unexpected configuration response")
                pages.append(current)
            matching = pages[0] == pages[1]
            payloads = [[frame[3:-1] for frame in capture] for capture in pages]
            differences = [
                [offset for offset, (a, b) in enumerate(zip(first, second)) if a != b]
                for first, second in zip(*payloads)
            ]
            record = {
                "description": "Opaque configuration captures; not a restorable flash or EEPROM backup",
                "matching": matching,
                "captures": [
                    {
                        "sha256_payload": hashlib.sha256(b"".join(payload)).hexdigest(),
                        "pages": {str(i): frame.hex() for i, frame in enumerate(capture)},
                    }
                    for capture, payload in zip(pages, payloads)
                ],
                "changed_offsets": {str(i): offsets for i, offsets in enumerate(differences)},
            }
            with args.backup.open("x", encoding="utf-8") as out:
                json.dump(record, out, indent=2)
            print("Validated configuration frames: 16/16")
            print("Matching captures:", matching)
            for i, offsets in enumerate(differences):
                print(f"PAGE {i}: {len(offsets)}/40 payload bytes changed")
            print("Saved private local captures:", args.backup)
            if not matching:
                print("WARNING: non-repeatable data; not a verified restorable backup")
    finally:
        f.close()


if __name__ == "__main__":
    main()

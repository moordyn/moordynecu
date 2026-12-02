"""GF01 R7 host library: USB transport, firmware session, CAN link, ISO-TP.

Firmware R7 is a generic CAN transport. ECU protocols (ISO-TP, OBD/KWP2000,
CCP) live here on the host. Nothing in this module writes ECU memory.
"""
import secrets, struct, time
from dataclasses import dataclass
from host_codec import Frame as Wire, Parser, encode

VERSION = 7
LISTEN, NORMAL, LOOPBACK = 1, 2, 3
STATUS = {0: "ok", 1: "refused", 2: "spi fault", 3: "timeout", 4: "tx error", 5: "register verify"}
APP_SIZE = 0x3c00


class LinkError(RuntimeError):
    pass


def check(ok, message):
    if not ok:
        raise LinkError(message)


@dataclass(frozen=True)
class CanFrame:
    identifier: int
    extended: bool
    rtr: bool
    data: bytes


class UsbPort:
    """FTDI FT232R at 115200 8N1 (divisor 0x001a), latency 2 ms. Same settings
    as the R5/R6 tools that were verified on the adapter."""
    def __init__(self, serial="RT000001"):
        import usb.core, libusb_package
        self.usb = usb.core
        found = list(usb.core.find(find_all=True, idVendor=0x0403, idProduct=0xfa24,
                                   backend=libusb_package.get_libusb1_backend()))
        check(len(found) == 1, f"expected exactly one adapter, found {len(found)}")
        self.d = found[0]
        check(self.d.serial_number == serial, "unexpected adapter serial")
        self.old_latency = self.d.ctrl_transfer(0xc0, 10, 0, 1, 1)[0]
        self.reconnect()

    def reconnect(self):
        self.d.ctrl_transfer(0x40, 3, 0x001a, 0, b"")
        self.d.ctrl_transfer(0x40, 4, 8, 1, b"")
        self.d.ctrl_transfer(0x40, 9, 2, 1, b"")
        self.d.ctrl_transfer(0x40, 0, 1, 1, b"")
        self.d.ctrl_transfer(0x40, 0, 2, 1, b"")

    def close(self):
        self.d.ctrl_transfer(0x40, 9, self.old_latency, 1, b"")

    def exchange(self, wire, timeout=1.0):
        check(self.d.write(0x02, wire, timeout=1000) == len(wire), "short USB write")
        p = Parser(); out = bytearray(); end = time.monotonic() + timeout
        while time.monotonic() < end:
            try:
                raw = bytes(self.d.read(0x81, 64, timeout=50))
            except self.usb.USBTimeoutError:
                continue
            check(len(raw) >= 2 and not raw[1] & 0x1e, f"FTDI line status {raw[:2].hex()}")
            out.extend(raw[2:])
            frames = p.feed(raw[2:])
            check(not p.errors and len(out) <= 90, f"malformed reply {bytes(out).hex()}")
            if frames:
                check(len(frames) == 1 and not p.body and not p.escape, "extra reply bytes")
                return bytes(out)
        raise LinkError("adapter response timeout (no replay)")


class Session:
    """One request in flight. Any protocol error stops the session; open a new
    one (identity first) to continue. Never replays a request."""
    def __init__(self, exchange):
        self.exchange = exchange
        self.seq = secrets.randbelow(0x7fffffff)
        self.identified = False
        self.ticket = None

    def call(self, kind, payload=b""):
        check(kind == 1 or self.identified, "identity required first")
        seq = self.seq; self.seq = (self.seq + 1) & 0xffffffff
        raw = self.exchange(encode(Wire(kind, seq, bytes(payload))))
        p = Parser(); frames = p.feed(raw)
        check(len(frames) == 1 and not p.errors, "bad reply framing")
        f = frames[0]
        check(f.seq == seq, f"reply sequence {f.seq} != {seq}")
        if f.kind == 0xff:
            raise LinkError(f"firmware rejected command {kind}: error {f.payload.hex()}")
        check(f.kind == kind | 0x80, f"reply kind {f.kind:#x} for {kind}")
        return f.payload

    # --- adapter management -------------------------------------------------
    def identify(self):
        ident = self.call(1)
        check(ident == b"GF01" + bytes([VERSION]), f"unexpected identity {ident!r}")
        self.identified = True
        caps = self.call(4)
        check(len(caps) == 10 and caps[0] == VERSION and caps[1] == 32, f"capabilities {caps.hex()}")
        return ident

    def diagnostics(self):
        d = struct.unpack("<BBBB7I", self.call(5))
        return dict(reset_flags=d[0], requested_reset=d[1], controller_ok=d[2], link_fault=d[3],
                    ticks=d[4], controller_resets=d[5], uart_errors=d[6], parser_errors=d[7],
                    hw_overflow=d[8], sw_overflow=d[9], spi_errors=d[10])

    def healthy(self):
        d = self.diagnostics()
        check(d["controller_ok"] == 1 and d["link_fault"] == 0 and not any(
            d[k] for k in ("uart_errors", "parser_errors", "spi_errors")), f"adapter unhealthy: {d}")
        return d

    def registers(self):
        r = self.call(9)
        check(len(r) == 16, "register snapshot length")
        names = ("CANSTAT", "CANCTRL", "TEC", "REC", "CNF3", "CNF2", "CNF1", "CANINTE", "CANINTF",
                 "EFLG", "TXB0CTRL", "TXB1CTRL", "TXB2CTRL", "RXB0CTRL", "RXB1CTRL")
        return dict(ok=r[0], **{n: r[i + 1] for i, n in enumerate(names)})

    def readback(self):
        return b"".join(self.call(10, struct.pack("<H", a))[2:] for a in range(0, APP_SIZE, 30))

    def _ticketed(self, kind):
        token = secrets.randbelow(0xffffffff) + 1
        check(self.call(6, struct.pack("<I", token)) == struct.pack("<I", token), "ticket echo")
        return self.call(kind, struct.pack("<I", token))

    def controller_reset(self):
        r = self._ticketed(7)
        check(r[0] == 1, f"controller reset failed: {r.hex()}")
        return r

    def watchdog_reset(self):
        check(self._ticketed(8) == b"\x01", "watchdog reset refused")
        self.identified = False

    # --- CAN link -----------------------------------------------------------
    def open(self, mode, rx_id=0, mask=0x7ff):
        p = struct.pack("<BHHBBB", mode, rx_id, mask, 0, 0, 0x5a if mode == NORMAL else 0)
        self.pending_frames = []
        r = self.call(15, p)
        check(r[0] == 0 and r[1] == mode, f"CAN open failed: {STATUS.get(r[0], r[0])}, state {r[1]}")

    def close(self):
        self.pending_frames = []
        r = self.call(16)
        check(r[0] == 0 and r[1] == 0, f"CAN close failed: {STATUS.get(r[0], r[0])}")

    def send(self, identifier, data):
        data = bytes(data)
        check(len(data) <= 8, "classic CAN payload")
        r = self.call(17, struct.pack("<HB", identifier, len(data)) + data.ljust(8, b"\0"))
        # R7 firmware reports status 4 whenever TXB0CTRL bits 6:4 are nonzero. On a busy
        # vehicle bus MLOA (0x20) stays latched after a lost-arbitration attempt even though
        # automatic retransmission then succeeded (DS20001801: MLOA clears only when TXREQ is
        # set again). Delivered = TXREQ clear, no ABTF/TXERR, TX0IF set. Seen on the car 2026-12-02.
        if r[0] == 4 and r[1] & 0x78 == 0x20 and r[5] & 0x04:
            self.lost_arbitration = getattr(self, "lost_arbitration", 0) + 1
            return r
        if r[0]:
            raise LinkError(f"CAN send {identifier:#x} {STATUS.get(r[0], r[0])}: TXB0CTRL={r[1]:02x} "
                            f"EFLG={r[2]:02x} TEC={r[3]} REC={r[4]} CANINTF={r[5]:02x}")
        return r

    def recv(self):
        """Returns (frames, state). Raises on any overflow: a dropped frame
        must never be silently skipped in an ISO-TP or CCP exchange."""
        r = self.call(18)
        state, n, left, hw, sw, eflg = r[:6]
        check(len(r) == 6 + 11 * n and n <= 2, "recv payload length")
        check(not state & 0x80, f"link fault (EFLG {eflg:02x})")
        check(hw == 0 and sw == 0, f"CAN receive overflow: hardware {hw}, software {sw}")
        frames = []
        for k in range(n):
            w = r[6 + 11 * k: 17 + 11 * k]
            ident = w[0] | (w[1] << 8)
            frames.append(CanFrame(ident & 0x7ff, bool(ident & 0x8000), bool(ident & 0x4000),
                                   w[3:3 + min(w[2], 8)]))
        return frames, dict(state=state, pending=left, eflg=eflg)


class IsoTP:
    """ISO 15765-2 normal addressing, 8-byte padded frames, one peer.
    Receive: host sends FC with BS=0 and STmin (default 3 ms) so the ECU
    streams at a rate the 115200 link drains without overflow; overflow is
    detected by the firmware and raised, never ignored."""
    def __init__(self, s, tx_id=0x7e0, rx_id=0x7e8, timeout=2.0, stmin_ms=3, pad=0x00):
        self.s, self.tx_id, self.rx_id, self.timeout = s, tx_id, rx_id, timeout
        self.stmin = stmin_ms; self.pad = pad; self.pending = []

    def _frame(self, end):
        while True:
            if self.pending:
                return self.pending.pop(0)
            frames, _ = self.s.recv()
            self.pending.extend(f.data for f in frames if f.identifier == self.rx_id and not f.extended)
            if not self.pending:
                if time.monotonic() > end:
                    raise TimeoutError("ISO-TP receive timeout")

    def _send8(self, p):
        self.s.send(self.tx_id, bytes(p).ljust(8, bytes([self.pad])))

    def send(self, payload):
        p = bytes(payload)
        check(1 <= len(p) <= 4095, "ISO-TP length")
        if len(p) <= 7:
            return self._send8(bytes([len(p)]) + p)
        self._send8(bytes([0x10 | len(p) >> 8, len(p) & 255]) + p[:6])
        pos, seq = 6, 1
        bs, st = self._flow()
        sent = 0
        while pos < len(p):
            if st:
                time.sleep(st)
            self._send8(bytes([0x20 | seq]) + p[pos:pos + 7])
            pos += 7; seq = (seq + 1) & 15; sent += 1
            if pos < len(p) and bs and sent == bs:
                bs, st = self._flow(); sent = 0

    def _flow(self):
        end = time.monotonic() + self.timeout; waits = 0
        while True:
            f = self._frame(end)
            check(len(f) >= 3 and f[0] >> 4 == 3, f"expected flow control, got {f.hex()}")
            if f[0] & 15 == 0:
                st = f[2]
                return f[1], (st / 1000 if st <= 0x7f else (st - 0xf0) / 10000 if 0xf1 <= st <= 0xf9 else 0.127)
            check(f[0] & 15 == 1 and waits < 10, "flow control overflow/abort from ECU")
            waits += 1; end = time.monotonic() + self.timeout

    def receive(self, timeout=None):
        end = time.monotonic() + (timeout or self.timeout)
        f = self._frame(end)
        kind = f[0] >> 4
        if kind == 0:
            n = f[0] & 15
            check(1 <= n <= 7 and n < len(f), f"invalid single frame {f.hex()}")
            return f[1:1 + n]
        check(kind == 1 and len(f) == 8, f"invalid first frame {f.hex()}")
        n = ((f[0] & 15) << 8) | f[1]
        check(n >= 8, "first frame length")
        out = bytearray(f[2:]); seq = 1
        self._send8(bytes([0x30, 0, self.stmin]))
        while len(out) < n:
            f = self._frame(time.monotonic() + self.timeout)
            check(f[0] == 0x20 | seq, f"ISO-TP sequence: expected {0x20 | seq:02x}, got {f.hex()}")
            out.extend(f[1:]); seq = (seq + 1) & 15
        return bytes(out[:n])

    def request(self, payload, timeout=None):
        """Send a request and return the positive response, waiting through
        0x78 (response pending)."""
        self.pending.clear()
        self.send(payload)
        deadline = time.monotonic() + max(timeout or 0, 5)
        while True:
            r = self.receive(timeout)
            if len(r) == 3 and r[0] == 0x7f and r[1] == payload[0]:
                if r[2] == 0x78 and time.monotonic() < deadline:
                    continue
                raise LinkError(f"ECU negative response to {payload[0]:02X}: NRC {r[2]:02X}")
            check(r and r[0] == payload[0] + 0x40, f"unexpected response {r.hex()} to {bytes(payload).hex()}")
            return r


def connect(port=None):
    """Open USB, identify R7, verify health. Returns (port, session)."""
    port = port or UsbPort()
    s = Session(port.exchange)
    s.identify()
    return port, s

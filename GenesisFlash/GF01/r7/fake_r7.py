"""Offline stand-in for an R7 adapter + vehicle, for host software tests only.
Mirrors gf01_main.c command handling and can_link.h queue semantics (8-frame
queue, 2 frames per RECV, overflow counters). It is NOT hardware evidence."""
import struct
from host_codec import Frame, Parser, encode


class FakeEcu:
    """OBD mode 09, CCP (0x6A0/0x6A1, station 1) over a calibration image,
    and KWP 0x23 reads over a flat ROM image. Streams consecutive frames at
    the STmin requested by the host flow control."""
    def __init__(self, calibration=None, rom=None, cal_id=b"KCC0RP1B691P100"):
        self.cal = calibration; self.rom = rom; self.cal_id = cal_id
        self.ccp_connected = False; self.mta = 0; self.pending_cf = None

    def on_frame(self, ident, data, now, emit):
        if ident == 0x6a0:
            return self._ccp(data, now, emit)
        if ident != 0x7e0:
            return
        pci = data[0] >> 4
        if pci == 3 and self.pending_cf:                      # flow control
            st = data[2] / 1000 or 0.0002
            payload, t = self.pending_cf, now + 0.0005
            seq, pos = 1, 6
            while pos < len(payload):
                emit(t, 0x7e8, bytes([0x20 | seq]) + payload[pos:pos + 7].ljust(7, b"\0"))
                seq = (seq + 1) & 15; pos += 7; t += st
            self.pending_cf = None
            return
        if pci != 0:
            return
        req = data[1:1 + (data[0] & 15)]
        if req[:1] == b"\x09":
            if req[1] == 4:
                resp = b"\x49\x04\x01" + self.cal_id.ljust(16, b"\0")
            elif req[1] == 6:
                resp = b"\x49\x06\x01\x18\x71\xc1\x49"
            else:
                resp = b"\x7f\x09\x12"
        elif req[:1] == b"\x23" and self.rom is not None:
            a = int.from_bytes(req[1:4], "big"); n = req[4]
            resp = b"\x63" + self.rom[a:a + n] if a + n <= len(self.rom) else b"\x7f\x23\x31"
        else:
            resp = bytes([0x7f, req[0], 0x11])
        if len(resp) <= 7:
            emit(now + 0.001, 0x7e8, bytes([len(resp)]) + resp.ljust(7, b"\0"))
        else:
            emit(now + 0.001, 0x7e8, bytes([0x10 | len(resp) >> 8, len(resp) & 255]) + resp[:6])
            self.pending_cf = resp

    def _ccp(self, d, now, emit):
        cmd, ctr = d[0], d[1]; data = b""; err = 0
        if cmd == 1:
            self.ccp_connected = d[2:4] == b"\x01\x00"
        elif cmd == 0x17:
            self.mta = 0; data = bytes.fromhex("24d74200")
        elif cmd == 4:
            ident = self.cal_id.ljust(36, b"\0"); data = ident[self.mta:self.mta + d[2]]; self.mta += d[2]
        elif cmd == 9:
            data = bytes.fromhex("0000008401")
        elif cmd == 0x0f:
            a = int.from_bytes(d[4:8], "little") - 0x840000
            data = self.cal[a:a + d[2]] if self.ccp_connected and 0 <= a else b""
            err = 0 if data else 0x32
        elif cmd == 7:
            self.ccp_connected = False
        else:
            err = 0x30
        emit(now + 0.0008, 0x6a1, bytes([0xff, err, ctr]) + data.ljust(5, b"\0"))


class FakeR7:
    def __init__(self, image, ecu=None, on_bus=True):
        self.image = image; self.ecu = ecu; self.on_bus = on_bus
        self.state = 0; self.rx = 0; self.mask = 0x7ff; self.queue = []; self.sched = []
        self.hw = self.sw = 0; self.now = 0.0; self.ticket = None; self.fault = 0
        self.sent = []; self.p = Parser()

    def _emit(self, t, ident, data):
        self.sched.append((t, ident, bytes(data)))

    def _tick(self, dt):
        self.now += dt
        self.sched.sort(key=lambda x: x[0])
        while self.sched and self.sched[0][0] <= self.now:
            t, ident, data = self.sched.pop(0)
            if self.state in (1, 2, 3) and (self.mask == 0 or (ident ^ self.rx) & self.mask == 0):
                if len(self.queue) >= 8 + 2:                  # 8 software + 2 hardware buffers
                    self.sw += 1
                else:
                    self.queue.append((ident, data))

    def exchange(self, wire):
        f = self.p.feed(wire)[0]; k = f.kind; p = f.payload; out = None
        self._tick(0.003)
        if k == 1: out = b"GF01\x07"
        elif k == 4: out = bytes([7, 32, 0xfb, 0xcf, 3, 0]) + struct.pack("<I", 115200)
        elif k == 5: out = struct.pack("<BBBB7I", 8, 0, 1, self.fault, int(self.now * 921600) & 0xffffffff, 0, 0, 0, 0, 0, 0)
        elif k == 6: self.ticket = p; out = p
        elif k in (7, 8):
            assert self.ticket == p; self.ticket = None
            out = b"\x01" + bytes(12) if k == 7 else b"\x01"
            self.state = 0; self.queue.clear()
        elif k == 9: m = {0: 0x80, 1: 0x60, 2: 0x00, 3: 0x40}[self.state]; out = bytes([1, m, m]) + bytes(13)
        elif k == 10:
            a = int.from_bytes(p, "little"); out = p + self.image[a:a + 30]
        elif k == 15:
            mode, rx, mask = p[0], int.from_bytes(p[1:3], "little"), int.from_bytes(p[3:5], "little")
            ok = 1 <= mode <= 3 and (p[7] == 0x5a) == (mode == 2)
            if ok:
                self.state, self.rx, self.mask, self.queue, self.hw, self.sw = mode, rx, mask, [], 0, 0
            out = bytes([0 if ok else 1, self.state])
        elif k == 16: self.state = 0; self.queue.clear(); out = b"\0\0"
        elif k == 17:
            ident = int.from_bytes(p[:2], "little"); data = p[3:3 + p[2]]
            if self.state not in (2, 3) or ident not in (0x7e0, 0x7df, 0x6a0):
                out = b"\x01" + bytes(5)
            else:
                self.sent.append((ident, data))
                if self.state == 3:
                    self._emit(self.now, ident, data)
                elif self.ecu and self.on_bus:
                    self.ecu.on_frame(ident, p[3:11], self.now, self._emit)
                out = b"\0\0\0\0\0\0" if (self.state == 3 or self.on_bus) else b"\x03\x08\x00\x80\x00\x00"
        elif k == 18:
            n = min(2, len(self.queue)); body = b""
            for _ in range(n):
                ident, data = self.queue.pop(0)
                body += struct.pack("<HB", ident, len(data)) + data.ljust(8, b"\0")
            out = bytes([self.state, n, len(self.queue), self.hw, min(self.sw, 255), 0]) + body
        else:
            return encode(Frame(0xff, f.seq, b"\x02"))
        return encode(Frame(k | 0x80, f.seq, out))

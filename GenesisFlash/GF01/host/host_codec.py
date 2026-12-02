"""GF01 reference host codec and offline fault tests. No USB or CAN access."""
from dataclasses import dataclass
import binascii
import random
import struct
FLAG, ESC = 0x7e, 0x7d
MAX_BODY = 41
@dataclass(frozen=True)
class Frame:
    kind: int
    seq: int
    payload: bytes = b""

def encode(f):
    if not 0 <= f.kind <= 255 or not 0 <= f.seq <= 0xffffffff or len(f.payload) > 32:
        raise ValueError("frame bounds")
    body = struct.pack("<BBIB", 1, f.kind, f.seq, len(f.payload)) + f.payload
    body += binascii.crc_hqx(body, 0xffff).to_bytes(2, "big")
    out = bytearray([FLAG])
    for b in body:
        if b in (FLAG, ESC):
            out.extend((ESC, b ^ 0x20))
        else:
            out.append(b)
    out.append(FLAG)
    return bytes(out)

class Parser:
    def __init__(self):
        self.errors = 0
        self.reset()
    def reset(self):
        self.active = self.escape = self.bad = False
        self.body = bytearray()
    def feed(self, data):
        frames = []
        for b in data:
            if b == FLAG:
                if self.active and (self.body or self.escape or self.bad):
                    body = self.body
                    if (not self.bad and not self.escape and len(body) >= 9
                        and body[0] == 1 and body[6] <= 32 and len(body) == 9 + body[6]
                        and binascii.crc_hqx(body[:-2], 0xffff) == int.from_bytes(body[-2:], "big")):
                        frames.append(Frame(body[1], int.from_bytes(body[2:6], "little"), bytes(body[7:-2])))
                    else:
                        self.errors += 1
                self.reset()
                self.active = True
            elif self.active and not self.bad:
                if self.escape:
                    self.escape = False
                    if b not in (FLAG ^ 0x20, ESC ^ 0x20):
                        self.bad = True
                        continue
                    b ^= 0x20
                elif b == ESC:
                    self.escape = True
                    continue
                if len(self.body) == MAX_BODY:
                    self.bad = True
                else:
                    self.body.append(b)
        return frames

class ConfigSession:
    """Correlate bounded passive sample, status and identity replies.
    No retries, no generic command submission or device IO."""
    def __init__(self):
        self.next_seq = 0
        self.pending = None
        self.faulted = False
        self.identified = False
        self.ticket = None
    def request(self, kind, token=None):
        if kind not in range(1,13) or self.faulted or self.pending is not None:
            raise RuntimeError("request refused")
        if kind >= 3 and not self.identified:
            raise RuntimeError("identity required before maintenance or sample")
        if self.next_seq > 0xffffffff:
            raise RuntimeError("sequence exhausted")
        payload = b""
        if kind == 6:
            if not isinstance(token,int) or not 0 < token <= 0xffffffff or self.next_seq == 0xffffffff:
                raise RuntimeError("invalid maintenance token")
            payload = struct.pack("<I", token)
        elif kind in (7,8,12):
            if self.ticket is None or self.ticket[1] != self.next_seq:
                raise RuntimeError("maintenance ticket required")
            payload = self.ticket[0]
        elif kind == 10:
            if not isinstance(token,int) or token < 0 or token >= 0x3c00 or token % 30:
                raise RuntimeError("invalid application offset")
            payload = struct.pack("<H",token)
        self.ticket = None
        f = Frame(kind, self.next_seq, payload)
        self.pending = f
        self.next_seq += 1
        return encode(f)
    def fault(self):
        self.faulted = True
        self.pending = None
        self.ticket = None
    def accept(self, f):
        q = self.pending
        if self.faulted or q is None or f.seq != q.seq or f.kind != (q.kind | 0x80):
            self.fault()
            raise RuntimeError("unexpected response; session stopped")
        if q.kind == 1:
            valid = f.payload == b"GF01\x04"
            result = f.payload
        elif q.kind == 2:
            valid = len(f.payload) == 10 and f.payload[0] in (0,1) and f.payload[1] in (0,1)
            result = struct.unpack("<BBII", f.payload) if valid else None
        elif q.kind == 3:
            try:
                result = decode_sample(f.payload)
                valid = True
            except ValueError:
                valid = False
                result = None
        elif q.kind == 4:
            valid = len(f.payload) == 8
            result = struct.unpack("<BBHI", f.payload) if valid else None
            valid = valid and result == (4,32,0x3ff,460800)
        elif q.kind == 5:
            valid = len(f.payload) == 32 and all(v in (0,1) for v in f.payload[1:4])
            result = struct.unpack("<BBBB7I", f.payload) if valid else None
        elif q.kind == 6:
            valid = f.payload == q.payload
            result = f.payload
        elif q.kind == 7:
            valid = len(f.payload) == 13 and f.payload[0] in (0,1)
            result = struct.unpack("<BIII",f.payload) if valid else None
        elif q.kind == 8:
            valid = f.payload == b"\x01"
            result = f.payload
        elif q.kind == 9:
            valid = len(f.payload)==16 and f.payload[0] in (0,1)
            valid = valid and (f.payload[0]==1 or not any(f.payload[1:]))
            result = f.payload
        elif q.kind == 10:
            offset = int.from_bytes(q.payload,"little")
            valid = len(f.payload)==2+min(30,0x3c00-offset) and f.payload[:2]==q.payload
            result = f.payload[2:]
        elif q.kind == 11:
            valid = len(f.payload)==8
            result = struct.unpack("<II",f.payload) if valid else None
        else:
            valid = f.payload in (b"\x00",b"\x01")
            result = f.payload
        if not valid:
            self.fault()
            raise RuntimeError("invalid response payload")
        self.pending = None
        if q.kind == 1:
            self.identified = True
        elif q.kind == 2 and (not result[0] or result[1]):
            self.fault()
        elif q.kind == 3 and result["status"] == 2:
            self.fault()
        elif q.kind == 6:
            self.ticket = (q.payload,q.seq+1)
        elif q.kind in (7,8,12):
            self.fault()  # fresh session after any maintenance reset
        return result

def decode_sample(p):
    if len(p) != 30:
        raise ValueError("sample size")
    status, restored, count, flags, ident, dlc, length, data, hw, sw, spi = struct.unpack("<BBBBIBB8sIII", p)
    if status not in (0, 1, 2) or restored not in (0, 1):
        raise ValueError("sample status")
    if status != 2 and (not restored or hw or sw or spi):
        raise ValueError("unreliable sample")
    if status == 1:
        if count not in (1, 2) or flags > 3 or ident > (0x1fffffff if flags & 1 else 0x7ff):
            raise ValueError("sample frame")
        if dlc > 15 or length != (0 if flags & 2 else min(dlc, 8)) or any(data[length:]):
            raise ValueError("sample DLC/padding")
    elif count or flags or ident or dlc or length or any(data):
        raise ValueError("unexpected frame on timeout/fault")
    return dict(status=status, restored=bool(restored), count=count, flags=flags, id=ident, dlc=dlc,
                data=data[:length], hardware_overflows=hw, software_overflows=sw, spi_errors=spi,
                complete_capture=False)

def selftest():
    assert binascii.crc_hqx(b"123456789",0xffff) == 0x29b1
    rng = random.Random(1622515)
    p = Parser()
    for seq in range(100000):
        f = Frame(rng.randrange(256), seq, rng.randbytes(seq % 33))
        w = encode(f)
        cut = rng.randrange(len(w)+1)
        assert p.feed(w[:cut]) + p.feed(w[cut:]) == [f]
        # Flip a non-delimiter byte in the encoded body. CRC or syntax rejects.
        damaged = bytearray(w)
        damaged[1] ^= 1
        assert p.feed(damaged) == []
        assert p.feed(w) == [f]
    print("PASS: 100000 fragmented round trips and malformed-frame recoveries")
    f = Frame(1, 0x7d7e7d7e, bytes([FLAG,ESC])*16)
    w = encode(f)
    for i in range(2,len(w)-1):
        p.reset()
        assert p.feed(w[:i]+bytes([FLAG])) == []
        assert p.feed(w) == [f]
    assert p.feed(bytes([FLAG])+bytes(10000)+bytes([FLAG])) == []
    assert len(p.body) <= MAX_BODY and p.feed(w) == [f]
    print("PASS: escaped maximum payload, truncation and bounded overflow")
    def bad(fn):
        try: fn()
        except RuntimeError: return
        raise AssertionError("expected rejection")
    s = ConfigSession()
    assert Parser().feed(s.request(1)) == [Frame(1,0)]
    bad(lambda:s.request(2))
    assert s.accept(Frame(0x81,0,b"GF01\x04")) == b"GF01\x04"
    s.request(2)
    assert s.accept(Frame(0x82,1,struct.pack("<BBII",1,0,7,9))) == (1,0,7,9)
    bad(lambda:s.accept(Frame(0x82,1,bytes(10))))
    bad(lambda:s.request(1))
    for response in (Frame(0x81,1,b"GF01\x04"),Frame(0x81,0,b"wrong"),Frame(0xff,0,b"\x02")):
        s=ConfigSession();s.request(1)
        bad(lambda:s.accept(response));assert s.faulted
    s=ConfigSession();s.request(1);s.fault();bad(lambda:s.request(1))
    s=ConfigSession();s.next_seq=0xffffffff;s.request(1)
    s.accept(Frame(0x81,0xffffffff,b"GF01\x04"));bad(lambda:s.request(1))
    print("PASS: identity/status, stale reply, invalid identity, timeout, sequence exhaustion")
    s=ConfigSession();bad(lambda:s.request(3));s.request(1)
    s.accept(Frame(0x81,0,b"GF01\x04"));s.request(3)
    sample=struct.pack("<BBBBIBB8sIII",1,1,2,0,0x6a1,8,8,b"12345678",0,0,0)
    assert s.accept(Frame(0x83,1,sample))["data"] == b"12345678"
    s.request(3)
    timeout=struct.pack("<BBBBIBB8sIII",0,1,0,0,0,0,0,bytes(8),0,0,0)
    assert s.accept(Frame(0x83,2,timeout))["status"] == 0
    s.request(3)
    fault=struct.pack("<BBBBIBB8sIII",2,0,0,0,0,0,0,bytes(8),1,0,1)
    assert s.accept(Frame(0x83,3,fault))["status"] == 2 and s.faulted
    bad(lambda:s.request(3))
    for pos, val in ((0,3),(1,0),(2,3),(3,4),(8,16),(9,9),(18,1)):
        v=bytearray(sample);v[pos]=val
        s=ConfigSession();s.request(1);s.accept(Frame(0x81,0,b"GF01\x04"));s.request(3)
        bad(lambda:s.accept(Frame(0x83,1,bytes(v))))
        assert s.faulted
    print("PASS: sample, timeout, fault latch, invalid sample status/frame/counters")
    for kind in (7,8):
        s=ConfigSession();s.request(1);s.accept(Frame(0x81,0,b"GF01\x04"))
        bad(lambda:s.request(kind))
        s.request(4);assert s.accept(Frame(0x84,1,struct.pack("<BBHI",4,32,1023,460800)))==(4,32,1023,460800)
        s.request(5);assert s.accept(Frame(0x85,2,bytes(32)))==(0,)*11
        token=0x12345678
        s.request(6,token);s.accept(Frame(0x86,3,struct.pack("<I",token)))
        assert Parser().feed(s.request(kind)) == [Frame(kind,4,struct.pack("<I",token))]
        reply=struct.pack("<BIII",1,1,2,3) if kind==7 else b"\x01"
        s.accept(Frame(kind|128,4,reply));assert s.faulted
        bad(lambda:s.request(kind))
    s=ConfigSession();s.request(1);s.accept(Frame(0x81,0,b"GF01\x04"))
    s.request(6,1);bad(lambda:s.accept(Frame(0x86,1,bytes(4))))
    assert s.faulted
    print("PASS: capability/diagnostic decoding, guarded resets, wrong ticket, fresh session required")
    s=ConfigSession();s.request(1);s.accept(Frame(0x81,0,b"GF01\x04"))
    bad(lambda:s.request(10,0x3c00));bad(lambda:s.request(10,1))
    for at in range(0,0x3c00,30):
        seq=s.next_seq
        assert Parser().feed(s.request(10,at))==[Frame(10,seq,struct.pack("<H",at))]
        data=bytes([at&255])*min(30,0x3c00-at)
        assert s.accept(Frame(0x8a,seq,struct.pack("<H",at)+data))==data
    s.request(9);assert s.accept(Frame(0x89,s.next_seq-1,b"\x01"+bytes(15)))[0]==1
    s.request(11);assert s.accept(Frame(0x8b,s.next_seq-1,struct.pack("<II",123,0)))==(123,0)
    bad(lambda:s.request(12));s.request(6,123);s.accept(Frame(0x86,s.next_seq-1,struct.pack("<I",123)))
    s.request(12);assert s.accept(Frame(0x8c,s.next_seq-1,b"\x01"))==b"\x01" and s.faulted
    print("PASS: full application readback bounds, diagnostics and guarded boot handoff")
if __name__ == "__main__":
    selftest()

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
    """Correlate config-only status and identity replies.
    No retries, no generic command submission or device IO."""
    def __init__(self):
        self.next_seq = 0
        self.pending = None
        self.faulted = False
    def request(self, kind):
        if kind not in (1, 2) or self.faulted or self.pending is not None:
            raise RuntimeError("request refused")
        if self.next_seq > 0xffffffff:
            raise RuntimeError("sequence exhausted")
        f = Frame(kind, self.next_seq)
        self.pending = f
        self.next_seq += 1
        return encode(f)
    def fault(self):
        self.faulted = True
        self.pending = None
    def accept(self, f):
        q = self.pending
        if self.faulted or q is None or f.seq != q.seq or f.kind != (q.kind | 0x80):
            self.fault()
            raise RuntimeError("unexpected response; session stopped")
        if q.kind == 1:
            valid = f.payload == b"GF01\x01"
            result = f.payload
        else:
            valid = len(f.payload) == 10 and f.payload[0] in (0,1) and f.payload[1] in (0,1)
            result = struct.unpack("<BBII", f.payload) if valid else None
        if not valid:
            self.fault()
            raise RuntimeError("invalid response payload")
        self.pending = None
        return result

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
    assert s.accept(Frame(0x81,0,b"GF01\x01")) == b"GF01\x01"
    s.request(2)
    assert s.accept(Frame(0x82,1,struct.pack("<BBII",1,0,7,9))) == (1,0,7,9)
    bad(lambda:s.accept(Frame(0x82,1,bytes(10))))
    bad(lambda:s.request(1))
    for response in (Frame(0x81,1,b"GF01\x01"),Frame(0x81,0,b"wrong"),Frame(0xff,0,b"\x02")):
        s=ConfigSession();s.request(1)
        bad(lambda:s.accept(response));assert s.faulted
    s=ConfigSession();s.request(1);s.fault();bad(lambda:s.request(1))
    s=ConfigSession();s.next_seq=0xffffffff;s.request(1)
    s.accept(Frame(0x81,0xffffffff,b"GF01\x01"));bad(lambda:s.request(1))
    print("PASS: identity/status, stale reply, invalid identity, timeout, sequence exhaustion")
if __name__ == "__main__":
    selftest()

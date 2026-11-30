#!/usr/bin/env python3
"""Read-only extractor for the specific owner-supplied BK1 ECU ROM."""
import argparse
import hashlib
import struct
import csv
import sys
from pathlib import Path

EXPECTED = "da09aa04099c2c617da330e6231d4775a8381b3e7dfa31807e7864b6cb86dbd6"

def extract(b):
    if len(b) != 0x200000 or hashlib.sha256(b).hexdigest() != EXPECTED:
        raise ValueError("Unexpected image: re-establish layout before use")
    def u32(p):
        return struct.unpack_from(">I", b, p)[0]
    def mapped(p):
        if not 0x280000 <= p < 0x380000:
            raise ValueError(f"Unexpected application pointer {p:#x}")
        return p - 0x200000
    root = 0x174640
    group_table = mapped(u32(root+12))
    for g in range(b[root]):
        p = group_table + 16*g
        count = b[p] & 0x3f
        controller = b[p] >> 6
        entries = mapped(u32(p+12))
        for n in range(count):
            e = entries + 8*n
            d = mapped(u32(e+4))
            encoded, mask, extra = struct.unpack_from(">III", b, d)
            assert encoded & 7 == 0
            ident = encoded >> 3
            assert ident <= 0x7ff
            yield [controller, b[e], f"0x{ident:03X}", "RX" if b[e+2]&1 else "TX", f"0x{d:06X}", f"0x{mask:08X}", f"0x{extra:08X}", "possible placeholder" if ident == 0x7ff else ""]

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    args = parser.parse_args()
    rows = list(extract(args.rom.read_bytes()))
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["controller_index","mailbox","can_id","configured_direction","file_offset","encoded_mask","extra_pointer","note"])
    writer.writerows(rows)

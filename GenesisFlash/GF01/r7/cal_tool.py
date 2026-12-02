"""Offline calibration checks and checksum correction for the KCC0RP1B ECU.

  py cal_tool.py check  <file.bin>
  py cal_tool.py prepare --original <verified_backup.bin> --edited <tuned.bin> --out <flash_ready.bin>

Inputs may be the 117,760-byte calibration span (0x840000..0x85CBFF) or a
2 MiB full image (calibration taken from 0x40000). The ECU's calibration CRC
is CRC-32/MPEG-2 style (poly 0x04C11DB7, init 0, no reflection) over the
ranges listed in the descriptor at +0x1C4 and stored big-endian at +0x1C4.
That is exactly how the verified original backup's CVN 0x1871C149 is formed.

`prepare` refuses edits to the identity/descriptor area (+0x000..+0x23F,
except the CRC word) and anything outside the CRC-covered ranges, then writes
the corrected CRC. No device access.
"""
import argparse, hashlib, json, struct, sys
from pathlib import Path

SPAN = 0x1cc00
BASE = 0x840000
CRC_AT = 0x1c4
HEADER = b"KCC0RP1B691P100\0"


def crc32(data, c=0):
    for v in data:
        c ^= v << 24
        for _ in range(8):
            c = ((c << 1) ^ (0x04c11db7 if c & 0x80000000 else 0)) & 0xffffffff
    return c


def load(path):
    b = Path(path).read_bytes()
    if len(b) == 0x200000:
        b = b[0x40000:0x40000 + SPAN]
    if len(b) != SPAN:
        raise ValueError(f"{path}: {len(b)} bytes; expected {SPAN} (calibration span) or 2 MiB image")
    return bytearray(b)


def ranges(b):
    stored, n = struct.unpack_from(">II", b, CRC_AT)
    if not 1 <= n <= 8:
        raise ValueError("descriptor range count invalid")
    out = []
    for i in range(n):
        s, e = struct.unpack_from(">II", b, CRC_AT + 8 + 8 * i)
        s -= BASE; e = e - BASE + 1
        if not 0 <= s < e <= SPAN:
            raise ValueError("descriptor range outside calibration span")
        out.append((s, e))
    return stored, out


def compute(b):
    stored, rs = ranges(b)
    return stored, crc32(b"".join(bytes(b[s:e]) for s, e in rs)), rs


def check_file(path):
    b = load(path)
    stored, actual, rs = compute(b)
    return dict(file=str(path), header=bytes(b[:16]).decode("ascii", "replace"),
                header_ok=bytes(b[:16]) == HEADER, stored_crc=f"{stored:08X}", computed_crc=f"{actual:08X}",
                crc_ok=stored == actual, ranges=[(hex(s), hex(e)) for s, e in rs],
                sha256=hashlib.sha256(b).hexdigest())


def prepare(original, edited):
    o, e = load(original), load(edited)
    so, ao, rs = compute(o)
    if so != ao or bytes(o[:16]) != HEADER:
        raise ValueError("original is not a verified KCC0RP1B backup (header or CRC mismatch)")
    if ranges(e)[1] != rs:
        raise ValueError("edited file changed the checksum descriptor")
    changed = [i for i in range(SPAN) if o[i] != e[i]]
    protected = [i for i in changed if i < 0x240 and not CRC_AT <= i < CRC_AT + 4]
    if protected:
        raise ValueError(f"edits in identity/descriptor area at +0x{protected[0]:X}; refused")
    uncovered = [i for i in changed if not CRC_AT <= i < CRC_AT + 4 and not any(s <= i < x for s, x in rs)]
    if uncovered:
        raise ValueError(f"edits outside CRC-covered data at +0x{uncovered[0]:X}; refused")
    data_changes = [i for i in changed if not CRC_AT <= i < CRC_AT + 4]
    new = crc32(b"".join(bytes(e[s:x]) for s, x in rs))
    struct.pack_into(">I", e, CRC_AT, new)
    groups = []
    for i in data_changes:
        if groups and i == groups[-1][1]:
            groups[-1][1] = i + 1
        else:
            groups.append([i, i + 1])
    report = dict(original_sha256=hashlib.sha256(o).hexdigest(), prepared_sha256=hashlib.sha256(e).hexdigest(),
                  original_crc=f"{ao:08X}", new_crc=f"{new:08X}", changed_bytes=len(data_changes),
                  changed_ranges=[(f"0x{BASE + s:06X}", f"0x{BASE + x - 1:06X}") for s, x in groups],
                  identical_to_original=not data_changes)
    return e, report


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check"); c.add_argument("file")
    p = sub.add_parser("prepare"); p.add_argument("--original", required=True); p.add_argument("--edited", required=True)
    p.add_argument("--out", required=True)
    a = ap.parse_args()
    if a.cmd == "check":
        r = check_file(a.file); print(json.dumps(r, indent=2)); return 0 if r["crc_ok"] and r["header_ok"] else 1
    out = Path(a.out)
    if out.exists():
        raise SystemExit(f"{out} exists; refusing to overwrite")
    data, report = prepare(a.original, a.edited)
    out.write_bytes(data)
    out.with_suffix(".json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2)); print("Prepared:", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())

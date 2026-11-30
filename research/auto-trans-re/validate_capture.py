#!/usr/bin/env python3
"""Read-only BK1 capture validation; standard library; no CAN interface."""
import argparse
from bisect import bisect_left
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
from statistics import median
from struct import unpack_from


def read_capture(path):
    raw = Path(path).read_bytes()
    if len(raw) < 24 or raw[:4] != bytes.fromhex('a1b2c3d4'):
        raise ValueError('Expected big-endian microsecond PCAP')
    if unpack_from('>I', raw, 20)[0] != 227:
        raise ValueError('Expected LINKTYPE_CAN_SOCKETCAN (227)')
    groups = defaultdict(list)
    pos, previous = 24, -1
    while pos < len(raw):
        if pos + 16 > len(raw):
            raise ValueError('Truncated record header')
        sec, usec, size, original = unpack_from('>IIII', raw, pos)
        pos += 16
        if size != original or not 8 <= size <= 16 or pos + size > len(raw):
            raise ValueError('Invalid record size at %d' % pos)
        ident, dlc = unpack_from('>IB', raw, pos)
        t = sec * 1000000 + usec
        if usec >= 1000000 or t < previous or dlc != size - 8:
            raise ValueError('Invalid time or DLC at %d' % pos)
        if ident > 0x7ff:
            raise ValueError('Unexpected CAN flags or extended ID')
        groups[ident].append((t, raw[pos + 8:pos + size]))
        previous = t
        pos += size
    return sha256(raw).hexdigest(), groups


def torque_checksum(data):
    """Capture-matched EMS16 checksum; not validated on other variants."""
    if len(data) != 8:
        raise ValueError("Expected 8-byte EMS16 payload")
    return (sum((b >> 4) - (b & 15) for b in data[:7]) + (data[7] >> 4)) & 15


def shaft(data):
    return int.from_bytes(data[5:7], 'little') / 4


def nearest(source, target):
    times = [t for t, _ in target]
    for t, data in source:
        i = bisect_left(times, t)
        candidates = [j for j in (i - 1, i) if 0 <= j < len(times)]
        j = min(candidates, key=lambda j: abs(times[j] - t))
        if abs(times[j] - t) <= 50000:
            yield data, target[j][1]


def report(path):
    digest, g = read_capture(path)
    print('sha256', digest)
    print('frames', sum(map(len, g.values())), 'IDs', len(g))
    for ident, rows in sorted(g.items()):
        gaps = [b[0]-a[0] for a,b in zip(rows, rows[1:])]
        print(f'{ident:03X}: {len(rows)} frames; median interval ms:', median(gaps)/1000 if gaps else None)
    for ident in (0x260,0x316,0x329,0x43f,0x440):
        if not g[ident] or any(len(d)!=8 for _,d in g[ident]):
            raise ValueError(f'Missing/invalid primary message {ident:03X}')
    tcu = [d for _,d in g[0x43f]]
    print('gear', dict(sorted(Counter(d[0]&7 for d in tcu).items())))
    print('selector_low_nibble', dict(sorted(Counter(d[1]&15 for d in tcu).items())))
    print('torque_ref_raw', Counter(d[0]&63 for _,d in g[0x329] if d[0]>>6==3))
    aligned = list(nearest(g[0x43f],g[0x440]))
    print('shaft_nearest_pairs',len(aligned),'median_abs_rpm',median(abs(shaft(a)-shaft(b)) for a,b in aligned))
    for ident, byte in ((0x43f,3),(0x440,0)):
        rows=g[ident]; active=[d[byte]!=255 for _,d in rows]
        print(f'{ident:03X} request samples',sum(active),'episodes',sum(x and (i==0 or not active[i-1]) for i,x in enumerate(active)))
    torque=[d for _,d in g[0x260]]
    print('checksum_matches',sum(torque_checksum(d)==(d[7]&15) for d in torque),'of',len(torque),'unique_payloads',len(set(torque)))
    counters=[d[7]>>4&3 for d in torque]
    print('counter_deltas',dict(sorted(Counter((b-a)&3 for a,b in zip(counters,counters[1:])).items())))
    # Test only deterministic repeated inputs, not an assumed checksum algorithm.
    bases=defaultdict(Counter)
    for d in torque:
        key=d[:7]+bytes([d[7]&0xc0])
        bases[key][(d[7]-(d[7]>>4&3))&15]+=1
    print('counter_removed_checksum_distinct_inputs',len(bases),'conflicts',sum(len(c)>1 for c in bases.values()))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('pcap',type=Path)
    report(p.parse_args().pcap)

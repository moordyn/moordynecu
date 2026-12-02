"""Offline ELF layout audit for GF01; no USB, flash output or device access."""
import argparse
import hashlib
import pathlib
import struct
import binascii

def require(ok, message):
    if not ok:
        raise ValueError(message)

def audit(blob):
    require(blob[:7] == b'\x7fELF\x01\x01\x01', 'expected little-endian ELF32')
    h = struct.unpack_from('<16sHHIIIIIHHHHHH', blob)
    _, typ, machine, _, entry, phoff, shoff, _, _, phsize, phnum, shsize, shnum, names = h
    require(typ == 2 and machine == 83 and entry == 0, 'wrong AVR executable or entry')
    require(shsize == 40 and phsize == 32 and names < shnum, 'invalid tables')
    require(shoff+shnum*shsize <= len(blob) and phoff+phnum*phsize <= len(blob), 'truncated tables')
    sections = [struct.unpack_from('<10I', blob, shoff+i*shsize) for i in range(shnum)]
    st = sections[names]
    strings = blob[st[4]:st[4]+st[5]]
    def name(s):
        return strings[s[0]:].split(b'\0',1)[0].decode('ascii')
    sec = {name(s):s for s in sections}
    text, data, bss = [sec[k] for k in ('.text','.data','.bss')]
    require(text[3] == 0 and text[5] >= 0x8e, 'vector table not at flash origin')
    require(data[3] == 0x800100 and bss[3] == data[3]+data[5], 'unexpected SRAM layout')
    static = data[5]+bss[5]+(sec.get('.noinit',[0]*10)[5])
    require(static <= 512 and bss[3]+bss[5] <= 0x800500, 'SRAM budget exceeded')
    for s in sections:
        if s[2]&2 and s[5]:
            require(name(s) in ('.text','.data','.bss','.noinit'), 'unexpected allocated section: '+name(s))
    flash_end = 0
    for i in range(phnum):
        typ, off, va, pa, fs, ms, flags, align = struct.unpack_from('<8I',blob,phoff+i*phsize)
        if typ != 1 or fs == 0:
            continue
        require(off+fs <= len(blob), 'truncated load segment')
        require(pa < 0x3bfe and pa+fs <= 0x3bfe, 'load segment crosses application body boundary')
        flash_end = max(flash_end,pa+fs)
    code = blob[text[4]:text[4]+text[5]]
    require(code[:2] == bytes.fromhex('0c94'), 'unexpected reset vector')
    t = 2*int.from_bytes(code[2:4],'little')  # jmp target (words -> bytes)
    require(0x70 <= t < 0x200, 'reset target outside startup area')
    # Existing compiler/startup layout: reset prologue, stack 0x04ff,
    # Capture MCUCSR before clearing it, disable watchdog, then store in .noinit.
    require(code[t:t+0x1c] == bytes.fromhex('11241fbecfefd4e0debfcdbff894a89594b714be88e181bd11bc9093'), 'early startup instruction sequence changed')
    noinit = sec.get('.noinit')
    require(noinit is not None and noinit[3] == bss[3]+bss[5] and noinit[5] == 3, 'unexpected reset retention layout')
    require(int.from_bytes(code[t+0x1c:t+0x1e], 'little') == noinit[3]-0x800000+2, 'reset flags store target changed')
    print(f'PASS: AVR layout, early watchdog, application load end 0x{flash_end:04X}, static SRAM {static}')
    return flash_end,static

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('elf',type=pathlib.Path)
    p.add_argument('--reference',type=pathlib.Path)
    a=p.parse_args()
    blob=a.elf.read_bytes()
    audit(blob)
    print('ELF SHA256:',hashlib.sha256(blob).hexdigest())
    if a.reference:
        ref=a.reference.read_bytes()
        require(len(ref)==0x4000,'wrong reference length')
        require(hashlib.sha256(ref).hexdigest()=='74dd842393635f4e0e582eb5e673ebbeeec66c7980413c9773c53d13d9c5e1c9','unexpected reference identity')
        require(binascii.crc_hqx(ref[:0x3c00],0xab76)==0,'reference application CRC mismatch')
        print('PASS: original reference identity and existing application CRC; no changes made')
if __name__=='__main__':
    main()

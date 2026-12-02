"""GF01 offline application image and rollback audit. No USB access.
Creates a private validation image, not an update packet stream."""
import argparse
import binascii
import hashlib
import json
from pathlib import Path
import struct
from audit_layout import audit

def sha(data):
    return hashlib.sha256(data).hexdigest()

def require(ok, message):
    if not ok:
        raise ValueError(message)

def build_image(elf):
    end, static = audit(elf)
    h = struct.unpack_from("<16sHHIIIIIHHHHHH", elf)
    phoff, phsize, phnum = h[5], h[9], h[10]
    image = bytearray(b"\xff" * 0x3bfe)
    occupied = set()
    for i in range(phnum):
        typ, off, va, pa, fs, ms, flags, align = struct.unpack_from("<8I", elf, phoff+i*phsize)
        if typ != 1 or fs == 0:
            continue
        span = set(range(pa,pa+fs))
        require(not occupied.intersection(span), "overlapping load segments")
        occupied.update(span)
        image[pa:pa+fs] = elf[off:off+fs]
    require(occupied and max(occupied)+1==end,"load extent mismatch")
    app = bytes(image)+binascii.crc_hqx(image,0xab76).to_bytes(2,"big")
    require(len(app)==0x3c00 and binascii.crc_hqx(app,0xab76)==0,"application CRC")
    return app, end, static

def check_rollback(root):
    manifest=json.loads((root/"manifest.json").read_text())
    report={}
    for name in ("hxc7","hxca","hxcb"):
        app=(root/(name+".application.bin")).read_bytes()
        packets=(root/(name+".packets")).read_bytes()
        require(sha(app)==manifest[name+".application.bin"],name+" app hash")
        require(sha(packets)==manifest[name+".packets"],name+" packet hash")
        require(len(app)==0x3c00 and binascii.crc_hqx(app,0xab76)==0,name+" app CRC")
        require(len(packets)==121*133,name+" packet count")
        for i in range(121):
            p=packets[i*133:(i+1)*133]
            require(p[:3]==bytes((1,i+1,254-i)) and binascii.crc_hqx(p[3:],0)==0,name+" packet CRC/sequence")
        report[name]=sha(app)
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("elf",type=Path)
    p.add_argument("rollback",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    elf=a.elf.read_bytes()
    app,end,static=build_image(elf)
    rollback=check_rollback(a.rollback)
    a.output.mkdir(parents=True,exist_ok=True)
    report={"status":"OFFLINE_ONLY_NOT_FOR_FLASH","protocol":4,"elf_sha256":sha(elf),
            "application_sha256":sha(app),"application_bytes":len(app),
            "load_end":end,"static_sram":static,"crc_residue":0,"rollback_app_hashes":rollback,
            "physical_validation":False,"update_packet_stream_generated":False}
    (a.output/"GF01_R4_NOT_FOR_FLASH.application.bin").write_bytes(app)
    (a.output/"audit_manifest.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))
    print("PASS: application allocation and CRC; all rollback hashes/CRCs/packet framing; no USB access")

if __name__=="__main__":
    main()

"""Local rollback model verification. Reads existing private lab files only.
No device access, packet generation, key output, or flash writes."""
import argparse
import hashlib
import importlib.util
from pathlib import Path
from release_preflight import check_rollback, require

def verify(root,model_file,reference,backup_a,backup_b,expected_backup_hash):
    require(check_rollback(root),"fallback manifest failure")
    ref=reference.read_bytes()
    a=backup_a.read_bytes();b=backup_b.read_bytes()
    require(len(ref)==16384 and hashlib.sha256(ref).hexdigest()=="74dd842393635f4e0e582eb5e673ebbeeec66c7980413c9773c53d13d9c5e1c9","reference identity")
    require(len(a)==512 and a==b and hashlib.sha256(a).hexdigest()==expected_backup_hash,"EEPROM backup mismatch")
    spec=importlib.util.spec_from_file_location("private_hw46_model",model_file)
    model=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(model)
    for name in ("hxc7","hxca","hxcb"):
        app=(root/(name+".application.bin")).read_bytes()
        raw=(root/(name+".packets")).read_bytes()
        actual,count,header,inhibit=model.model(ref,a,[raw[i:i+133] for i in range(0,len(raw),133)])
        require(count==120 and header and not inhibit and actual[:0x3c00]==app and actual[0x3c00:]==ref[0x3c00:],name+" rollback mapping failed")
        print("PASS:",name,"120 pages match; boot region unchanged in offline model")
    print("PASS: matching verified EEPROM backups; no hardware access")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("rollback","model","reference","backup_a","backup_b"):
        p.add_argument(name,type=Path)
    p.add_argument("expected_backup_hash")
    a=p.parse_args()
    verify(a.rollback,a.model,a.reference,a.backup_a,a.backup_b,a.expected_backup_hash)
if __name__=="__main__":main()

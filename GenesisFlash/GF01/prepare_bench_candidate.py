"""Prepare a private HW46 bench candidate with the existing local updater model.
No USB access. Does not publish firmware, EEPROM, or transfer data.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
from update_protocol import validate_inputs, check
from verify_rollback_model import verify

REF_SHA="74dd842393635f4e0e582eb5e673ebbeeec66c7980413c9773c53d13d9c5e1c9"
def sha(data):return hashlib.sha256(data).hexdigest()

def prepare(a):
    audit=json.loads((a.audit/"audit_manifest.json").read_text())
    check(audit["status"]=="OFFLINE_ONLY_NOT_FOR_FLASH" and audit["protocol"]==4,"unexpected audit status")
    image=(a.audit/"GF01_R4_NOT_FOR_FLASH.application.bin").read_bytes()
    check(sha(image)==audit["application_sha256"],"audit image hash mismatch")
    verify(a.rollback,a.model,a.reference,a.backup_a,a.backup_b,a.backup_hash)
    reference=a.reference.read_bytes();eeprom=a.backup_a.read_bytes()
    check(sha(reference)==REF_SHA,"reference mismatch")
    check(sha(eeprom)==a.backup_hash,"backup mismatch")
    spec=importlib.util.spec_from_file_location("local_existing_model",a.model)
    model=importlib.util.module_from_spec(spec);spec.loader.exec_module(model)
    stream=b"".join(model.packetize(reference,image))
    packets=validate_inputs(image,stream,audit["application_sha256"])
    new,count,header,inhibit=model.model(reference,eeprom,packets)
    check(count==120 and header and not inhibit and new[:0x3c00]==image and new[0x3c00:]==reference[0x3c00:],"candidate mapping mismatch")
    # Regenerate known existing packet streams as a consistency check.
    for name in ("hxc7","hxca","hxcb"):
        old=(a.rollback/(name+".application.bin")).read_bytes()
        check(b"".join(model.packetize(reference,old))==(a.rollback/(name+".packets")).read_bytes(),name+" producer consistency")
    a.output.mkdir(parents=True,exist_ok=True)
    (a.output/"gf01_r4.application.bin").write_bytes(image)
    (a.output/"gf01_r4.packets").write_bytes(stream)
    manifest={"status":"ISOLATED_BENCH_CANDIDATE_UNQUALIFIED","protocol":4,"hardware":"HW46",
        "application_sha256":sha(image),"packets_sha256":sha(stream),"application_bytes":len(image),
        "packet_count":len(packets),"offline_mapping_verified":True,"physical_validation":False,
        "reference_sha256":REF_SHA,"rollback_sha256":audit["rollback_app_hashes"]}
    (a.output/"candidate_manifest.json").write_text(json.dumps(manifest,indent=2)+"\n")
    print(json.dumps(manifest,indent=2))
    print("PASS: candidate and legacy packet producer/model consistency; no device access")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("audit","rollback","model","reference","backup_a","backup_b"):
        p.add_argument(name,type=Path)
    p.add_argument("backup_hash")
    p.add_argument("output",type=Path)
    prepare(p.parse_args())
if __name__=="__main__":main()

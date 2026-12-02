"""HW46 GF01 first isolated bench installer.
Default --check: offline only. No ECU traffic. No automatic retry/rollback.
Requires existing private lab packages and model. Do not run with OBD attached.
"""
import argparse
import binascii
import hashlib
import importlib.util
import json
import sys
import time
from dataclasses import asdict
from pathlib import Path
from update_protocol import check, update, validate_inputs
from legacy_bridge import LegacyBridge
from qualification import UsbBench
from verify_rollback_model import verify

ROOT=Path(__file__).resolve().parent
def sha(b):return hashlib.sha256(b).hexdigest()
def load_module(path,name):
    spec=importlib.util.spec_from_file_location(name,path)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    return mod

def preflight(a):
    m=json.loads((a.candidate/"candidate_manifest.json").read_text())
    check(m["status"]=="ISOLATED_BENCH_CANDIDATE_UNQUALIFIED" and m["protocol"]==4 and m["hardware"]=="HW46","candidate identity")
    app=(a.candidate/"gf01_r4.application.bin").read_bytes()
    raw=(a.candidate/"gf01_r4.packets").read_bytes()
    check(sha(raw)==m["packets_sha256"],"candidate packet SHA")
    packets=validate_inputs(app,raw,m["application_sha256"])
    verify(a.rollback,a.model,a.reference,a.backup_a,a.backup_b,a.backup_hash)
    ref=a.reference.read_bytes();ee=a.backup_a.read_bytes()
    model=load_module(a.model,"local_boot_model")
    actual,n,header,inhibit=model.model(ref,ee,packets)
    check(n==120 and header and not inhibit and actual[:0x3c00]==app and actual[0x3c00:]==ref[0x3c00:],"candidate model mismatch")
    old=(a.rollback/"hxcb.application.bin").read_bytes()
    check(sha(old)==m["rollback_sha256"]["hxcb"],"source fallback SHA")
    print("PASS: candidate CRC/SHA, all fallback packages, existing model mapping")
    return app,raw,m,old

class Channel:
    """Uses existing legacy Link, preserves buffered fresh boot identity.
    R4 exchange delegates to the already-existing isolated bench reader.
    Only HXCB-at-default-rate is supported by the first physical installer.
    """
    def __init__(self,dev,timeout_type,link_cls):
        self.d=dev;self.timeout_type=timeout_type;self.link_cls=link_cls
        self.baud=None;self.link=None
    def set_baud(self,baud):
        check(baud in (19200,460800),"bad baud")
        if baud==self.baud:return
        self.d.ctrl_transfer(0x40,3,{19200:0x809c,460800:0x4006}[baud],0,b"")
        self.d.ctrl_transfer(0x40,4,8,1,b"")
        self.baud=baud;self.link=self.link_cls(self.d,self.timeout_type)
    def drain_input(self):
        self.d.ctrl_transfer(0x40,0,1,1,b"")
        self.d.ctrl_transfer(0x40,0,2,1,b"")
        self.link=self.link_cls(self.d,self.timeout_type)
    def legacy_link(self):
        check(self.baud==19200 and self.link is not None,"legacy rate not configured")
        return self.link
    def legacy_boot_entry(self,link):
        # Unchanged legacy handshake from flash_lab.py.
        link.tx(b"R");time.sleep(.003)
        link.tx(b"BOOT"+binascii.crc_hqx(b"BOOT",0).to_bytes(2,"big"))
        check(link.exact(1,3)==b"R","legacy boot entry refused")
    def settle_after_handoff(self):
        pass # preserve early boot response in the same Link
    def fresh_boot_identity(self,link):
        # Source RX was cleared before source verification. Entry ACK was
        # consumed in order; any other following byte aborts the transfer.
        return link.rx(40)
    def settle_after_eot(self):
        time.sleep(4)
    def r4_exchange(self):
        check(self.baud==460800,"R4 rate not configured")
        reader=object.__new__(UsbBench);reader.d=self.d
        # UsbBench.exchange expects USBTimeoutError on its usb attribute.
        reader.usb=type("Timeouts",(),{"USBTimeoutError":self.timeout_type})
        return reader.exchange

class FirstInstallBridge(LegacyBridge):
    def __init__(self,channel,source_image,backup_hash):
        super().__init__(channel,"HXCB",source_image)
        self.backup_hash=backup_hash
    def confirm_source(self):
        source=super().confirm_source()
        for _ in range(2):
            self.link.tx(b"E")
            check(sha(self.link.exact(512,4))==self.backup_hash,"live source EEPROM mismatch")
        return source

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--candidate",type=Path,default=ROOT/"bench-candidate")
    for name in ("rollback","model","reference","backup-a","backup-b"):
        p.add_argument("--"+name,required=True,type=Path)
    p.add_argument("--backup-hash",required=True)
    mode=p.add_mutually_exclusive_group()
    mode.add_argument("--check",action="store_true")
    mode.add_argument("--inspect-isolated",action="store_true")
    mode.add_argument("--install-isolated",action="store_true")
    p.add_argument("--confirm-usb-only",action="store_true")
    p.add_argument("--confirm-hxcb-at-19200",action="store_true")
    p.add_argument("--confirm-application-sha")
    a=p.parse_args()
    app,raw,m,old=preflight(a)
    if not (a.inspect_isolated or a.install_isolated):
        print("OFFLINE CHECK ONLY: no USB access");return 0
    check(a.confirm_usb_only and a.confirm_hxcb_at_19200,"explicit USB-only and known source state required")
    if a.install_isolated:
        check(a.confirm_application_sha==m["application_sha256"],"explicit exact candidate approval required")
    # Hardware path imports only after offline validation and confirmations.
    import usb.core,usb.util,libusb_package
    legacy=load_module(a.rollback/"flash_lab.py","existing_legacy_updater")
    devices=list(usb.core.find(find_all=True,idVendor=0x0403,idProduct=0xfa24,
                                backend=libusb_package.get_libusb1_backend()))
    check(len(devices)==1 and devices[0].serial_number=="RT000001","expected exactly one known HW46 adapter")
    d=devices[0];old_latency=d.ctrl_transfer(0xc0,10,0,1,1)[0]
    out=ROOT/("gf01-bench-"+time.strftime("%Y%m%d_%H%M%S"));out.mkdir(exist_ok=False)
    try:
        d.ctrl_transfer(0x40,9,2,1,b"")
        bridge=FirstInstallBridge(Channel(d,usb.core.USBTimeoutError,legacy.Link),old,a.backup_hash)
        with (out/"session.log").open("w",encoding="utf8") as f:
            def log(msg):
                print(msg,flush=True);f.write(msg+"\n");f.flush()
            try:
                if a.inspect_isolated:
                    check(bridge.confirm_source()=="HXCB","source verification failed")
                    log("PASS: isolated source identity, application and EEPROM readbacks. No boot entry or flash writes.")
                    return 0
                result=update(bridge,app,raw,m["application_sha256"],offline_mapping_verified=True,log=log)
                log(json.dumps(asdict(result)))
                return 0 if result.state=="VERIFIED_APPLICATION" else 1
            except Exception as exc:
                log("STOP: "+str(exc)+"; no automatic retry or rollback")
                return 1
    finally:
        try:d.ctrl_transfer(0x40,9,old_latency,1,b"")
        finally:usb.util.dispose_resources(d)
        print("Log folder:",out)
if __name__=="__main__":sys.exit(main())

"""Exercise the concrete channel and legacy Link against fake USB packets."""
import hashlib
import importlib.util
from pathlib import Path
from unittest.mock import patch
from install_bench import Channel, FirstInstallBridge
from update_protocol import update
from qualification import Mock
from test_update_protocol import image_for,fake_stream,require

class Timeout(Exception):pass

class Device:
    def __init__(self,old,new,ee,fail=None):
        self.old=old;self.new=new;self.ee=ee;self.fail=fail
        self.baud=None;self.phase="source";self.rx=bytearray()
        self.count=0;self.eots=0;self.entries=0;self.ee_reads=0;self.app_reads=0
        self.mock=Mock(new)
    def ctrl_transfer(self,typ,req,val,index,data):
        require(typ==0x40,"unexpected control type")
        if req==3:self.baud={0x809c:19200,0x4006:460800}[val]
        elif req==0:self.rx.clear()
        elif req==4:require(val==8,"wrong UART format")
        else:raise AssertionError("unexpected control request")
        return 0
    def write(self,ep,data,timeout):
        require(ep==2,"wrong write endpoint")
        data=bytes(data)
        if self.baud==460800:
            require(self.phase=="target","wrong phase")
            self.rx.extend(self.mock.exchange(data))
        elif self.phase=="source":
            if data==b"I":self.rx.extend(b"HXCB")
            elif data==b"F":self.app_reads+=1;self.rx.extend(self.old+bytes(1024))
            elif data==b"E":
                self.ee_reads+=1
                self.rx.extend(bytes(512) if self.fail=="eeprom" else self.ee)
            elif data==b"R":self.phase="entry"
            else:raise AssertionError("unexpected source command")
        elif self.phase=="entry":
            require(data[:4]==b"BOOT" and len(data)==6,"wrong handoff request")
            require(self.app_reads==2 and self.ee_reads==2,"source not verified")
            self.entries+=1
            self.rx.extend(b"R"+(b"E" if self.fail=="identity" else b"F"))
            self.phase="boot"
        elif self.phase=="boot":
            if data==b"\x04":
                require(self.count==121,"early EOT")
                self.eots+=1;self.rx.extend(b"\x06");self.phase="target"
            else:
                self.count+=1;require(data[1]==self.count,"replay/out of order")
                self.rx.extend(b"\x15" if self.fail==self.count else b"\x06")
        else:raise AssertionError("unexpected write")
        return len(data)
    def read(self,ep,size,timeout):
        require(ep==0x81 and size==64,"wrong read endpoint")
        if not self.rx:raise Timeout()
        chunk=bytes(self.rx[:62]);del self.rx[:62]
        return b"\x01\x60"+chunk

def main():
    import argparse
    p=argparse.ArgumentParser();p.add_argument("legacy",type=Path);a=p.parse_args()
    spec=importlib.util.spec_from_file_location("prior_updater",a.legacy)
    legacy=importlib.util.module_from_spec(spec);spec.loader.exec_module(legacy)
    old=image_for(7);new=image_for(8);ee=b"e"*512
    with patch("install_bench.time.sleep"):
        for fail in (None,"eeprom","identity",60):
            d=Device(old,new,ee,fail)
            b=FirstInstallBridge(Channel(d,Timeout,legacy.Link),old,hashlib.sha256(ee).hexdigest())
            r=update(b,new,fake_stream(),hashlib.sha256(new).hexdigest(),offline_mapping_verified=True)
            if fail is None:
                require(r.state=="VERIFIED_APPLICATION" and r.readbacks==2 and d.count==121 and d.eots==1,"success")
            elif fail=="eeprom":require(r.state=="STOPPED_BEFORE_TRANSFER" and not d.entries and not d.count,"EEPROM guard")
            elif fail=="identity":require(r.state=="STOPPED_BEFORE_TRANSFER" and not d.count,"identity guard")
            else:require(r.state=="TRANSFER_UNCERTAIN" and d.count==60 and not d.eots,"ACK guard")
            print("PASS: concrete channel fake USB",fail or "success, buffered boot identity, baud change and two full readbacks")
if __name__=="__main__":main()

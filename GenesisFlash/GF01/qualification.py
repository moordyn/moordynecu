"""Offline/isolated-bench GF01 R4 qualification runner.
Default is deterministic mock transport; never installs firmware or sends CAN.
Bench requires deliberate isolation confirmation; no ECU access.
"""
import argparse
import json
import secrets
import struct
import time
import sys
from pathlib import Path
# Support both the repository tree and the flat private lab directory.
sys.path.insert(0,str(Path(__file__).resolve().parent / 'host'))
from host_codec import Frame, Parser, ConfigSession, encode

def require(ok,message):
    if not ok:
        raise RuntimeError(message)

class Mock:
    def __init__(self,image):
        self.image=image;self.reset_count=0;self.reconnect()
    def reconnect(self):
        self.parser=Parser();self.ticket=None;self.uptime=0;self.ctrl=0
    def exchange(self,wire):
        req=self.parser.feed(wire)
        require(len(req)==1,"mock request framing")
        f=req[0]; k=f.kind
        self.uptime+=100
        if k==1:p=b"GF01\x04"
        elif k==2:p=struct.pack("<BBII",1,0,0,0)
        elif k==3:p=bytes((0,1))+bytes(28)
        elif k==4:p=struct.pack("<BBHI",4,32,1023,460800)
        elif k==5:p=struct.pack("<BBBB7I",8 if self.reset_count else 1,int(bool(self.reset_count)),1,0,self.uptime,self.ctrl,0,0,0,0,0)
        elif k==6:self.ticket=(f.payload,f.seq+1);p=f.payload
        elif k in (7,8):
            require(self.ticket==(f.payload,f.seq),"mock ticket");self.ticket=None
            if k==7:self.ctrl+=1;p=struct.pack("<BIII",1,0,0,0)
            else:self.reset_count+=1;p=b"\x01"
        elif k==9:p=b"\x01\x80\x80"+bytes(13)
        elif k==10:
            at=int.from_bytes(f.payload,"little");p=f.payload+self.image[at:at+30]
        elif k==11:p=struct.pack("<II",self.uptime,0)
        else:raise RuntimeError("unsupported qualification command")
        return encode(Frame(k|128,f.seq,p))

class UsbBench:
    """Only GF01 binary requests over isolated adapter USB, not updater."""
    def __init__(self):
        import usb.core,libusb_package
        self.usb=usb.core
        devices=list(usb.core.find(find_all=True,idVendor=0x0403,idProduct=0xfa24,
                                  backend=libusb_package.get_libusb1_backend()))
        require(len(devices)==1,"expected exactly one matching adapter")
        self.d=devices[0]
        require(self.d.serial_number=="RT000001","unexpected adapter identity")
        self.old_latency=self.d.ctrl_transfer(0xc0,10,0,1,1)[0]
        self.reconnect()
    def reconnect(self):
        # FT232R divisor 6.5 -> about 461538 baud, 8N1. 
        # Actual physical timing must be verified in the isolated test.
        self.d.ctrl_transfer(0x40,3,0x4006,0,b"")
        self.d.ctrl_transfer(0x40,4,8,1,b"")
        self.d.ctrl_transfer(0x40,9,2,1,b"")
        self.d.ctrl_transfer(0x40,0,1,1,b"")
        self.d.ctrl_transfer(0x40,0,2,1,b"")
    def close(self):
        self.d.ctrl_transfer(0x40,9,self.old_latency,1,b"")
    def exchange(self,wire):
        require(self.d.write(0x02,wire,timeout=1000)==len(wire),"short USB write")
        p=Parser();out=bytearray();end=time.monotonic()+2
        while time.monotonic()<end:
            try: raw=bytes(self.d.read(0x81,64,timeout=100))
            except self.usb.USBTimeoutError:continue
            require(len(raw)>=2 and not raw[1]&0x1e,"FTDI line error")
            out.extend(raw[2:]);frames=p.feed(raw[2:])
            require(not p.errors and len(out)<=84,"malformed/overlong reply")
            if frames:
                require(len(frames)==1 and not p.body and not p.escape,"extra reply bytes")
                return bytes(out)
        raise RuntimeError("response timeout; no replay")

def qualify(link,image,count,resets,settle=0):
    session=None; transactions=0;latencies=[]
    def request(k,arg=None):
        nonlocal transactions
        wire=session.request(k,arg)
        start=time.perf_counter_ns()
        try:
            p=Parser();frames=p.feed(link.exchange(wire))
            require(len(frames)==1 and p.errors==0 and not p.body,"bad response framing")
            result=session.accept(frames[0])
        except Exception:
            session.fault();raise
        transactions+=1
        latencies.append((time.perf_counter_ns()-start)/1e6)
        return result
    def fresh():
        nonlocal session
        link.reconnect();session=ConfigSession()
        session.next_seq=secrets.randbelow(0x7fffffff)
        require(request(1)==b"GF01\x04","identity")
        require(request(4)==(4,32,1023,460800),"capability")
        d=request(5);require(d[2:4]==(1,0),"controller not healthy")
        require(not any(d[6:]),"fault counters nonzero")
        return d
    def reset(k):
        token=secrets.randbelow(0xffffffff)+1
        request(6,token)
        result=request(k)
        require(result==(1,0,0,0) if k==7 else result==b"\x01","reset not acknowledged")
        if settle and k==8:time.sleep(settle)
        return fresh()
    fresh()
    for repeat in range(2):
        actual=b"".join(request(10,at) for at in range(0,0x3c00,30))
        require(actual==image,"application readback differs")
    reg=request(9)
    require(reg[0]==1 and reg[1]&0xe0==0x80,"controller config readback")
    sample=request(3)
    require(sample["status"]==0 and sample["restored"],"isolated sample was not empty/restored")
    prev=None
    for i in range(count):
        if i%16==0:
            d=request(5);require(d[2:4]==(1,0) and not any(d[6:]),"fault counters nonzero")
        else:
            tick,errors=request(11);require(errors==0,"parser errors")
            if prev is not None:require((tick-prev)&0xffffffff<0x80000000,"uptime regressed")
            prev=tick
    reset(7)
    for _ in range(resets):
        d=reset(8)
        require(d[1]==1,"requested reset reason not retained")
    ordered=sorted(latencies)
    return {"transactions":transactions,"stress_requests":count,"adapter_reset_cycles":resets,
            "controller_resets":1,"full_readbacks":2,"median_ms":ordered[len(ordered)//2],
            "p95_ms":ordered[int((len(ordered)-1)*.95)],"max_ms":ordered[-1]}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("image",type=Path)
    p.add_argument("--bench-isolated",action="store_true",help="explicitly confirm USB-only isolated adapter")
    p.add_argument("--count",type=int,default=10000)
    p.add_argument("--resets",type=int,default=100)
    p.add_argument("--report",type=Path)
    a=p.parse_args()
    require(1<=a.count<=100000 and 1<=a.resets<=1000,"test bounds")
    image=a.image.read_bytes()
    require(len(image)==0x3c00,"application size")
    link=UsbBench() if a.bench_isolated else Mock(image)
    try:
        result=qualify(link,image,a.count,a.resets,settle=4 if a.bench_isolated else 0)
        result["mode"]="ISOLATED_BENCH" if a.bench_isolated else "MOCK_ONLY"
        result["physical_validation"]=a.bench_isolated
        print(json.dumps(result,indent=2))
        if a.report:a.report.write_text(json.dumps(result,indent=2)+"\n")
    finally:
        if a.bench_isolated:link.close()
if __name__=="__main__":
    main()

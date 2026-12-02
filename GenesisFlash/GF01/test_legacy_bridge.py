"""Bridge integration tests with fake serial/USB channel only."""
import hashlib
from legacy_bridge import LegacyBridge
from update_protocol import update
from test_update_protocol import image_for, fake_stream, require
from qualification import Mock
from host_codec import Frame, Parser, encode

class Channel:
    def __init__(self,source,old,new,fail=None):
        self.source=source;self.old=old;self.new=new;self.fail=fail
        self.baud=None;self.phase="source";self.queued=b""
        self.count=0;self.legacy_reads=0;self.eots=0;self.entries=0
        self.mock=None
    def set_baud(self,baud):self.baud=baud
    def drain_input(self):self.queued=b""
    def legacy_link(self):
        require(self.baud==19200,"wrong legacy baud")
        return self
    def tx(self,data):
        if self.phase=="source":
            if data==b"I":self.queued=b"HXCB"
            elif data==b"F":
                self.legacy_reads+=1
                img=image_for(99) if self.fail=="old_readback" else self.old
                self.queued=img+bytes(1024)
            else:raise AssertionError("unexpected legacy command")
        elif self.phase=="boot":
            if data==b"\x04":
                require(self.count==121,"early EOT")
                self.eots+=1;self.queued=b"\x06"
            else:
                require(len(data)==133 and data[1]==self.count+1,"unexpected packet")
                self.count+=1;self.queued=b"\x15" if self.fail==self.count else b"\x06"
        else:raise AssertionError("unexpected legacy write")
    def exact(self,n,seconds):
        require(len(self.queued)==n,"short mocked read");r=self.queued;self.queued=b"";return r
    def rx(self,seconds):
        r=self.queued;self.queued=b"";return r[0] if r else None
    def legacy_boot_entry(self,link):
        require(self.phase=="source" and self.baud==19200 and self.legacy_reads==2,"legacy source not verified")
        self.entries+=1;self.phase="boot"
    def settle_after_handoff(self):require(self.phase=="boot","handoff failed")
    def fresh_boot_identity(self,link):
        require(self.phase=="boot" and self.baud==19200,"wrong boot state")
        return 0x45 if self.fail=="boot_id" else 0x46
    def settle_after_eot(self):
        require(self.eots==1,"EOT missing")
        self.phase="target"
    def r4_exchange(self):
        require(self.baud==460800,"wrong R4 baud")
        m=Mock(self.old if self.phase=="source" else self.new)
        def exchange(wire):
            q=Parser().feed(wire)[0]
            if q.kind==12:
                require(self.phase=="source" and m.ticket==(q.payload,q.seq),"bad R4 handoff")
                self.entries+=1;self.phase="boot";m.ticket=None
                return encode(Frame(0x8c,q.seq,b"\x01"))
            return m.exchange(wire)
        return exchange

def main():
    old=image_for(11);new=image_for(12);raw=fake_stream();sha=hashlib.sha256(new).hexdigest()
    for source in ("HXCB","GF01-R4"):
        for fail in (None,"boot_id",60):
            ch=Channel(source,old,new,fail);b=LegacyBridge(ch,source,old)
            r=update(b,new,raw,sha,offline_mapping_verified=True)
            if fail is None:require(r.state=="VERIFIED_APPLICATION" and r.readbacks==2 and ch.count==121 and ch.eots==1,"bridge success")
            elif fail=="boot_id":require(r.state=="STOPPED_BEFORE_TRANSFER" and ch.count==0,"bad identity stop")
            else:require(r.state=="TRANSFER_UNCERTAIN" and ch.count==60 and ch.eots==0,"bridge failure stop")
            require(ch.entries==1,"entry count")
        print("PASS:",source,"to R4 mock bridge, baud transition, identity gate, transfer failure")
    ch=Channel("HXCB",old,new,"old_readback")
    r=update(LegacyBridge(ch,"HXCB",old),new,raw,sha,offline_mapping_verified=True)
    require(r.state=="STOPPED_BEFORE_TRANSFER" and ch.entries==0 and ch.count==0,"source mismatch stop")
    print("PASS: source application mismatch blocks boot entry")
if __name__=="__main__":main()

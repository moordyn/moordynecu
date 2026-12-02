"""Offline transaction tests. Synthetic packet payloads are not firmware.
No USB imports and no production packet generation.
"""
import binascii
import hashlib
import struct
from update_protocol import update, R4Session, APP_SIZE, UpdateError
from host_codec import Frame, Parser, encode
from qualification import Mock

def require(ok,message):
    if not ok:raise AssertionError(message)

def image_for(seed):
    data=bytes([seed])*(APP_SIZE-2)
    return data+binascii.crc_hqx(data,0xab76).to_bytes(2,"big")

def fake_stream():
    # Dummy data solely for exercising envelope and state transitions.
    payload=bytes(128)
    crc=binascii.crc_hqx(payload,0).to_bytes(2,"big")
    return b"".join(bytes((1,i,255-i))+payload+crc for i in range(1,122))

class FakeTransport:
    def __init__(self,image,fail=None,source="HXCB"):
        self.image=image;self.fail=fail;self.source=source
        self.entered=0;self.sent=0;self.eot=0;self.connections=0
    def confirm_source(self):return self.source
    def enter_bootloader(self):
        self.entered+=1
        if self.fail=="entry":raise RuntimeError("entry failed")
    def wait_fresh_identity(self):return 0x45 if self.fail=="identity" else 0x46
    def send_packet(self,p):
        self.sent+=1
        require(p[1]==self.sent,"out-of-order/replayed packet")
        return 0x15 if self.fail==self.sent else 6
    def finish_transfer(self):
        self.eot+=1;return 0x15 if self.fail=="eot" else 6
    def connect_r4(self):
        self.connections+=1
        if self.fail=="reconnect":raise RuntimeError("reconnect timeout")
        img=image_for(8) if self.fail=="readback" or (self.fail=="repeat" and self.connections==2) else self.image
        m=Mock(img)
        def exchange(wire):
            raw=m.exchange(wire)
            if self.fail=="stale":
                q=Parser().feed(wire)[0];r=Parser().feed(raw)[0]
                return encode(Frame(r.kind,(q.seq+1)&0xffffffff,r.payload))
            if self.fail=="extra":return b"\x00"+raw
            return raw
        return exchange

def main():
    image=image_for(7);sha=hashlib.sha256(image).hexdigest();packets=fake_stream()
    def run(t,**kw):
        return update(t,image,kw.get("packets",packets),kw.get("sha",sha),offline_mapping_verified=kw.get("verified",True))
    t=FakeTransport(image);r=run(t)
    require((r.state,r.acknowledged_packets,r.eot_acknowledged,r.readbacks)==("VERIFIED_APPLICATION",121,True,2),"success")
    require((t.entered,t.sent,t.eot,t.connections)==(1,121,1,2),"wrong successful operation counts")
    for failure in range(1,122):
        t=FakeTransport(image,failure);r=run(t)
        require(r.state=="TRANSFER_UNCERTAIN" and t.sent==failure and r.acknowledged_packets==failure-1 and not t.eot and not t.connections,"ACK fail closed")
    print("PASS: all 121 packet failure points stop without replay")
    for fail in ("entry","identity"):
        t=FakeTransport(image,fail);r=run(t)
        require(r.state=="STOPPED_BEFORE_TRANSFER" and not t.sent,"pre-transfer stop")
    for fail in ("eot","reconnect","readback","repeat","stale","extra"):
        t=FakeTransport(image,fail);r=run(t)
        require(r.state=="TRANSFER_UNCERTAIN" and t.sent==121 and t.eot==1 and r.readbacks==(1 if fail=="repeat" else 0),"post-transfer stop")
    for args in ({"verified":False},{"sha":"wrong"},{"packets":packets[:-1]},{"packets":packets[:5]+bytes([packets[5]^1])+packets[6:]}):
        t=FakeTransport(image);r=run(t,**args)
        require(r.state=="STOPPED_BEFORE_TRANSFER" and not t.entered and not t.sent,"preflight stop")
    t=FakeTransport(image,source="UNKNOWN");r=run(t)
    require(r.state=="STOPPED_BEFORE_TRANSFER" and not t.entered,"source rejection")
    print("PASS: input gates, source identity, boot identity, EOT, reconnect, stale/extra reply and both readback failures")
    for status in (0,1):
        m=Mock(image)
        def exchange(wire):
            q=Parser().feed(wire)[0]
            if q.kind==12:
                require(m.ticket==(q.payload,q.seq),"handoff ticket")
                m.ticket=None
                return encode(Frame(0x8c,q.seq,bytes([status])))
            return m.exchange(wire)
        s=R4Session(exchange);s.identify()
        try:s.boot_handoff()
        except UpdateError:require(status==0,"unexpected refusal")
        else:require(status==1 and s.session.faulted,"unsafe handoff")
    print("PASS: guarded R4 boot handoff accepted/refused; session invalidated")
    print("PASS: successful synthetic 121-packet transfer with two exact readbacks")
if __name__=="__main__":main()

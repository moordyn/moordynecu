"""GF01 R4 update transaction orchestration. No hardware access by itself.

Transport is injected. The caller must separately establish the isolated
bench setup and qualify the existing bootloader and packet producer.
An ACK is not proof of flash contents. Never retry an uncertain transfer.
"""
from dataclasses import dataclass
import binascii
import hashlib
import secrets
import struct
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent/"host"))
from host_codec import ConfigSession, Parser, Frame, encode

APP_SIZE=0x3c00
PACKET_COUNT=121
PACKET_SIZE=133

class UpdateError(RuntimeError):
    pass

def check(ok, message):
    if not ok:
        raise UpdateError(message)

@dataclass(frozen=True)
class Result:
    state: str
    acknowledged_packets: int
    eot_acknowledged: bool
    readbacks: int
    detail: str

class R4Session:
    """Strict application-side exchange, fresh sequence seed per connection."""
    def __init__(self, exchange):
        self.exchange=exchange
        self.session=ConfigSession()
        self.session.next_seq=secrets.randbelow(0x7fffffff)

    def request(self,kind,arg=None):
        try:
            wire=self.session.request(kind,arg)
            parser=Parser()
            raw=self.exchange(wire)
            frames=parser.feed(raw)
            check(0<len(raw)<=84 and raw[0]==0x7e and raw[-1]==0x7e
                  and len(frames)==1 and parser.errors==0 and not parser.body
                  and not parser.escape and not parser.bad,"invalid R4 response")
            return self.session.accept(frames[0])
        except Exception:
            self.session.fault()
            raise

    def identify(self):
        check(self.request(1)==b"GF01\x04","unexpected application identity")
        check(self.request(4)==(4,32,1023,460800),"unexpected capabilities")
        d=self.request(5)
        check(d[2:4]==(1,0) and not any(d[6:]),"application/controller fault")
        return d

    def verify(self, image):
        check(len(image)==APP_SIZE and not binascii.crc_hqx(image,0xab76),"invalid expected image")
        actual=b"".join(self.request(10,at) for at in range(0,APP_SIZE,30))
        check(actual==image,"application readback mismatch")
        return hashlib.sha256(actual).hexdigest()

    def boot_handoff(self):
        reg=self.request(9)
        check(reg[0]==1 and (reg[1]&0xe0)==0x80,"controller configuration unconfirmed")
        token=secrets.randbelow(0xffffffff)+1
        self.request(6,token)
        check(self.request(12)==b"\x01","bootloader handoff refused")
        # ACK is application-side only. The next step must observe fresh
        # HW46 identity through a separate, qualified transport.
        check(self.session.faulted,"session was not invalidated")

def validate_inputs(image,packet_stream,expected_sha):
    check(len(image)==APP_SIZE and not binascii.crc_hqx(image,0xab76),"invalid application CRC/size")
    check(hashlib.sha256(image).hexdigest()==expected_sha,"application SHA mismatch")
    check(len(packet_stream)==PACKET_COUNT*PACKET_SIZE,"invalid transfer size")
    packets=[packet_stream[i:i+PACKET_SIZE] for i in range(0,len(packet_stream),PACKET_SIZE)]
    for i,p in enumerate(packets,1):
        check(p[:3]==bytes((1,i,255-i)) and not binascii.crc_hqx(p[3:],0),"invalid packet framing")
    # This checks envelope only. An independently verified offline
    # packet producer/model must prove the payload maps to the target.
    return packets

def update(transport,image,packet_stream,expected_sha,*,offline_mapping_verified=False,log=lambda msg:None):
    """Dependency-injected state machine. No auto rollback, no auto retries.

    Transport contract: confirm_source, enter_bootloader, wait_fresh_identity,
    send_packet, finish_transfer, connect_r4. The identity method must ensure
    the byte is fresh. Connect returns a new R4 exchange function.
    """
    ack=0;eot=False;reads=0;transfer_started=False
    try:
        packets=validate_inputs(image,packet_stream,expected_sha)
        check(offline_mapping_verified,"packet-to-image mapping not independently verified")
        check(transport.confirm_source() in ("HXCB","GF01-R4"),"unexpected source")
        transport.enter_bootloader()
        check(transport.wait_fresh_identity()==0x46,"HW46 identity missing")
        for i,p in enumerate(packets,1):
            transfer_started=True
            check(transport.send_packet(p)==6,f"packet {i}: ACK missing")
            ack+=1
            log(f"packet {i}/{PACKET_COUNT} acknowledged")
        check(transport.finish_transfer()==6,"EOT not acknowledged")
        eot=True
        for i in range(2):
            session=R4Session(transport.connect_r4())
            session.identify()
            session.verify(image)
            reads+=1
            log(f"application readback {i+1}/2 verified")
        return Result("VERIFIED_APPLICATION",ack,eot,reads,"application bytes match; bootloader/EEPROM not read")
    except Exception as e:
        state="TRANSFER_UNCERTAIN" if transfer_started else "STOPPED_BEFORE_TRANSFER"
        log(f"{state}: {e}; no automatic retry or rollback")
        return Result(state,ack,eot,reads,str(e))

"""Compatibility bridge for the existing HW46 updater Link.
The caller supplies an already-qualified isolated adapter transport.
No USB enumeration, package generation, or executable install entry point.
"""
import binascii
from update_protocol import R4Session, check

class LegacyBridge:
    def __init__(self, channel, source, source_image):
        """channel provides legacy_link(), r4_exchange(), set_baud(),
        drain_input(), and settle_after_handoff()/settle_after_eot().
        The channel owns USB identity, isolation and timing verification.
        """
        check(source in ("HXCB","GF01-R4"),"unsupported source")
        check(len(source_image)==0x3c00 and not binascii.crc_hqx(source_image,0xab76),"bad source image")
        self.channel=channel;self.source=source;self.image=source_image
        self.state="NEW";self.link=None;self.r4=None

    def confirm_source(self):
        check(self.state=="NEW","source already checked")
        if self.source=="HXCB":
            self.channel.set_baud(19200)
            self.channel.drain_input()
            self.link=self.channel.legacy_link()
            self.link.tx(b"I")
            check(self.link.exact(4,3)==b"HXCB","legacy source identity")
            for _ in range(2):
                self.link.tx(b"F")
                check(self.link.exact(16384,20)[:0x3c00]==self.image,"legacy source readback mismatch")
        else:
            self.channel.set_baud(460800)
            self.channel.drain_input()
            self.r4=R4Session(self.channel.r4_exchange())
            self.r4.identify()
            self.r4.verify(self.image)
            self.r4.verify(self.image)
        self.state="SOURCE_CONFIRMED"
        return self.source

    def enter_bootloader(self):
        check(self.state=="SOURCE_CONFIRMED","source not verified")
        self.state="ENTRY_UNCERTAIN"
        if self.source=="HXCB":
            # Exact existing legacy updater handshake, kept in channel
            # because its pacing and isolation are hardware-specific.
            self.channel.legacy_boot_entry(self.link)
        else:
            self.r4.boot_handoff()
        self.channel.settle_after_handoff()
        self.channel.set_baud(19200)
        self.link=self.channel.legacy_link()
        self.state="AWAIT_IDENTITY"

    def wait_fresh_identity(self):
        check(self.state=="AWAIT_IDENTITY","boot entry not attempted")
        # Must come from new bootloader epoch, not a buffered source reply.
        identity=self.channel.fresh_boot_identity(self.link)
        if identity==0x46:self.state="BOOT_CONFIRMED"
        return identity

    def send_packet(self,p):
        check(self.state=="BOOT_CONFIRMED","boot identity not verified")
        self.state="PACKET_UNCERTAIN"
        self.link.tx(p)
        ack=self.link.rx(.95)
        if ack==6:self.state="BOOT_CONFIRMED"
        return ack

    def finish_transfer(self):
        check(self.state=="BOOT_CONFIRMED","transfer fault")
        self.state="EOT_UNCERTAIN"
        self.link.tx(b"\x04")
        ack=self.link.rx(.95)
        if ack==6:
            self.channel.settle_after_eot()
            self.state="VERIFY"
        return ack

    def connect_r4(self):
        check(self.state=="VERIFY","EOT not verified")
        self.channel.set_baud(460800)
        self.channel.drain_input()
        return self.channel.r4_exchange()

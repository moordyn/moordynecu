"""GF01 R6 -> R7 adapter installer (adapter firmware only, never the ECU).

Same proven sequence as the R5->R6 install: verify installed R6 by full
readback, maintenance ticket + watchdog reset, switch to 19200 and wait for a
fresh HW46 boot identity, 120 ACKed pages + header, EOT, then two complete R7
application readbacks and controller health. No automatic retry or rollback.

  py install_r7.py --check                         offline package check only
  py install_r7.py --install --obd-unplugged --confirm-sha <R7 application sha256>
"""
import argparse, hashlib, json, secrets, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from update_protocol import R4Session, check, validate_inputs
from gf01_r7 import Session as R7Session

SOURCE_SHA = "c5d492bd7f1537242337eea3feb12d858f2327638053a0c51185e3b06827692d"   # installed R6
EEPROM_SHA = "af880323caa46d9efec50fd3dd471cde988263ab062e6f2955b001261898ad53"
def sha(b): return hashlib.sha256(b).hexdigest()


def preflight(old):
    sys.path.append(str(old))
    import validate
    from verify_rollback_model import verify
    m = json.loads((ROOT / "manifest.json").read_text())
    target = (ROOT / "gf01_r7.application.bin").read_bytes()
    raw = (ROOT / "gf01_r7.packets").read_bytes()
    source = (ROOT.parent / "GF01_R6_Bench/gf01_r6.application.bin").read_bytes()
    check(m["hardware"] == "HW46" and m["protocol"] == 7 and m["source_sha256"] == SOURCE_SHA, "manifest identity")
    check(sha(target) == m["application_sha256"] and sha(raw) == m["packets_sha256"], "package hashes")
    check(len(source) == 0x3c00 and sha(source) == SOURCE_SHA, "R6 source image")
    packets = validate_inputs(target, raw, m["application_sha256"])
    ref = old / "reference/Flash1.96_HW_0x46.bin"; a = old / "backups/eeprom_1.bin"; b = old / "backups/eeprom_2.bin"
    verify(old / "rollback", old / "validate.py", ref, a, b, EEPROM_SHA)
    reference = ref.read_bytes()
    actual, n, header, inhibit = validate.model(reference, a.read_bytes(), packets)
    check(n == 120 and header and not inhibit and actual[:0x3c00] == target and actual[0x3c00:] == reference[0x3c00:],
          "packet mapping")
    print("PASS: R6/R7 hashes, R7 packet mapping, rollback packages and EEPROM backups", flush=True)
    return source, target, packets, m["application_sha256"]


class UsbTransport:
    def __init__(self, old):
        import usb.core, usb.util, libusb_package, importlib.util
        self.usb = usb.core; self.util = usb.util
        spec = importlib.util.spec_from_file_location("existing_hw46_link", old / "rollback/flash_lab.py")
        module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        self.Link = module.Link
        devices = list(self.usb.find(find_all=True, idVendor=0x0403, idProduct=0xfa24,
                                     backend=libusb_package.get_libusb1_backend()))
        check(len(devices) == 1 and devices[0].serial_number == "RT000001", "expected one known adapter")
        self.d = devices[0]; self.old_latency = self.d.ctrl_transfer(0xc0, 10, 0, 1, 1)[0]
        self.link = None

    def configure_115200(self):
        self.d.ctrl_transfer(0x40, 3, 0x001a, 0, b"")
        self.d.ctrl_transfer(0x40, 4, 8, 1, b"")
        self.d.ctrl_transfer(0x40, 9, 2, 1, b"")
        self.d.ctrl_transfer(0x40, 0, 1, 1, b"")
        self.d.ctrl_transfer(0x40, 0, 2, 1, b"")

    def exchange(self, wire):
        from qualification import UsbBench
        reader = object.__new__(UsbBench); reader.d = self.d; reader.usb = self.usb
        return reader.exchange(wire)

    def r6_session(self):
        self.configure_115200()
        s = R4Session(self.exchange); s.session.expected_version = 6
        return s

    def r7_session(self):
        self.configure_115200()
        from gf01_r7 import UsbPort
        port = object.__new__(UsbPort); port.d = self.d; port.usb = self.usb
        s = R7Session(port.exchange); s.identify()
        return s

    def enter_boot(self, s):
        check(s.request(6, secrets.randbelow(0xffffffff) + 1) is not None, "reset ticket")
        check(s.request(8) == b"\x01", "watchdog reset ACK")
        self.d.ctrl_transfer(0x40, 3, 0x809c, 0, b"")          # 19200 immediately (proven sequence)
        self.link = self.Link(self.d, self.usb.USBTimeoutError)
        check(self.link.rx(10) == 0x46, "fresh HW46 identity absent")

    def packet(self, p):
        self.link.tx(p); return self.link.rx(.95)

    def finish(self):
        self.link.tx(b"\x04"); r = self.link.rx(.95)
        if r == 6: time.sleep(4)
        return r

    def close(self):
        try: self.d.ctrl_transfer(0x40, 9, self.old_latency, 1, b"")
        finally: self.util.dispose_resources(self.d)


def run(t, source, target, packets, install, log):
    ack = 0; started = False; reads = 0
    try:
        s = t.r6_session()
        check(s.request(1) == b"GF01\x06", "R6 identity")
        check(s.request(4) == (6, 32, 4095, 115200), "R6 capabilities")
        log("R6 diagnostics: " + str(s.request(5)))
        log("R6 source SHA256: " + s.verify(source))
        if not install:
            return {"state": "SOURCE_VERIFIED"}
        t.enter_boot(s); log("PASS: watchdog reset and fresh HW46 identity")
        for i, p in enumerate(packets, 1):
            started = True
            check(t.packet(p) == 6, f"packet {i} ACK missing"); ack += 1
            if i % 20 == 0 or i == len(packets): log(f"packet {i}/{len(packets)} acknowledged")
        check(t.finish() == 6, "EOT ACK missing"); log("EOT acknowledged")
        for i in range(2):
            r7 = t.r7_session()
            got = r7.readback(); check(got == target, "R7 readback mismatch")
            reads += 1; log(f"R7 readback {i + 1}/2 SHA256: {sha(got)}")
        d = r7.diagnostics(); r = r7.registers()
        log("R7 diagnostics: " + json.dumps(d)); log("R7 registers: " + json.dumps(r))
        check(d["controller_ok"] == 1 and d["link_fault"] == 0, "R7 controller check")
        check(r["ok"] == 1 and r["CANSTAT"] & 0xe0 == 0x80, "R7 configuration mode")
        return {"state": "R7_INSTALLED_VERIFIED", "acknowledged_packets": ack, "readbacks": reads}
    except Exception as exc:
        state = "APPLICATION_VERIFIED_CONTROLLER_UNQUALIFIED" if reads == 2 else "TRANSFER_UNCERTAIN" if started else "STOPPED_BEFORE_TRANSFER"
        log(f"{state}: {exc}; no automatic retry or rollback")
        return {"state": state, "acknowledged_packets": ack, "readbacks": reads, "detail": str(exc)}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--r4-dir", type=Path, default=ROOT.parent / "GF01_R4_Bench")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--check", action="store_true")
    g.add_argument("--inspect", action="store_true", help="verify installed R6 by readback; no install")
    g.add_argument("--install", action="store_true")
    p.add_argument("--obd-unplugged", action="store_true")
    p.add_argument("--confirm-sha")
    a = p.parse_args()
    source, target, packets, target_sha = preflight(a.r4_dir.resolve())
    if not (a.inspect or a.install):
        print("OFFLINE CHECK ONLY: no hardware access"); return 0
    if a.install:
        check(a.obd_unplugged, "unplug the adapter from the OBD port first, then add --obd-unplugged")
        check(a.confirm_sha == target_sha, "pass --confirm-sha with the R7 application SHA256 from manifest.json")
    folder = ROOT / ("r7-session-" + time.strftime("%Y%m%d_%H%M%S")); folder.mkdir()
    with (folder / "session.log").open("w", encoding="utf8") as f:
        def log(msg): print(msg, flush=True); f.write(msg + "\n"); f.flush()
        t = UsbTransport(a.r4_dir.resolve())
        try:
            result = run(t, source, target, packets, a.install, log); log(json.dumps(result))
        finally:
            t.close()
    print("Log folder:", folder)
    return 0 if result["state"] in ("SOURCE_VERIFIED", "R7_INSTALLED_VERIFIED") else 1


if __name__ == "__main__":
    sys.exit(main())

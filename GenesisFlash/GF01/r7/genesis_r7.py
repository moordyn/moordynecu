"""GenesisFlash R7 laptop tool. One entry point, read-only toward the ECU.

  py genesis_r7.py status                 adapter identity, health, registers
  py genesis_r7.py qualify                internal loopback qualification (bus-safe)
  py genesis_r7.py listen --seconds 10    passive listen-only capture (bus-safe)
  py genesis_r7.py identify --vehicle     OBD mode 09 + CCP identity (transmits requests)
  py genesis_r7.py read-cal --vehicle     two-pass CCP calibration backup + CVN check

--simulate runs any command against fake_r7 (offline, not hardware evidence).
No command writes ECU memory. Every run saves a JSON log next to this file.
"""
import argparse, hashlib, json, os, random, sys, time, traceback
from pathlib import Path
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from gf01_r7 import (Session, UsbPort, IsoTP, LinkError, check, LISTEN, NORMAL, LOOPBACK, APP_SIZE)

IMAGE = ROOT / "gf01_r7.application.bin"
CAL_BASE, CAL_SIZE = 0x840000, 0x1cc00


class Log:
    def __init__(self, action):
        self.path = ROOT / f"r7_{action}_{time.strftime('%Y%m%d_%H%M%S')}.json"
        self.items = []

    def __call__(self, step, **kv):
        entry = {"t": round(time.monotonic(), 3), "step": step, **kv}
        self.items.append(entry)
        print(json.dumps(entry, default=str), flush=True)

    def save(self, result):
        self.path.write_text(json.dumps({"result": result, "log": self.items}, indent=1, default=str) + "\n")
        print("Log saved:", self.path)


def open_session(args):
    if args.simulate:
        from fake_r7 import FakeR7, FakeEcu
        cal = Path(args.simulate_cal).read_bytes() if args.simulate_cal else bytes(CAL_SIZE)
        port = FakeR7(IMAGE.read_bytes(), FakeEcu(calibration=cal))
        port.close = lambda: None
    else:
        port = UsbPort()
    s = Session(port.exchange)
    s.identify()
    return port, s


def wait_frame(s, ident, timeout):
    end = time.monotonic() + timeout
    while True:
        frames, _ = s.recv()
        for f in frames:
            if f.identifier == ident and not f.extended:
                return f
        if time.monotonic() > end:
            raise TimeoutError(f"no frame {ident:#x} within {timeout}s")


# --------------------------------------------------------------------------- status / qualify
def cmd_status(s, args, log):
    log("diagnostics", **s.diagnostics())
    log("registers", **{k: (f"{v:02x}" if isinstance(v, int) else v) for k, v in s.registers().items()})
    return "OK"


def cmd_qualify(s, args, log):
    image = IMAGE.read_bytes()
    log("diagnostics_before", **s.diagnostics())
    for i in range(2):
        actual = s.readback()
        check(actual == image, "application readback differs from package image")
        log("readback", n=i + 1, sha256=hashlib.sha256(actual).hexdigest())
    r = s.registers(); log("registers_before", **r)
    check(r["ok"] == 1 and r["CANSTAT"] & 0xe0 == 0x80, "controller not in configuration mode")
    s.open(LOOPBACK, 0x7e0, 0x7ff)
    r = s.registers(); log("loopback_open", CANSTAT=f"{r['CANSTAT']:02x}", RXB0CTRL=f"{r['RXB0CTRL']:02x}")
    check(r["CANSTAT"] & 0xe0 == 0x40, "loopback mode not confirmed by CANSTAT")
    rng = random.Random(7); worst = 0; t0 = time.monotonic()
    try:
        for i in range(args.loopbacks):
            data = bytes(rng.randrange(256) for _ in range(i % 9))
            start = time.monotonic()
            s.send(0x7e0, data)
            f = wait_frame(s, 0x7e0, 0.25)
            check(f.data == data, f"loopback {i}: sent {data.hex()} got {f.data.hex()}")
            worst = max(worst, time.monotonic() - start)
            if (i + 1) % 250 == 0:
                log("loopback_progress", done=i + 1)
    finally:
        s.close()
    rate = args.loopbacks / (time.monotonic() - t0)
    log("loopback_done", frames=args.loopbacks, per_second=round(rate, 1), worst_ms=round(worst * 1000, 2))
    r = s.registers(); log("registers_after", **r)
    check(r["CANSTAT"] & 0xe0 == 0x80, "configuration mode not restored")
    d = s.healthy(); log("diagnostics_after", **d)
    check(d["hw_overflow"] == 0 and d["sw_overflow"] == 0, "overflow during loopback")
    return {"mode": "SIMULATION" if args.simulate else "PHYSICAL_USB", "loopbacks": args.loopbacks,
            "application_sha256": hashlib.sha256(image).hexdigest(), "readbacks": 2}


def cmd_listen(s, args, log):
    s.open(LISTEN, 0, 0)
    count = 0; ids = {}; end = time.monotonic() + args.seconds
    try:
        while time.monotonic() < end:
            frames, st = s.recv()
            for f in frames:
                count += 1; key = f"{'x' if f.extended else ''}{f.identifier:03x}"
                ids[key] = ids.get(key, 0) + 1
    finally:
        s.close()
    log("listen_done", frames=count, ids=dict(sorted(ids.items())))
    s.healthy()
    return {"frames": count, "distinct_ids": len(ids)}


# --------------------------------------------------------------------------- vehicle, read-only
class Ccp:
    """CCP 2.1 on 0x6A0/0x6A1, station 1, byte order as used by the HXC6
    backup that produced the verified original. Read-only commands only."""
    ALLOWED = {0x01, 0x07, 0x17, 0x04, 0x09, 0x0f}

    def __init__(self, s, log):
        self.s, self.log, self.ctr, self.connected = s, log, 0, False

    def ask(self, cmd, params=b"", timeout=0.25):
        check(cmd in self.ALLOWED, f"CCP command {cmd:02x} not allowed")
        self.ctr = (self.ctr + 1) & 255
        p = (bytes([cmd, self.ctr]) + params).ljust(8, b"\0")
        self.s.send(0x6a0, p)
        f = wait_frame(self.s, 0x6a1, timeout)
        r = f.data
        check(len(r) == 8 and r[0] == 0xff and r[2] == self.ctr, f"CCP reply mismatch {r.hex()} for ctr {self.ctr}")
        check(r[1] == 0, f"ECU refused CCP {cmd:02x}: error {r[1]:02x}")
        return r[3:]

    def connect(self):
        self.ask(0x01, b"\x01\x00"); self.connected = True
        xid = self.ask(0x17)
        ident = b""
        for i in range(0, xid[0], 5):
            n = min(5, xid[0] - i); ident += self.ask(0x04, bytes([n]))[:n]
        page = self.ask(0x09)
        self.log("ccp_connected", exchange_id=xid.hex(), slave_id=ident.rstrip(b"\0").decode("ascii", "replace"),
                 active_page=page.hex())
        return ident, page

    def read(self, addr, n):
        check(1 <= n <= 5, "SHORT_UP size")
        return self.ask(0x0f, bytes([n, 0]) + addr.to_bytes(4, "little"))[:n]

    def disconnect(self):
        if self.connected:
            self.connected = False
            self.ask(0x07, b"\x01\x00\x01\x00")


def need_vehicle(args):
    check(args.vehicle or args.simulate,
          "add --vehicle to confirm: stationary car, engine off, ignition ON, battery support connected")


def cmd_identify(s, args, log):
    need_vehicle(args)
    result = {}
    s.open(NORMAL, 0x7e8, 0x7ff)
    try:
        tp = IsoTP(s)
        for pid in (4, 6):
            try:
                r = tp.request(bytes([9, pid]))
                result[f"mode09_{pid:02x}"] = r.hex()
                log("obd_mode09", pid=pid, hex=r.hex(), ascii=r[3:].decode("ascii", "replace"))
            except (LinkError, TimeoutError) as e:
                log("obd_mode09", pid=pid, error=str(e))
    finally:
        s.close()
    s.open(NORMAL, 0x6a1, 0x7ff)
    ccp = Ccp(s, log)
    try:
        ident, page = ccp.connect()
        result["ccp_slave_id"] = ident.rstrip(b"\0").decode("ascii", "replace")
        result["ccp_page"] = page.hex()
        head = b"".join(ccp.read(CAL_BASE + o, 5) for o in range(0, 20, 5))
        result["cal_header"] = head.hex(); log("cal_header", hex=head.hex(), ascii=head.decode("ascii", "replace"))
    finally:
        try:
            ccp.disconnect()
        finally:
            s.close()
    log("diagnostics", **s.healthy())
    return result


def cmd_read_cal(s, args, log):
    need_vehicle(args)
    sys.path.insert(0, str(ROOT))
    from verify_original_backup import verify
    out = Path(args.output); out.mkdir(parents=True, exist_ok=False)
    passes = []
    for n in (1, 2):
        part = out / f"calibration_pass{n}.partial"
        s.open(NORMAL, 0x6a1, 0x7ff)
        ccp = Ccp(s, log); t0 = time.monotonic()
        try:
            ident, page = ccp.connect()
            check(b"KCC0RP1B" in ident and page == bytes.fromhex("0000008401"), "unexpected ECU identity/page")
            with part.open("xb") as f:
                for off in range(0, CAL_SIZE, 5):
                    f.write(ccp.read(CAL_BASE + off, min(5, CAL_SIZE - off)))
                    if off % 10240 == 0:
                        f.flush(); os.fsync(f.fileno())
                        log("read_progress", passno=n, bytes=off, bps=round(off / max(.01, time.monotonic() - t0)))
        finally:
            try:
                ccp.disconnect()
            finally:
                s.close()
        final = part.with_suffix(".bin"); part.rename(final)
        data, meta = verify(final)
        meta["seconds"] = round(time.monotonic() - t0, 1)
        log("pass_verified", passno=n, **meta); passes.append(data)
        s.healthy()
    check(passes[0] == passes[1], "the two passes differ")
    return {"byte_identical": True, "sha256": hashlib.sha256(passes[0]).hexdigest(), "scope": "calibration span 0x840000+0x1CC00"}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["status", "qualify", "listen", "identify", "read-cal"])
    ap.add_argument("--simulate", action="store_true")
    ap.add_argument("--simulate-cal")
    ap.add_argument("--vehicle", action="store_true")
    ap.add_argument("--loopbacks", type=int, default=2000)
    ap.add_argument("--seconds", type=float, default=10)
    ap.add_argument("--output", default=str(ROOT / f"cal_backup_{time.strftime('%Y%m%d_%H%M%S')}"))
    args = ap.parse_args()
    log = Log(args.command.replace("-", "_"))
    port = None; result = None
    try:
        port, s = open_session(args)
        log("identity", firmware="GF01 R7")
        result = {"status": cmd_status, "qualify": cmd_qualify, "listen": cmd_listen,
                  "identify": cmd_identify, "read-cal": cmd_read_cal}[args.command](s, args, log)
        log("PASS", result=result)
        return 0
    except BaseException as e:
        log("FAIL", error=f"{type(e).__name__}: {e}", trace=traceback.format_exc(limit=4))
        result = {"error": str(e)}
        return 1
    finally:
        if port:
            port.close()
        log.save(result)


if __name__ == "__main__":
    sys.exit(main())

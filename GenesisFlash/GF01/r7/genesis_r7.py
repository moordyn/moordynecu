"""GenesisFlash R7 laptop tool. One entry point, read-only toward the ECU.

  py genesis_r7.py status                 adapter identity, health, registers
  py genesis_r7.py qualify                internal loopback qualification (bus-safe)
  py genesis_r7.py listen --seconds 10    passive listen-only capture (bus-safe)
  py genesis_r7.py identify --vehicle     OBD mode 09 + CCP identity (transmits requests)
  py genesis_r7.py read-cal --vehicle     two-pass CCP calibration backup + CVN check
  py genesis_r7.py kwp-probe --vehicle    read-only KWP2000 identification/permission probe
  py genesis_r7.py read-tail --vehicle    read 0x85CC00-0x85FFFF (rest of cal sector) twice
  py genesis_r7.py flash-session-test --vehicle --i-have-battery-support   session+unlock, no erase
  py genesis_r7.py flash-write --vehicle --i-have-battery-support --cal C --confirm-sha SHA

--simulate runs any command against fake_r7 (offline, not hardware evidence).
Only flash-write can change ECU flash; it needs the exact region SHA-256. Every run saves a JSON log next to this file.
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
        cal = bytearray(cal + bytes(range(256)) * ((0x20000 - len(cal)) // 256 + 1))[:0x20000]   # simulated sector tail
        port = FakeR7(IMAGE.read_bytes(), FakeEcu(calibration=cal, rom=Path(args.simulate_rom).read_bytes() if getattr(args, "simulate_rom", None) else None))
        port.close = lambda: None
    else:
        port = UsbPort()
    s = Session(port.exchange)
    s.identify()
    return port, s


def wait_frame(s, ident, timeout):
    end = time.monotonic() + timeout
    pend = s.__dict__.setdefault("pending_frames", [])
    while True:
        if not pend:
            pend.extend(s.recv()[0])
        while pend:
            f = pend.pop(0)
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
    # CONNECT, DISCONNECT, EXCHANGE_ID, UPLOAD, GET_ACTIVE_CAL_PAGE, SHORT_UP, SET_MTA,
    # GET_SEED (information only). Never CLEAR_MEMORY 0x10, PROGRAM 0x18/0x22, UNLOCK 0x13,
    # DNLOAD 0x03, MOVE 0x19 or SELECT_CAL_PAGE 0x11.
    ALLOWED = {0x01, 0x07, 0x17, 0x04, 0x09, 0x0f, 0x02, 0x12, 0x0e, 0x1b}   # + BUILD_CHKSUM, GET_CCP_VERSION (read-only)

    def __init__(self, s, log):
        self.s, self.log, self.ctr, self.connected = s, log, 0, False

    def ask(self, cmd, params=b"", timeout=0.25):
        check(cmd in self.ALLOWED, f"CCP command {cmd:02x} not allowed")
        self.ctr = (self.ctr + 1) & 255
        p = (bytes([cmd, self.ctr]) + params).ljust(8, b"\0")
        self.s.send(0x6a0, p)
        end = time.monotonic() + timeout
        while True:
            r = wait_frame(self.s, 0x6a1, max(0.01, end - time.monotonic())).data
            check(len(r) == 8 and r[0] == 0xff, f"CCP reply is not a CRM: {r.hex()}")
            if r[2] == self.ctr:
                break
            # Reply to an earlier request (e.g. one whose send reported an error). Never
            # accepted as this request's answer; logged and skipped.
            self.stale = getattr(self, "stale", 0) + 1
            self.log("ccp_stale_reply", data=r.hex(), expected_ctr=self.ctr)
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


def cmd_ccp_probe(s, args, log):
    """Read-only CCP probe: can program/boot areas be read (full-ROM backup)?
    SHORT_UP and SET_MTA+UPLOAD of 5 bytes at known ID strings, plus GET_SEED
    (reports protection, changes nothing). No unlock, erase or program."""
    need_vehicle(args)
    targets = {"boot_id_0x210C": 0x80210c, "loader_id_0x20300": 0x820300, "app_id_0x80310": 0x880310,
               "cal_header_0x40000": 0x840000, "cal_last_ok_0x5CBFB": 0x85cbfb, "tail_0x5CC00": 0x85cc00,
               "flat_loader_0x20300": 0x020300}
    out = {}
    s.open(NORMAL, 0x6a1, 0x7ff); ccp = Ccp(s, log)
    try:
        ccp.connect()
        def attempt(name, fn):
            try:
                v = fn(); out[name] = v.hex()
                log("ccp_probe", item=name, ok=True, hex=v.hex(), ascii=bytes(v).decode("ascii", "replace"))
            except (LinkError, TimeoutError) as e:
                out[name] = f"ERR {e}"; log("ccp_probe", item=name, ok=False, error=str(e))
        for name, a in targets.items():
            attempt("short_up_" + name, lambda a=a: ccp.read(a, 5))
        def mta_upload(a):
            ccp.ask(0x02, bytes([0, 0]) + a.to_bytes(4, "little"))
            return ccp.ask(0x04, bytes([5]))[:5]
        attempt("short_up_loader_id_big_endian_addr",
                lambda: ccp.ask(0x0f, bytes([5, 0]) + (0x820300).to_bytes(4, "big"))[:5])
        attempt("mta_upload_loader_id", lambda: mta_upload(0x820300))
        attempt("mta_upload_boot_id", lambda: mta_upload(0x80210c))
        for res, name in ((0x40, "PGM"), (0x01, "CAL"), (0x02, "DAQ")):
            attempt(f"get_seed_{name}", lambda res=res: ccp.ask(0x12, bytes([res]))[:5])
    finally:
        try: ccp.disconnect()
        finally: s.close()
    log("diagnostics", **s.healthy())
    return out


def cmd_read_rom(s, args, log):
    """Read flash with CCP SHORT_UP using flat addresses (0x000000-based), which the
    live probe showed reaches the loader area (0x20300 -> 'KR772'). Read-only.
    Resumable: rerun with the same --output to continue a .partial file."""
    need_vehicle(args)
    start, end = args.start, args.end
    check(0 <= start < end <= 0x200000, "range must be within 0x000000-0x200000")
    out = Path(args.output if args.output.endswith(".bin") else
               str(ROOT / f"rom_{start:06X}_{end:06X}_{time.strftime('%Y%m%d_%H%M%S')}.bin"))
    part = out.with_suffix(".partial")
    have = part.read_bytes() if part.exists() else b""
    log("rom_read_start", file=str(part), start=f"{start:06X}", end=f"{end:06X}", resume_bytes=len(have))
    s.open(NORMAL, 0x6a1, 0x7ff); ccp = Ccp(s, log); t0 = time.monotonic(); done0 = len(have)
    try:
        ccp.connect()
        with part.open("ab") as f:
            a = start + len(have)
            while a < end:
                n = min(5, end - a)
                f.write(ccp.read(a, n)); a += n
                if (a - start) % 16380 < 5 or a == end:
                    f.flush(); os.fsync(f.fileno())
                    rate = (a - start - done0) / max(.01, time.monotonic() - t0)
                    log("rom_progress", address=f"{a:06X}", bytes_per_s=round(rate),
                        eta_min=round((end - a) / max(rate, 1) / 60, 1))
    finally:
        try: ccp.disconnect()
        finally: s.close()
    part.rename(out)
    data = out.read_bytes()
    return {"file": str(out), "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def cmd_flash_prep_probe(s, args, log):
    """Read-only facts useful for flashing:
    CCP: version; BUILD_CHKSUM over the known calibration (learn the ECU's own
    checksum so a flash can be verified in seconds, and the boot area can be
    hashed without a 12-minute read).
    KWP (programming session, unlocked): timing limits (83 00), reprogramming
    status routine (31 03), then ECU reset. No erase, no download, no data."""
    need_vehicle(args)
    import cal_tool
    out = {}
    def attempt(name, fn):
        try:
            v = fn(); out[name] = v.hex() if isinstance(v, (bytes, bytearray)) else v
            log("prep_probe", item=name, ok=True, value=out[name])
        except (LinkError, TimeoutError) as e:
            out[name] = f"ERR {e}"; log("prep_probe", item=name, ok=False, error=str(e))
    s.open(NORMAL, 0x6a1, 0x7ff); ccp = Ccp(s, log)
    try:
        ccp.connect()
        attempt("ccp_version", lambda: ccp.ask(0x1b, b"\x02\x01")[:2])
        def chk(addr, size):
            ccp.ask(0x02, bytes([0, 0]) + addr.to_bytes(4, "little"))
            return ccp.ask(0x0e, size.to_bytes(4, "little"), timeout=3.0)[:5]
        attempt("chksum_cal_flat_040000", lambda: chk(0x040000, CAL_SIZE))
        attempt("chksum_cal_mapped_840000", lambda: chk(0x840000, CAL_SIZE))
        attempt("chksum_boot_000000_2000", lambda: chk(0x000000, 0x2000))
        attempt("chksum_boot_004000_1c000", lambda: chk(0x004000, 0x1c000))
        attempt("chksum_loader_020000_20000", lambda: chk(0x020000, 0x20000))
    finally:
        try: ccp.disconnect()
        finally: s.close()
    if args.cal:
        import binascii
        cal = bytes(cal_tool.load(args.cal))
        out["host_sum8"] = f"{sum(cal) & 0xff:02x}"; out["host_sum16"] = f"{sum(cal) & 0xffff:04x}"
        out["host_sum32"] = f"{sum(cal) & 0xffffffff:08x}"
        out["host_sum16_words_be"] = f"{sum(int.from_bytes(cal[i:i+2], 'big') for i in range(0, len(cal), 2)) & 0xffff:04x}"
        out["host_crc16_ccitt_ffff"] = f"{binascii.crc_hqx(cal, 0xffff):04x}"
        out["host_crc32_ieee"] = f"{binascii.crc32(cal):08x}"
        log("host_candidates", **{k: v for k, v in out.items() if k.startswith("host_")})
    from kwp_r7 import Kwp, Programmer
    s.open(NORMAL, 0x7e8, 0x7ff); k = Kwp(s, log); p = Programmer(k, armed=True)
    try:
        attempt("kwp_unlock_seed", lambda: p.enter())
        attempt("kwp_timing_limits_83_00", lambda: k.req([0x83, 0x00]))
        attempt("kwp_reprogramming_status_31_03", lambda: k.req([0x31, 0x03]))
    finally:
        attempt("kwp_reset", lambda: k.req([0x11, 0x01]))
        s.close()
    time.sleep(3)
    s.open(NORMAL, 0x7e8, 0x7ff)
    try:
        from gf01_r7 import IsoTP
        attempt("ecu_running_after", lambda: IsoTP(s).request(bytes([9, 4])))
    finally:
        s.close()
    return out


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


def cmd_kwp_probe(s, args, log):
    """Read-only KWP2000 probe in the ECU's default session: identification,
    memory-read permission and whether a seed is offered. Never requests the
    programming session, never sends a key, never erases or writes."""
    need_vehicle(args)
    from kwp_r7 import Kwp
    s.open(NORMAL, 0x7e8, 0x7ff)
    out = {}
    try:
        k = Kwp(s, log)
        def attempt(name, fn):
            try:
                v = fn(); out[name] = v.hex() if isinstance(v, (bytes, bytearray)) else v
                log("kwp", item=name, ok=True, hex=out[name],
                    ascii=bytes(v).decode("ascii", "replace") if isinstance(v, (bytes, bytearray)) else None)
            except (LinkError, TimeoutError) as e:
                out[name] = f"ERR {e}"; log("kwp", item=name, ok=False, error=str(e))
        attempt("tester_present", k.tester_present)
        for ident in (0x86, 0x87, 0x8a, 0x8c, 0x8d, 0x8e, 0x90, 0x92, 0x93, 0x94, 0x95, 0x96, 0x97, 0x9a, 0x9b, 0x9c, 0x9e):
            attempt(f"id_{ident:02x}", lambda i=ident: k.read_id(i))
        attempt("read_840000", lambda: k.read_memory(0x840000, 16))
        attempt("read_800000", lambda: k.read_memory(0x800000, 16))
        attempt("read_85cc00", lambda: k.read_memory(0x85cc00, 16))
        attempt("seed_default_session", lambda: k.request_seed(1))
    finally:
        s.close()
    log("diagnostics", **s.healthy())
    return out


def cmd_read_tail(s, args, log):
    """Read the rest of the second calibration sector (0x85CC00-0x85FFFF) twice
    over CCP. Needed before any sector-erase plan: those bytes must be known."""
    need_vehicle(args)
    passes = []
    for n in (1, 2):
        s.open(NORMAL, 0x6a1, 0x7ff); ccp = Ccp(s, log)
        try:
            ccp.connect(); data = bytearray()
            for a in range(0x85cc00, 0x860000, 5):
                data += ccp.read(a, min(5, 0x860000 - a))
        finally:
            try: ccp.disconnect()
            finally: s.close()
        passes.append(bytes(data)); log("tail_pass", passno=n, sha256=hashlib.sha256(data).hexdigest())
    check(passes[0] == passes[1], "tail passes differ")
    out = ROOT / f"cal_tail_85CC00_{time.strftime('%Y%m%d_%H%M%S')}.bin"; out.write_bytes(passes[0])
    return {"file": str(out), "bytes": len(passes[0]), "all_ff": set(passes[0]) == {0xff}}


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
        meta["seconds"] = round(time.monotonic() - t0, 1); meta["lost_arbitration_retried_by_controller"] = getattr(s, "lost_arbitration", 0); meta["stale_replies_skipped"] = getattr(ccp, "stale", 0)
        log("pass_verified", passno=n, **meta); passes.append(data)
        s.healthy()
    check(passes[0] == passes[1], "the two passes differ")
    return {"byte_identical": True, "sha256": hashlib.sha256(passes[0]).hexdigest(), "scope": "calibration span 0x840000+0x1CC00"}


REGION_START, REGION_SIZE = 0x840000, 0x20000      # two 64 KiB sectors (reference-ROM geometry)


def build_region(cal_path, tail_path):
    import cal_tool
    cal = cal_tool.load(cal_path)
    stored, actual, _ = cal_tool.compute(cal)
    check(stored == actual and bytes(cal[:16]) == cal_tool.HEADER, "calibration file fails header/CRC check")
    tail = Path(tail_path).read_bytes()
    check(len(tail) == REGION_SIZE - CAL_SIZE, f"tail must be {REGION_SIZE - CAL_SIZE} bytes from read-tail")
    return bytes(cal) + tail


def cmd_flash_session_test(s, args, log):
    """Programming session + unlock + RequestDownload acceptance, then exit and
    reset. No erase routine and no TransferData: flash content cannot change."""
    need_vehicle(args)
    check(args.i_have_battery_support, "add --i-have-battery-support (charger connected, engine off)")
    from kwp_r7 import Kwp, Programmer
    s.open(NORMAL, 0x7e8, 0x7ff); k = Kwp(s, log); p = Programmer(k, armed=True); res = {}
    try:
        seed = p.enter(); res["seed"] = seed.hex(); log("unlocked", seed=seed.hex())
        # Read-only: is 0x23 allowed once unlocked? Decides whether a full-ROM backup is possible.
        for a in (0x840000, 0x85cc00, 0x85fff0, 0x800000, 0x820000, 0x880000, 0x9f0000):
            try:
                d = k.read_memory(a, 16); res[f"read_{a:06x}"] = d.hex(); log("unlocked_read", address=f"{a:06x}", hex=d.hex())
            except (LinkError, TimeoutError) as e:
                res[f"read_{a:06x}"] = f"ERR {e}"; log("unlocked_read", address=f"{a:06x}", error=str(e))
        try:
            r = k.req([0x34, 0x84, 0x00, 0x00, 0x00, 0x02, 0x00, 0x00]); res["request_download"] = r.hex()
            log("request_download_accepted", response=r.hex())
            try:
                res["transfer_exit"] = k.req([0x37]).hex()
            except LinkError as e:
                res["transfer_exit"] = f"ERR {e}"
        except LinkError as e:
            res["request_download"] = f"ERR {e}"; log("request_download_refused", error=str(e))
    finally:
        try:
            res["reset"] = k.req([0x11, 0x01]).hex(); log("ecu_reset", response=res["reset"])
        except (LinkError, TimeoutError) as e:
            res["reset"] = f"ERR {e}"; log("ecu_reset_failed", error=str(e))
        s.close()
    time.sleep(3)
    s.open(NORMAL, 0x7e8, 0x7ff)
    try:
        from gf01_r7 import IsoTP
        res["after_mode09"] = IsoTP(s).request(bytes([9, 4])).hex(); log("ecu_running_after_test", mode09=res["after_mode09"])
    finally:
        s.close()
    return res


def cmd_flash_write(s, args, log):
    need_vehicle(args)
    check(args.i_have_battery_support, "add --i-have-battery-support (charger connected, engine off)")
    check(args.cal and args.base_region, "--cal <calibration.bin> and --base-region <rom_cal_040000_060000.bin> required")
    # Loader block table (live boot read, 0x11230 / loader 0x2BE1C): calibration DATA block
    # = 0x840000, length 0x1FFC0; a separate 64-byte loader-owned trailer at 0x85FFC0 holds the
    # validity marker 42 24 48 90 (loader table 0x29548). The erase unit is the two 64 KiB
    # sectors 0x40000-0x5FFFF, so the whole data block is rewritten: our calibration span
    # (0x1CC00) + the live bytes 0x5CC00-0x5FFBF read by plain address. Trailer not downloaded.
    import cal_tool
    cal = cal_tool.load(args.cal)
    stored, actual, _ = cal_tool.compute(cal)
    check(stored == actual and bytes(cal[:16]) == cal_tool.HEADER, "calibration file fails header/CRC check")
    base = Path(args.base_region).read_bytes()
    check(len(base) == 0x20000, "base region must be the 0x40000-0x5FFFF plain-address read (131072 bytes)")
    check(base[0x1ffc0:0x1ffc4] == bytes.fromhex("42244890"), "base region trailer marker missing; re-read")
    check(cal_tool.compute(bytearray(base[:CAL_SIZE]))[0] == cal_tool.compute(bytearray(base[:CAL_SIZE]))[1],
          "base region calibration CRC invalid; re-read")
    region = bytes(cal) + base[CAL_SIZE:0x1ffc0]
    check(len(region) == 0x1ffc0, "data block length")
    digest = hashlib.sha256(region).hexdigest()
    log("region_ready", sha256=digest, bytes=len(region), cal_crc=f"{int.from_bytes(region[0x1c4:0x1c8], 'big'):08X}")
    check(args.confirm_sha == digest, f"pass --confirm-sha {digest} to approve writing exactly this region")
    from kwp_r7 import Kwp, Programmer
    s.open(NORMAL, 0x7e8, 0x7ff); k = Kwp(s, log); p = Programmer(k, armed=True)
    t0 = time.monotonic(); last = [0]
    def progress(n):
        if n - last[0] >= 8192 or n == len(region):
            last[0] = n; log("write_progress", bytes=n, seconds=round(time.monotonic() - t0, 1))
    try:
        p.enter(); log("unlocked")
        p.write_region(args.download_address, region, progress); log("written")
        p.verify_and_reset(); log("verified_and_reset")
    except BaseException as e:
        log("FLASH_INTERRUPTED", stage=p.stage, error=str(e),
            advice=("Nothing was erased; the ECU still has its old calibration." if p.stage in ("idle", "session", "unlocked")
                    else "Keep ignition ON and the charger connected. Rerun this exact flash-write command."))
        raise
    finally:
        s.close()
    time.sleep(3)
    s.open(NORMAL, 0x7e8, 0x7ff)
    try:
        from gf01_r7 import IsoTP
        m9 = IsoTP(s).request(bytes([9, 4])).hex(); log("ecu_running_after_flash", mode09=m9)
    finally:
        s.close()
    return {"written_sha256": digest, "seconds": round(time.monotonic() - t0, 1), "next": "run read-cal to read back and compare"}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["status", "qualify", "listen", "identify", "read-cal", "kwp-probe", "read-tail",
                                        "flash-session-test", "flash-write", "ccp-probe", "read-rom", "flash-prep-probe"])
    ap.add_argument("--cal"); ap.add_argument("--tail"); ap.add_argument("--base-region"); ap.add_argument("--confirm-sha")
    ap.add_argument("--i-have-battery-support", action="store_true")
    ap.add_argument("--start", type=lambda v: int(v, 0), default=0)
    ap.add_argument("--end", type=lambda v: int(v, 0), default=0x40000)
    ap.add_argument("--download-address", type=lambda v: int(v, 0), default=0x840000)
    ap.add_argument("--simulate", action="store_true")
    ap.add_argument("--simulate-cal")
    ap.add_argument("--simulate-rom")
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
                  "identify": cmd_identify, "read-cal": cmd_read_cal, "kwp-probe": cmd_kwp_probe, "read-tail": cmd_read_tail,
                  "flash-session-test": cmd_flash_session_test, "flash-write": cmd_flash_write, "ccp-probe": cmd_ccp_probe, "read-rom": cmd_read_rom, "flash-prep-probe": cmd_flash_prep_probe}[args.command](s, args, log)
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

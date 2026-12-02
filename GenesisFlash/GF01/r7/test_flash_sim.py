"""Offline flash-path tests: calibration prep, KWP programming sequence and
recovery after an interrupted write, against fake_r7 (simulation only).
Usage: py -I test_flash_sim.py <verified original calibration .bin>"""
import sys, struct
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from fake_r7 import FakeR7, FakeEcu
from gf01_r7 import Session, NORMAL, LinkError
from kwp_r7 import Kwp, Programmer
import cal_tool

orig = Path(sys.argv[1]).read_bytes()
image = (Path(__file__).resolve().parent / "gf01_r7.application.bin").read_bytes()


def rig(cal):
    ecu = FakeEcu(calibration=bytearray(cal))
    s = Session(FakeR7(image, ecu).exchange); s.identify(); s.open(NORMAL, 0x7e8, 0x7ff)
    return ecu, s


def flash(s, payload):
    p = Programmer(Kwp(s), armed=True)
    p.enter(); p.write_region(0x840000, payload); p.verify_and_reset()
    return p


# 1. Programming is refused unless armed.
ecu, s = rig(orig)
try:
    Programmer(Kwp(s)).enter(); raise SystemExit("FAIL: unarmed programmer ran")
except LinkError:
    pass
assert ecu.session == 0x81
print("PASS: programmer refuses to run unless armed; ECU untouched")

# 2. Read-only KWP services.
k = Kwp(s)
assert k.read_id(0x96) == b"KCC0RP1B691P100"
assert k.read_memory(0x840000, 254) == orig[:254]
print("PASS: read-only 0x1A / 0x23 (254-byte multi-frame) over ISO-TP")

# 3. Tuned file -> checksum corrected -> flashed -> ECU verifies and runs.
tuned = bytearray(orig); tuned[0x8000] ^= 0x10; tuned[0x12345] ^= 1
tmp = Path(sys.argv[0]).resolve().parent / "_sim_tuned.bin"; tmp.write_bytes(tuned)
ready, report = cal_tool.prepare(sys.argv[1], tmp); tmp.unlink()
ecu, s = rig(orig)
flash(s, bytes(ready))
assert bytes(ecu.cal) == bytes(ready) and not ecu.boot_mode and ecu.session == 0x81
print(f"PASS: tuned calibration flashed and verified by ECU model (new CRC {report['new_crc']}, {report['changed_bytes']} bytes changed)")

# 4. Wrong checksum: ECU refuses verify, stays in boot mode; a valid image recovers it.
bad = bytearray(tuned)
ecu, s = rig(orig)
try:
    flash(s, bytes(bad)); raise SystemExit("FAIL: bad checksum accepted")
except LinkError as e:
    assert ecu.boot_mode and "verify" in str(e)
s.close(); s.open(NORMAL, 0x7e8, 0x7ff)
flash(s, bytes(ready))
assert not ecu.boot_mode and bytes(ecu.cal) == bytes(ready)
print("PASS: uncorrected checksum rejected by verify; recovery by re-flashing a valid image")

# 5. Power/communication lost mid-transfer: ECU silent, then back in boot mode; recover.
ecu, s = rig(orig); ecu.cut_after_blocks = 200
try:
    flash(s, bytes(ready)); raise SystemExit("FAIL: interrupted write reported success")
except (LinkError, TimeoutError):
    pass
ecu.power_cut = False; ecu.session = 0x81; ecu.unlocked = False; ecu.cut_after_blocks = None; ecu.blocks = 0
assert ecu.boot_mode
s2 = Session(FakeR7(image, ecu).exchange); s2.identify(); s2.open(NORMAL, 0x7e8, 0x7ff)
try:
    Kwp(s2).req([0x09, 0x04]); raise SystemExit("FAIL: application answered while in boot mode")
except LinkError:
    pass
flash(s2, bytes(orig))
assert not ecu.boot_mode and bytes(ecu.cal) == orig
print("PASS: write interrupted at block 200 -> boot mode -> original restored by re-flash")
print("ALL FLASH SIMULATION TESTS PASSED (model of GKFlasher's SIM2K sequence; not ECU evidence)")

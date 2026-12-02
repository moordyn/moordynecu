"""KWP2000 over ISO-TP (0x7E0/0x7E8) on the GF01 R7 link, plus the calibration
programming sequence GKFlasher uses on SIM2K ECUs.

Read-only services are always available. Anything that can change ECU flash
(session 0x85, erase routine, RequestDownload/TransferData) lives in
`Programmer`, which refuses to run unless explicitly armed by the caller.
SIM2K-141 programming over CAN has NOT been demonstrated on this vehicle.
"""
import time
from gf01_r7 import IsoTP, LinkError, check

SESSION_DEFAULT, SESSION_FLASH = 0x81, 0x85
ROUTINE_ERASE_CAL, ROUTINE_VERIFY, ROUTINE_STATUS = 0x01, 0x02, 0x03


def hyundai_key(seed: int) -> int:
    """SIMK/SIM2K level-1 key (GKFlasher calculate_key)."""
    key = 0x9360
    for _ in range(0x24):
        key = key * 2 ^ seed
    return key & 0xffff


class Kwp:
    def __init__(self, s, log=lambda *a, **k: None, stmin_ms=3):
        self.tp = IsoTP(s, 0x7e0, 0x7e8, timeout=2.0, stmin_ms=stmin_ms)
        self.log = log

    def req(self, payload, timeout=None):
        return self.tp.request(bytes(payload), timeout)

    # ---- read-only ---------------------------------------------------------
    def tester_present(self):
        return self.req([0x3e, 0x01])

    def read_id(self, ident):
        return self.req([0x1a, ident])[2:]

    def read_memory(self, addr, n):
        check(0 <= addr <= 0xffffff and 1 <= n <= 254, "0x23 bounds")
        r = self.req([0x23, addr >> 16 & 255, addr >> 8 & 255, addr & 255, n])
        check(len(r) == n + 1, f"0x23 returned {len(r) - 1} bytes, wanted {n}")
        return r[1:]

    def request_seed(self, level=1):
        return self.req([0x27, level])[2:]


class Programmer:
    """Calibration-only programming, mirrors GKFlasher cli_flash_eeprom for SIM2K:
    session 0x85 -> seed/key -> erase routine 0x01 -> 0x34 -> 0x36 x N -> 0x37
    -> verify routine 0x02 -> ECU reset. No retries of TransferData: a lost ACK
    may still have programmed data."""
    def __init__(self, kwp, armed=False):
        self.k, self.armed = kwp, armed
        self.stage = "idle"

    def _need_armed(self):
        check(self.armed is True, "programming is not armed (requires explicit owner approval)")

    def enter(self):
        self._need_armed()
        self.stage = "session"
        self.k.req([0x10, SESSION_FLASH])
        seed = self.k.request_seed(1)
        if any(seed):
            key = hyundai_key(int.from_bytes(seed, "big"))
            self.k.req([0x27, 0x02, key >> 8, key & 255])
        self.stage = "unlocked"
        return seed

    def write_region(self, address, payload, progress=lambda n: None, block=254):
        self._need_armed()
        check(self.stage == "unlocked", "enter() first")
        self.stage = "erasing"
        self.k.req([0x31, ROUTINE_ERASE_CAL], timeout=30)
        self.stage = "erased"          # from here the ECU cannot run until a valid write completes
        n = len(payload)
        self.k.req([0x34, address >> 16 & 255, address >> 8 & 255, address & 255, 0x00,
                    n >> 16 & 255, n >> 8 & 255, n & 255])
        self.stage = "transfer"
        for off in range(0, n, block):
            self.k.req(bytes([0x36]) + payload[off:off + block], timeout=10)
            progress(off + min(block, n - off))
        self.k.req([0x37])
        self.stage = "written"

    def verify_and_reset(self):
        self._need_armed()
        try:
            self.k.req([0x31, ROUTINE_VERIFY], timeout=300)
        except LinkError:
            status = self.k.req([0x31, ROUTINE_STATUS])
            self.stage = "verify_failed"
            raise LinkError(f"ECU verify routine failed; reprogramming status {status.hex()}. "
                            "ECU stays in boot mode; flash a valid image again (do not cycle ignition first).")
        self.stage = "verified"
        self.k.req([0x11, 0x01])
        self.stage = "reset"

# SIM2K-141 calibration read and flash over OBD with GF01 R7

Status 2026-12-02: **one physical write proven.** The unmodified original calibration was erased,
rewritten and accepted by the ECU's own verify routine over OBD CAN, and the ECU restarted normally.
Tuned-file flashing uses the same procedure but has not been performed yet.

Target: Genesis Coupe BK1 2.0T, SIM2K-141 (MPC561), boot `KR772852_S01`, loader `KR772852_C02`,
program `KR77285123--`, calibration `KCC0RP1B691P100`, CVN `1871C149`.

## Transport findings
* R7 carries all traffic: KWP2000 over ISO-TP on 0x7E0/0x7E8 and CCP 2.1 on 0x6A0/0x6A1 (station 1).
* The bus is busy. About 30 % of requests lose arbitration on the first attempt. The MCP2515 retries
  automatically, but MLOA stays latched in TXB0CTRL, so the host treats `TXB0CTRL & 0x78 == 0x20` with
  TX0IF set as delivered. CCP replies are matched by counter, and stale replies are skipped.
* Two-pass CCP calibration read: byte-identical, original SHA-256, about 5.5 min per pass.

## What the ECU allows (live probes)
| Request | Default session | After `10 85` + Hyundai key |
|---|---|---|
| `1A xx` identification | 86, 8A, 8C, 8D, 8E, 90, 92 answer; others NRC 12 | n/a |
| `23` ReadMemoryByAddress | NRC 52 | NRC 52 |
| `27 01` seed | NRC 80 | accepted, key accepted |
| `34` before erase | n/a | NRC 40 |
| `83 00` timing | n/a | NRC 11 |
| `31 03` status | n/a | `00 00 00 00` (healthy baseline) |

CCP: EXCHANGE_ID `24 D7 42 00`. The available resources are DAQ and PGM, and none is protected.
CAL is **not** available (GET_SEED CAL gives error 36), so there is no RAM working page for live tuning.
SHORT_UP with **0x84xxxx** addresses works only inside the 0x1CC00-byte calibration span. SHORT_UP
with **plain flash addresses** (0x000000 based) reads the boot, loader and calibration sectors.

## Loader data tables (live boot read, identical to the factory references)
* The live boot code (0x00000–0x01FFF and 0x04000–0x1FFFF) is byte-identical to three factory ROMs.
  The loader (0x20000–0x3FFFF) is identical to the reflashed MT reference. 0x2000–0x3FFF is a
  programming log, which shows a previous OBD reflash from `KCC0RP1A` to `KCC0RP1B`.
* The flash sector table at 0x10E60 puts the calibration in two 64 KiB sectors, 0x40000–0x5FFFF.
* Block descriptors at boot 0x11230 / loader 0x2BE1C define the calibration **data block** at
  **0x840000, length 0x1FFC0**, and a separate 64-byte loader-owned **trailer at 0x85FFC0**.
  The program block is mapped at 0x280000 (length 0x14FFC0, trailer 0x3CFFC0).
* The marker table at loader 0x29540 pairs 0x85FFC0 with `42 24 48 90`, the calibration-valid flag.
  The ECU writes it itself after a successful verify. The host never downloads the trailer.

## Flash sequence (proven on the original calibration)
`10 85` → `27 01` / `27 02 key` (key = 0x9360, then 0x24 rounds of `key = key*2 ^ seed`, 16-bit) →
`31 01` erase calibration → `34 84 00 00 00 01 FF C0` → `36` × 516 blocks of 254 bytes (no replay) →
`37` → `31 02` verify and mark valid → `11 01` reset. 131,008 bytes in 134 s.

Payload = 117,760-byte calibration (CRC-32 poly 0x04C11DB7, init 0, stored big-endian at +0x1C4)
followed by the live bytes 0x5CC00–0x5FFBF (blank on this ECU), read beforehand by plain address.

## Commands (laptop, `GF01_R7_Bench`)
```
py genesis_r7.py read-cal --vehicle                       # two-pass calibration backup
py genesis_r7.py read-rom --vehicle --start 0x40000 --end 0x60000 --output rom_cal_040000_060000.bin
py cal_tool.py prepare --original <backup> --edited <tuned> --out <ready.bin>
py genesis_r7.py flash-write --vehicle --i-have-battery-support --cal <ready.bin> \
    --base-region rom_cal_040000_060000.bin --confirm-sha <sha printed by the tool>
py genesis_r7.py read-cal --vehicle                       # read back and compare
```
Conditions: battery charger connected, ignition on, engine off, accessories off, no key cycling.
If a write fails after the erase, keep the ignition on and rerun the same command. The bootloader stays
in programming mode while powered.

## Open items
* A full 2 MiB backup, to have a BDM recovery image (plain-address read, about 75 min).
* Tuning definitions: the existing XDFs and GenesisTune target `K0C0RH2D691H200`, which differs from
  `KCC0RP1B` in about 99,500 calibration bytes. Map addresses must be located for this calibration first.
* Firmware throughput: a combined send-and-wait command would roughly halve CCP read time.

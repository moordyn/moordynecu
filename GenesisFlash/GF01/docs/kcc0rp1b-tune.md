# KCC0RP1B tune: 1:1 throttle, Stage 2 transplant and pops (Dec 2026)

Offline calibration work on a 2010-12 Genesis Coupe 2.0T (BK1, automatic), Siemens/Continental
SIM2K-141, calibration **KCC0RP1B691P100**. Everything here was done on files only. No ECU binaries
are stored in this repository: the files listed below live in the local lab folder
`genesis_ecu_lab/tunes/` and are rebuilt by the scripts named next to them.

Confidence labels used throughout:

- **Verified**: checked byte-for-byte or by checksum.
- **Strong**: located by exact content match plus matching axes.
- **Guess**: inferred from a different software revision's definition, from a value pattern, or
  from general tuning knowledge. Treat as unproven until a log confirms it.

## 1. Inputs

| Item | Details | Confidence |
|---|---|---|
| Original calibration backup | `backups/KCC0RP1B_20261202_000416.bin`, 117,760 bytes (cal span 0x840000–0x85CBFF), SHA-256 `37cad2b7…e6f0`, CVN/CRC **1871C149**. Two CCP reads were byte-identical. | Verified |
| Base region for flashing | `rom_cal_040000_060000.bin`, 131,072 bytes (plain-address read 0x40000–0x5FFFF), SHA-256 `9cdc2732…6e6b`. Its first 117,760 bytes equal the backup, and its trailer marker 42 24 48 90 is present. | Verified |
| GenesisTune reference ROM | `2012auto20.bin`, calibration K0C0RH2D691H200, with XDF `2012bk1auto20.xdf`. About 99.5k of the 117.7k cal bytes differ from KCC0RP1B, so addresses don't carry over. | Verified |
| Factory definition (other revision) | `691F203C.a2l` and `691F20RC.s19`. Used to name parameters and to locate them by surrounding-byte context. | Guess-level for any location found this way |
| Stage 2 donor | Third-party "Stage 2 + Pops & Bangs" file for 691F0H2000000, calibration **K0H0RH2C691H200**, SHA-256 `9d4fadd2…7646`. Same layout as the reference ROM; 3,298 cal bytes differ from it. No stock K0H0RH2C file exists, so every Stage 2 change was measured against the reference ROM. | Strong layout, Guess for the deltas |

Checksum: CRC-32 (poly 0x04C11DB7, init 0, no reflection) over the ranges in the descriptor at
cal +0x1C4, stored big-endian at +0x1C4. `GF01_R7_Bench/cal_tool.py prepare` writes it and refuses
edits outside the CRC-covered ranges or in the identity/descriptor area. Every PREPARED file below
was also re-checked with the independent CRC routine in `genesis_ecu_lab/tune_core.py`.

## 2. Files built (in order)

All files start from the original backup. None overwrite it (`open('xb')` and `cal_tool` both
refuse to overwrite).

| # | File (`tunes/…_PREPARED.bin`) | Built by | CRC | SHA-256 (file) | Status |
|---|---|---|---|---|---|
| 1 | `KCC0RP1B_linear_pedal` | `build_linear_kcc.py` | 61D1AAE2 | `0d666bc4…3d48` | Superseded |
| 2 | `KCC0RP1B_manual_throttle_EXPERIMENTAL` (Stage 2 manual table) | `build_manual_throttle_kcc.py` | 74A2EE24 | `2e8ccca7…43a3` | Superseded |
| 3 | `KCC0RP1B_manual_throttle_1to1_EXPERIMENTAL` | `build_manual_throttle_kcc.py --one-to-one` | B2A65BD2 | `563a881f…eba7` | Superseded |
| 4 | `KCC0RP1B_manual_throttle_fullrange_EXPERIMENTAL` | `build_manual_throttle_kcc.py --full-range` | 52CE180C | `ad948a6a…fe10` | Base for 5 to 8 |
| 5 | `KCC0RP1B_stage2_manual_throttle_EXPERIMENTAL` | `build_stage2_transplant_kcc.py` | A6EA947C | `e6c27ea4…f4e4` | Superseded |
| 6 | `KCC0RP1B_stage2_nocop_manual_throttle_EXPERIMENTAL` | `… --with-cop` | B0E8940E | `1be7e9b7…39d3` | Rejected by owner (keep the extra fuel) |
| 7 | `KCC0RP1B_stage2_noboostdiag_manual_throttle_EXPERIMENTAL` | `… --no-boost-diag` | 7F9C6ED3 | `b3045ea7…9432` | Superseded |
| 8 | **`KCC0RP1B_stage2_noboostdiag_pops_manual_throttle_EXPERIMENTAL`** | `build_pops_fuelcut_kcc.py` (on top of 7) | **1B2C9337** | `b53861ae…9a69` | **Current pick** |

Flash command for file 8, run from `GF01_R7_Bench` with the file copied there. It passed
`genesis_r7.py flash-write --simulate` end to end. The region SHA covers the 0x1FFC0-byte data
block (cal + base bytes 0x1CC00–0x1FFBF):

```
py genesis_r7.py flash-write --vehicle --i-have-battery-support --cal KCC0RP1B_stage2_noboostdiag_pops_manual_throttle_EXPERIMENTAL_PREPARED.bin --base-region rom_cal_040000_060000.bin --confirm-sha ee493d31a4d355731ebdc85f4b10714d386d35056637aecd35006a72f7ff27fa
```

To return to stock, the region SHA for the original backup with the same base region is
`585ca3e3f98aaeac56a2f6b1fc6c1e6234e519c7e72bf0606a6ce5c16941c3f0`. Afterwards `read-cal` should
show 1871C149 for stock, or 1B2C9337 for file 8.

Region SHAs of the other files: file 7 is `16cea8c7…f0f0`. For any other file, run the tool with
`--simulate` and no `--confirm-sha`, and it prints the SHA.

## 3. Throttle

### 3.1 Torque-request linear map (file 1, superseded)

- Tables: three 12x12 u16 "Driver interpretation" maps at cal **+0xF0D0, +0xF1F0, +0xF310**. They
  are byte-identical to XDF 0x4E2B2/0x4E3D2/0x4E4F2. Pedal axes at +0x117E/+0x1198/+0x11B2 are
  [3…870] raw, 0.3–85.0 % (raw×100/1024). **Strong**
- Columns are pedal and rows are RPM. **Guess**, supported by every row running 0 → 32768.
- The high- and low-speed tables are identical, so which one is which is unknown. Both got the same
  edit.
- Edit: every row = 32768·(p−3)/(870−3), so 0 at the first pedal point and 1.0 at 85 %. This is a
  *torque request*, not plate angle. It is softer than stock in mid-pedal (about 42 % vs 56 %
  request at 36 % pedal).

### 3.2 Manual throttle mode (files 2–4, in use)

- `lc_tps_sp_man_ena` ("flag to enable manual throttle position setting"): the A2L puts it at
  0x847D98. Context match puts it at KCC cal **+0x84D0** (48 of 49 surrounding bytes), ref 0x48024.
  The flag is 0 in KCC, the reference and the Stage 2 file. **Guess (strong context)**
- `ip_tps_sp_man` (8 RPM × 12 pedal, u16, unit °TPS = raw/137.096, range 0–119.5) at KCC
  **+0x16D74**. Byte-identical to reference 0x566D8, unique. RPM axis +0x7DCA (608…6016), pedal axis
  +0x7E84 (0, 0.78, 5.08, 10.16, 19.92, 30.08, 39.84, 50, 62.89, 64.06, 80.08, 89.84 %). **Strong**
- Stage 2 had edited this table to near 1:1 but left the flag off, so its edit did nothing.
- File 2: Stage 2 table + flag on. File 3: each cell = its pedal %, with top 89.84. File 4 (used):
  a straight line from 0 at 0 % pedal to the stock WOT value 100 °TPS at 89.84 %, about 1.113×
  pedal (10 % → 11.3, 50 % → 55.7, 80 % → 89.1). I didn't use 119.5, because a setpoint past the
  mechanical stop risks a throttle-deviation fault.
- **Open:** what manual mode overrides once it's on (traction control, TCU shift torque cuts,
  cruise, idle). An earlier reference-disassembly audit showed the final throttle setpoint is chosen
  from several sources by state and then limited. Whether 100 °TPS equals a fully open plate is also
  unverified. Log pedal % against actual TPS on the first drive.

## 4. Stage 2 transplant (files 5–7)

Method:

1. Diff the Stage 2 file against the reference (295 change runs).
2. Name the runs from the XDF, the A2L/S19 context, and an earlier audit
   (`calibration_validation/stage2_reference/STAGE2_REFERENCE_AUDIT.json`).
3. For each wanted table, find the reference *stock* bytes in KCC.
   - If they match exactly (unique), copy the Stage 2 bytes.
   - If KCC differs, remap by axis. The two ignition maps use a different KCC RPM axis at +0x5BF1:
     640, 800, 992, 1504, 2016, 2240, 2496, **3008**, 3488, 4000, 4512, 4992, 5504, **5888**, 6016,
     6624. KCC has no 2816 and adds 5888. Rows with an RPM shared with the reference take the Stage 2
     row (or the Stage 2 delta where KCC's own row differs, which happened only for 6016 rpm in
     basic ignition). The 5888 row takes values set to a constant on both neighbours, otherwise an
     interpolated delta.

### 4.1 Carried over

| Table | KCC cal offset | Change (Stage 2 vs reference) | Confidence |
|---|---|---|---|
| Basic ignition angle (16×12 u8, °=raw·0.375−35.625) | +0x12210 | +1.125° in load columns 6–11 from 2496 rpm up; −5.25° in columns 5–11 for 640–992 rpm | Strong location, axis remap verified by row content |
| Reference ignition angle | +0x12390 | **−12.0° in the two lowest-load columns from 3488 rpm up (overrun, pops)**; +1.125° columns 6–11 from 2496 rpm | Strong |
| Basic minimum ignition angle difference | +0x122D0 | up to −28.9° in 18 cells (lets the overrun retard through) | Strong (exact match) |
| Lambda full load enrichment (12×8) | +0x12918 | richer: about 0.87 → 0.78 at full load | Strong |
| Open loop wastegate control signal (12×8) | +0x14414 | 93.0 % → 90.0 % in 12 cells | Strong |
| ip_maf_max_stnd, max intake air (8) | +0x8136 | 700–1120 → 1389 flat (airflow limit removed) | Strong |
| Operating point correction for injected fuel mass | +0x192CA | up to +0.13 in 56 cells | Strong |
| ip_maf_sp, setpoint MAF vs torque | +0x12AE0 | 8 cells raised | Strong |
| ip_pq_ex_estim, turbine pressure quotient estimate | +0x1469C | 22 cells raised | Strong |
| CAP_H overboost threshold (6×6) **file 7+** | +0x13FA4 | 1800–2300 → 5434 (never trips) | Strong |
| CAP_L underboost threshold (6×6) **file 7+** | +0x1433C | 300–1700 → 0 (never trips) | Strong |

CAP_H/CAP_L were turned off at the owner's request so that higher boost doesn't set a fault. With
them off, only the wastegate limits a boost spike.

### 4.2 Deliberately not carried over

- **Emissions/OBD diagnostics and readiness:** misfire thresholds and MIL mode, catalyst monitor,
  EVAP/DTP, VIN diagnosis, readiness status, O2 plausibility, thermostat diagnosis. Declined,
  because disabling emissions monitoring on a road vehicle is tampering. The owner asked for the
  rear-O2 / catalyst-efficiency code to be suppressed (catless test pipe). That was also declined.
  The stored-code approach (read DTCs and flag anything except the cat code) was offered instead.
- **Component protection:** `ip_lamb_cop_pctl` at +0x1A202, the lambda 0.8–0.9 → 1.0 enrichment
  for exhaust-temperature protection. File 6 removed it, then the owner chose to keep it, because it
  also protects the turbo, the valves and the pistons. A second similar Stage 2 table (ref 0x599CE,
  KCC +0x1A1BA, 0.85 → 1.0) is also kept stock.
- **Diagnostics/plausibility:** TPS/MAF plausibility tables, purge, start and warm-up fuel, and the
  Stage 2 driver-demand maps (the throttle is handled by manual mode).
- **Unnamed Stage 2 tables:** these exist byte-identical in KCC but their purpose is unknown, so
  none were transplanted:

| Reference | KCC cal | What Stage 2 does | Guess |
|---|---|---|---|
| 0x4B926 (20 rows × 10 cells) | +0xC10A | plateau 12160 → 13734 (+13 %) | torque or load ceiling. The most likely source of extra boost |
| 0x52D36 | +0x13A02 | top-end cells about +3 % | another air limit |
| 0x4DCB2 (256 B) | +0xEA70 | heavily reshaped | unknown, riskiest |
| 0x4D37B and 0x4D4FB (about 319 B each) | +0xDFB9 | 1–9 % adjustments | VE-like model tables |
| 0x56B39 (143 B) | +0x171D5 | 2–20 % changes | unknown |

Recommendation: flash file 8 and log first. Add the first two only if boost stays under about
16 psi.

## 5. Pops: overrun fuel-cut delay (file 8)

- The A2L names `ip_t_min_pu_at_dt` ("minimum time delay for PUC activation after entry in PU if
  LV_DT=1") and `ip_t_min_pu_tcu`. PU = overrun, PUC = overrun fuel cut. Scale 0.01 s.
- In KCC: +0x3462 `ip_t_min_pu_at_dt`, 6 × u2, stock (1.00, 1.00, 1.00, 1.00, 0.30, 0.10 s). Values
  are byte-identical to the reference, and its 6-point RPM axis is at +0xEF6 (800, 2496, 3008, 4000,
  4992, 6016). After it sits an 8-point curve only KCC has (+0x346E: 1.00, 1.00, 1.00, 1.00, 0.70,
  0.35, 0, 0; purpose unknown, left stock), then `ip_t_min_pu_tcu` at +0x347E (stock). **Strong for
  +0x3462**
- `lc_dt_pu_ena` ("allow LV_DT detection in PU") at +0x4342 was 0 in KCC (1 in the reference and
  Stage 2), so the curve was probably unused. **Guess (34/40 context)**
- Stage 2 set these delays to 0, which cuts fuel *sooner* and is the opposite of what makes pops.
  It wasn't copied.
- File 8: switch → 1, `ip_t_min_pu_at_dt` = 2.00 s at every point. This stays under
  `c_t_max_pu` = 2.50 s (KCC +0x3FA6, **Guess**). Combined with the −12° overrun timing above
  3488 rpm, this gives the pops. Side effects: less engine braking and more fuel used on overrun.
  It's unknown what else enabling LV_DT in PU changes.

## 6. Boost expectations (estimates, not read from a table)

There is no single boost-target table. Boost follows the requested airflow, and the airflow limit
went from about 1100 to 1389 (+24 % at peak). Based on general knowledge of the stock BK1 2.0T
(about 12–13 psi peak), expect about **16–18 psi peak tapering to 14–15 psi by redline**, limited
by the stock turbo. **Guess**

Back off if:

- boost exceeds **20 psi** at any point,
- boost holds 18 psi or more past about 5,500 rpm,
- boost climbs from pull to pull or overshoots its peak (wastegate).

The stock CAP_H top value 2300 is about 18.7 psi gauge, if the unit is absolute hPa (unit is a
**Guess**). Log boost, RPM, knock/ignition retard, pedal % and actual TPS on the first pulls.

## 7. Open questions

1. SIM2K-141 programming over KWP is unproven anywhere (GKFlasher: "no support yet"). Prove the
   round trip by flashing the *unmodified* original and reading back 1871C149 before any tune.
2. What manual throttle mode overrides, and whether 100 °TPS is a fully open plate.
3. What `lc_dt_pu_ena` = 1 affects beyond the overrun fuel-cut delay. The purpose of the KCC-only
   8-point curve at +0x346E.
4. Real boost numbers, and whether the unnamed Stage 2 tables (section 4.2) are wanted.
5. Units of CAP_H/CAP_L and of several model tables.
6. Stage 2 deltas assume the reference ROM equals the Stage 2 file's stock. That is unconfirmed,
   because no stock K0H0RH2C exists.

## Appendix A: every changed cell, original backup → file 8

Generated by comparing the two files. Every byte that differs (other than the CRC word at +0x1C4)
falls in one of these tables. Scales are from the XDF/A2L; "guess" marks a scale I inferred.

### Manual throttle switch lc_tps_sp_man_ena — cal +0x084D0 (ECU 0x8484D0), 1x1, flag

1 of 1 cells changed.

| row | col | stock | new |
|---|---|---|---|
| 0 | 0 | 0 | 1 |

### Manual throttle setpoint ip_tps_sp_man — cal +0x16D74 (ECU 0x856D74), 8x12, °TPS

80 of 96 cells changed. Rows: RPM 608..6016; columns: pedal 0..89.8 %.

| row | col | stock | new |
|---|---|---|---|
| 0 | 1 | 3.078 | 0.868 |
| 0 | 2 | 5.099 | 5.653 |
| 0 | 3 | 7.002 | 11.306 |
| 0 | 4 | 10.197 | 22.174 |
| 0 | 5 | 14.8 | 33.48 |
| 0 | 6 | 20.001 | 44.348 |
| 0 | 7 | 30.103 | 55.654 |
| 0 | 8 | 80.002 | 70.002 |
| 0 | 9 | 100.003 | 71.308 |
| 0 | 10 | 100.003 | 89.134 |
| 1 | 1 | 3.078 | 0.868 |
| 1 | 2 | 5.099 | 5.653 |
| 1 | 3 | 7.002 | 11.306 |
| 1 | 4 | 10.197 | 22.174 |
| 1 | 5 | 14.8 | 33.48 |
| 1 | 6 | 20.001 | 44.348 |
| 1 | 7 | 30.103 | 55.654 |
| 1 | 8 | 80.002 | 70.002 |
| 1 | 9 | 100.003 | 71.308 |
| 1 | 10 | 100.003 | 89.134 |
| 2 | 1 | 3.078 | 0.868 |
| 2 | 2 | 5.099 | 5.653 |
| 2 | 3 | 7.002 | 11.306 |
| 2 | 4 | 10.197 | 22.174 |
| 2 | 5 | 14.8 | 33.48 |
| 2 | 6 | 20.001 | 44.348 |
| 2 | 7 | 30.103 | 55.654 |
| 2 | 8 | 80.002 | 70.002 |
| 2 | 9 | 100.003 | 71.308 |
| 2 | 10 | 100.003 | 89.134 |
| 3 | 1 | 3.078 | 0.868 |
| 3 | 2 | 5.099 | 5.653 |
| 3 | 3 | 7.002 | 11.306 |
| 3 | 4 | 10.197 | 22.174 |
| 3 | 5 | 14.8 | 33.48 |
| 3 | 6 | 20.001 | 44.348 |
| 3 | 7 | 30.103 | 55.654 |
| 3 | 8 | 80.002 | 70.002 |
| 3 | 9 | 100.003 | 71.308 |
| 3 | 10 | 100.003 | 89.134 |
| 4 | 1 | 3.078 | 0.868 |
| 4 | 2 | 5.099 | 5.653 |
| 4 | 3 | 7.002 | 11.306 |
| 4 | 4 | 10.197 | 22.174 |
| 4 | 5 | 14.8 | 33.48 |
| 4 | 6 | 20.001 | 44.348 |
| 4 | 7 | 30.103 | 55.654 |
| 4 | 8 | 80.002 | 70.002 |
| 4 | 9 | 100.003 | 71.308 |
| 4 | 10 | 100.003 | 89.134 |
| 5 | 1 | 3.078 | 0.868 |
| 5 | 2 | 5.099 | 5.653 |
| 5 | 3 | 7.002 | 11.306 |
| 5 | 4 | 10.197 | 22.174 |
| 5 | 5 | 14.8 | 33.48 |
| 5 | 6 | 20.001 | 44.348 |
| 5 | 7 | 30.103 | 55.654 |
| 5 | 8 | 80.002 | 70.002 |
| 5 | 9 | 100.003 | 71.308 |
| 5 | 10 | 100.003 | 89.134 |
| 6 | 1 | 3.078 | 0.868 |
| 6 | 2 | 5.099 | 5.653 |
| 6 | 3 | 7.002 | 11.306 |
| 6 | 4 | 10.197 | 22.174 |
| 6 | 5 | 14.8 | 33.48 |
| 6 | 6 | 20.001 | 44.348 |
| 6 | 7 | 30.103 | 55.654 |
| 6 | 8 | 80.002 | 70.002 |
| 6 | 9 | 100.003 | 71.308 |
| 6 | 10 | 100.003 | 89.134 |
| 7 | 1 | 3.078 | 0.868 |
| 7 | 2 | 5.099 | 5.653 |
| 7 | 3 | 7.002 | 11.306 |
| 7 | 4 | 10.197 | 22.174 |
| 7 | 5 | 14.8 | 33.48 |
| 7 | 6 | 20.001 | 44.348 |
| 7 | 7 | 30.103 | 55.654 |
| 7 | 8 | 80.002 | 70.002 |
| 7 | 9 | 100.003 | 71.308 |
| 7 | 10 | 100.003 | 89.134 |

### Basic minimum ignition angle difference — cal +0x122D0 (ECU 0x8522D0), 16x12, °

18 of 192 cells changed. Rows: RPM; columns: load.

| row | col | stock | new |
|---|---|---|---|
| 10 | 0 | 29.25 | 0.375 |
| 10 | 1 | 29.25 | 0.375 |
| 10 | 2 | 29.25 | 0.375 |
| 11 | 0 | 29.25 | 0.375 |
| 11 | 1 | 29.25 | 0.375 |
| 11 | 2 | 29.25 | 0.375 |
| 12 | 0 | 27.375 | 0.375 |
| 12 | 1 | 27.375 | 0.375 |
| 12 | 2 | 27.375 | 0.375 |
| 13 | 0 | 27.375 | 0.375 |
| 13 | 1 | 27.375 | 0.375 |
| 13 | 2 | 26.25 | 0.375 |
| 14 | 0 | 25.125 | 0.375 |
| 14 | 1 | 25.125 | 0.375 |
| 14 | 2 | 24.375 | 0.375 |
| 15 | 0 | 24 | 0.375 |
| 15 | 1 | 24 | 0.375 |
| 15 | 2 | 23.625 | 0.375 |

### Lambda full load enrichment — cal +0x12918 (ECU 0x852918), 12x8, lambda

33 of 96 cells changed.

| row | col | stock | new |
|---|---|---|---|
| 0 | 6 | 0.871 | 0.782 |
| 0 | 7 | 0.871 | 0.782 |
| 1 | 6 | 0.871 | 0.782 |
| 1 | 7 | 0.871 | 0.782 |
| 2 | 6 | 0.86 | 0.782 |
| 2 | 7 | 0.86 | 0.782 |
| 3 | 6 | 0.85 | 0.782 |
| 3 | 7 | 0.85 | 0.782 |
| 4 | 6 | 0.85 | 0.782 |
| 4 | 7 | 0.85 | 0.782 |
| 5 | 6 | 0.85 | 0.782 |
| 5 | 7 | 0.85 | 0.782 |
| 6 | 5 | 0.871 | 0.84 |
| 6 | 6 | 0.85 | 0.782 |
| 6 | 7 | 0.85 | 0.782 |
| 7 | 4 | 0.924 | 0.872 |
| 7 | 5 | 0.871 | 0.825 |
| 7 | 6 | 0.85 | 0.805 |
| 7 | 7 | 0.85 | 0.805 |
| 8 | 6 | 0.85 | 0.805 |
| 8 | 7 | 0.85 | 0.805 |
| 9 | 4 | 0.909 | 0.916 |
| 9 | 5 | 0.856 | 0.859 |
| 9 | 6 | 0.85 | 0.805 |
| 9 | 7 | 0.85 | 0.805 |
| 10 | 4 | 0.9 | 0.916 |
| 10 | 5 | 0.854 | 0.859 |
| 10 | 6 | 0.85 | 0.805 |
| 10 | 7 | 0.85 | 0.805 |
| 11 | 4 | 0.9 | 0.916 |
| 11 | 5 | 0.85 | 0.859 |
| 11 | 6 | 0.85 | 0.805 |
| 11 | 7 | 0.85 | 0.805 |

### Open loop wastegate control signal — cal +0x14414 (ECU 0x854414), 12x8, %

12 of 96 cells changed.

| row | col | stock | new |
|---|---|---|---|
| 0 | 1 | 92.999 | 89.999 |
| 0 | 2 | 92.999 | 89.999 |
| 0 | 3 | 92.999 | 89.999 |
| 0 | 4 | 92.999 | 89.999 |
| 0 | 5 | 92.999 | 89.999 |
| 0 | 6 | 92.999 | 89.999 |
| 0 | 7 | 92.999 | 89.999 |
| 1 | 4 | 92.999 | 89.999 |
| 1 | 5 | 92.999 | 89.999 |
| 1 | 6 | 92.999 | 89.999 |
| 1 | 7 | 92.999 | 89.999 |
| 2 | 7 | 92.001 | 89.999 |

### Max intake air at standard pressure ip_maf_max_stnd — cal +0x08136 (ECU 0x848136), 1x8, (A2L units)

8 of 8 cells changed. Rows: ; columns: RPM.

| row | col | stock | new |
|---|---|---|---|
| 0 | 0 | 700 | 1389 |
| 0 | 1 | 1100.009 | 1389 |
| 0 | 2 | 1119.996 | 1389 |
| 0 | 3 | 1059.993 | 1389 |
| 0 | 4 | 949.992 | 1389 |
| 0 | 5 | 930.006 | 1389 |
| 0 | 6 | 880.007 | 1389 |
| 0 | 7 | 859.999 | 1389 |

### Operating point correction for injected fuel mass — cal +0x192CA (ECU 0x8592CA), 12x16, factor (raw/32768, guess)

56 of 192 cells changed.

| row | col | stock | new |
|---|---|---|---|
| 8 | 2 | 1 | 1.05 |
| 8 | 3 | 1 | 1.05 |
| 8 | 4 | 0.949 | 1.029 |
| 8 | 5 | 0.978 | 1.057 |
| 8 | 6 | 0.998 | 1.078 |
| 8 | 7 | 1.01 | 1.09 |
| 8 | 8 | 1.01 | 1.09 |
| 8 | 9 | 1.01 | 1.09 |
| 8 | 10 | 1.035 | 1.115 |
| 8 | 11 | 1.023 | 1.103 |
| 8 | 12 | 1.025 | 1.074 |
| 8 | 13 | 1.002 | 1.052 |
| 8 | 14 | 1.015 | 1.065 |
| 8 | 15 | 1.008 | 1.058 |
| 9 | 2 | 1 | 1.05 |
| 9 | 3 | 1 | 1.05 |
| 9 | 4 | 0.96 | 1.04 |
| 9 | 5 | 0.991 | 1.07 |
| 9 | 6 | 0.989 | 1.069 |
| 9 | 7 | 1.014 | 1.094 |
| 9 | 8 | 1.014 | 1.094 |
| 9 | 9 | 1.007 | 1.087 |
| 9 | 10 | 1.013 | 1.093 |
| 9 | 11 | 1.021 | 1.101 |
| 9 | 12 | 1.018 | 1.068 |
| 9 | 13 | 1 | 1.05 |
| 9 | 14 | 1 | 1.05 |
| 9 | 15 | 1 | 1.08 |
| 10 | 2 | 1 | 1.05 |
| 10 | 3 | 1 | 1.05 |
| 10 | 4 | 0.975 | 1.055 |
| 10 | 5 | 0.99 | 1.07 |
| 10 | 6 | 0.991 | 1.071 |
| 10 | 7 | 1.013 | 1.093 |
| 10 | 8 | 1.017 | 1.097 |
| 10 | 9 | 1.006 | 1.086 |
| 10 | 10 | 1.018 | 1.098 |
| 10 | 11 | 1.008 | 1.088 |
| 10 | 12 | 1.003 | 1.053 |
| 10 | 13 | 1 | 1.05 |
| 10 | 14 | 1 | 1.05 |
| 10 | 15 | 0.972 | 1.08 |
| 11 | 2 | 1 | 1.05 |
| 11 | 3 | 1 | 1.05 |
| 11 | 4 | 0.985 | 1.065 |
| 11 | 5 | 1 | 1.08 |
| 11 | 6 | 1.008 | 1.088 |
| 11 | 7 | 1.03 | 1.11 |
| 11 | 8 | 1.02 | 1.1 |
| 11 | 9 | 1.02 | 1.152 |
| 11 | 10 | 1.021 | 1.153 |
| 11 | 11 | 1.018 | 1.151 |
| 11 | 12 | 1.001 | 1.051 |
| 11 | 13 | 1 | 1.05 |
| 11 | 14 | 1 | 1.05 |
| 11 | 15 | 1 | 1.08 |

### Setpoint MAF vs torque ip_maf_sp — cal +0x12AE0 (ECU 0x852AE0), 12x16, raw

8 of 192 cells changed.

| row | col | stock | new |
|---|---|---|---|
| 0 | 0 | 2281 | 2282 |
| 7 | 7 | 63750 | 65535 |
| 8 | 3 | 61905 | 65535 |
| 8 | 15 | 59322 | 65535 |
| 9 | 11 | 57734 | 65535 |
| 10 | 7 | 58183 | 65535 |
| 11 | 3 | 62070 | 65535 |
| 11 | 15 | 64848 | 65535 |

### Turbine pressure quotient estimate ip_pq_ex_estim — cal +0x1469C (ECU 0x85469C), 1x52, ratio (raw/16384, guess)

22 of 52 cells changed.

| row | col | stock | new |
|---|---|---|---|
| 0 | 18 | 0.95 | 1.015 |
| 0 | 19 | 0.95 | 1 |
| 0 | 20 | 0.95 | 1 |
| 0 | 21 | 0.93 | 1 |
| 0 | 24 | 0.95 | 1.015 |
| 0 | 25 | 0.95 | 1 |
| 0 | 26 | 0.95 | 1 |
| 0 | 27 | 0.9 | 1 |
| 0 | 30 | 1 | 1.05 |
| 0 | 31 | 0.98 | 1.02 |
| 0 | 32 | 0.95 | 1 |
| 0 | 33 | 0.88 | 1 |
| 0 | 34 | 0.9 | 0.925 |
| 0 | 35 | 0.9 | 0.925 |
| 0 | 38 | 0.98 | 1.04 |
| 0 | 39 | 0.88 | 1.02 |
| 0 | 40 | 0.9 | 0.925 |
| 0 | 41 | 0.9 | 0.925 |
| 0 | 44 | 1 | 1.05 |
| 0 | 45 | 0.9 | 1.04 |
| 0 | 50 | 1.04 | 1.065 |
| 0 | 51 | 1 | 1.06 |

### CAP_H overboost threshold — cal +0x13FA4 (ECU 0x853FA4), 6x6, hPa (guess)

36 of 36 cells changed.

| row | col | stock | new |
|---|---|---|---|
| 0 | 0 | 1799.974 | 5434 |
| 0 | 1 | 1799.974 | 5434 |
| 0 | 2 | 1799.974 | 5434 |
| 0 | 3 | 1799.974 | 5434 |
| 0 | 4 | 1799.974 | 5434 |
| 0 | 5 | 1799.974 | 5434 |
| 1 | 0 | 1799.974 | 5434 |
| 1 | 1 | 1799.974 | 5434 |
| 1 | 2 | 1799.974 | 5434 |
| 1 | 3 | 1799.974 | 5434 |
| 1 | 4 | 1799.974 | 5434 |
| 1 | 5 | 1799.974 | 5434 |
| 2 | 0 | 1849.973 | 5434 |
| 2 | 1 | 1849.973 | 5434 |
| 2 | 2 | 1849.973 | 5434 |
| 2 | 3 | 1849.973 | 5434 |
| 2 | 4 | 1849.973 | 5434 |
| 2 | 5 | 1849.973 | 5434 |
| 3 | 0 | 1999.971 | 5434 |
| 3 | 1 | 1999.971 | 5434 |
| 3 | 2 | 1999.971 | 5434 |
| 3 | 3 | 1999.971 | 5434 |
| 3 | 4 | 1999.971 | 5434 |
| 3 | 5 | 1999.971 | 5434 |
| 4 | 0 | 2199.968 | 5434 |
| 4 | 1 | 2199.968 | 5434 |
| 4 | 2 | 2199.968 | 5434 |
| 4 | 3 | 2199.968 | 5434 |
| 4 | 4 | 2199.968 | 5434 |
| 4 | 5 | 2199.968 | 5434 |
| 5 | 0 | 2299.966 | 5434 |
| 5 | 1 | 2299.966 | 5434 |
| 5 | 2 | 2299.966 | 5434 |
| 5 | 3 | 2299.966 | 5434 |
| 5 | 4 | 2299.966 | 5434 |
| 5 | 5 | 2299.966 | 5434 |

### CAP_L underboost threshold — cal +0x1433C (ECU 0x85433C), 6x6, hPa (guess)

36 of 36 cells changed.

| row | col | stock | new |
|---|---|---|---|
| 0 | 0 | 299.996 | 0 |
| 0 | 1 | 299.996 | 0 |
| 0 | 2 | 299.996 | 0 |
| 0 | 3 | 299.996 | 0 |
| 0 | 4 | 299.996 | 0 |
| 0 | 5 | 299.996 | 0 |
| 1 | 0 | 599.991 | 0 |
| 1 | 1 | 599.991 | 0 |
| 1 | 2 | 599.991 | 0 |
| 1 | 3 | 599.991 | 0 |
| 1 | 4 | 599.991 | 0 |
| 1 | 5 | 599.991 | 0 |
| 2 | 0 | 999.985 | 0 |
| 2 | 1 | 999.985 | 0 |
| 2 | 2 | 999.985 | 0 |
| 2 | 3 | 999.985 | 0 |
| 2 | 4 | 999.985 | 0 |
| 2 | 5 | 999.985 | 0 |
| 3 | 0 | 999.985 | 0 |
| 3 | 1 | 1149.983 | 0 |
| 3 | 2 | 1199.982 | 0 |
| 3 | 3 | 1199.982 | 0 |
| 3 | 4 | 1199.982 | 0 |
| 3 | 5 | 1199.982 | 0 |
| 4 | 0 | 999.985 | 0 |
| 4 | 1 | 1149.983 | 0 |
| 4 | 2 | 1449.979 | 0 |
| 4 | 3 | 1499.978 | 0 |
| 4 | 4 | 1499.978 | 0 |
| 4 | 5 | 1499.978 | 0 |
| 5 | 0 | 999.985 | 0 |
| 5 | 1 | 1149.983 | 0 |
| 5 | 2 | 1549.977 | 0 |
| 5 | 3 | 1699.975 | 0 |
| 5 | 4 | 1699.975 | 0 |
| 5 | 5 | 1699.975 | 0 |

### Basic ignition angle — cal +0x12210 (ECU 0x852210), 16x12, °

81 of 192 cells changed. Rows: RPM 640..6624 (KCC axis); columns: load 98..1198 mg/stk.

| row | col | stock | new |
|---|---|---|---|
| 0 | 5 | -6 | -11.25 |
| 0 | 6 | -9 | -14.25 |
| 0 | 7 | -10.5 | -15.75 |
| 0 | 8 | -12.75 | -18 |
| 0 | 9 | -14.625 | -19.875 |
| 0 | 10 | -14.625 | -19.875 |
| 0 | 11 | -14.625 | -19.875 |
| 1 | 5 | -3 | -8.25 |
| 1 | 6 | -4.875 | -10.125 |
| 1 | 7 | -6.375 | -11.625 |
| 1 | 8 | -7.875 | -13.125 |
| 1 | 9 | -10.5 | -15.75 |
| 1 | 10 | -10.5 | -15.75 |
| 1 | 11 | -10.5 | -15.75 |
| 2 | 5 | -0.375 | -5.625 |
| 2 | 6 | -1.875 | -7.125 |
| 2 | 7 | -3.375 | -8.625 |
| 2 | 8 | -4.875 | -10.125 |
| 2 | 9 | -6.75 | -12 |
| 2 | 10 | -7.875 | -13.125 |
| 2 | 11 | -7.875 | -13.125 |
| 6 | 6 | 11.625 | 12.75 |
| 6 | 7 | 6.75 | 7.875 |
| 6 | 8 | 4.125 | 5.25 |
| 6 | 9 | 1.875 | 3 |
| 6 | 10 | 0.375 | 1.5 |
| 6 | 11 | -0.375 | 0.75 |
| 7 | 6 | 15 | 16.125 |
| 7 | 7 | 9.75 | 10.875 |
| 7 | 8 | 7.5 | 8.625 |
| 7 | 9 | 5.25 | 6.375 |
| 7 | 10 | 3.375 | 4.5 |
| 7 | 11 | 2.625 | 3.75 |
| 8 | 6 | 17.625 | 18.75 |
| 8 | 7 | 12.75 | 13.875 |
| 8 | 8 | 9.75 | 10.875 |
| 8 | 9 | 6.375 | 7.5 |
| 8 | 10 | 4.5 | 5.625 |
| 8 | 11 | 3.75 | 4.875 |
| 9 | 6 | 20.25 | 21.375 |
| 9 | 7 | 15.375 | 16.5 |
| 9 | 8 | 10.875 | 12 |
| 9 | 9 | 7.125 | 8.25 |
| 9 | 10 | 5.625 | 6.75 |
| 9 | 11 | 5.25 | 6.375 |
| 10 | 6 | 23.25 | 24.375 |
| 10 | 7 | 17.625 | 18.75 |
| 10 | 8 | 12 | 13.125 |
| 10 | 9 | 8.25 | 9.375 |
| 10 | 10 | 7.125 | 8.25 |
| 10 | 11 | 6.75 | 7.875 |
| 11 | 6 | 24.375 | 25.5 |
| 11 | 7 | 19.125 | 20.25 |
| 11 | 8 | 12.75 | 13.875 |
| 11 | 9 | 9 | 10.125 |
| 11 | 10 | 8.25 | 9.375 |
| 11 | 11 | 7.5 | 8.625 |
| 12 | 6 | 24 | 25.125 |
| 12 | 7 | 18.75 | 19.875 |
| 12 | 8 | 12.375 | 13.5 |
| 12 | 9 | 9 | 10.125 |
| 12 | 10 | 8.625 | 9.75 |
| 12 | 11 | 8.25 | 9.375 |
| 13 | 6 | 22.5 | 23.625 |
| 13 | 7 | 18.375 | 19.5 |
| 13 | 8 | 12 | 13.125 |
| 13 | 9 | 9 | 10.125 |
| 13 | 10 | 8.625 | 9.75 |
| 13 | 11 | 8.25 | 9.375 |
| 14 | 6 | 22.125 | 23.25 |
| 14 | 7 | 18 | 19.125 |
| 14 | 8 | 13.875 | 15 |
| 14 | 9 | 10.875 | 12 |
| 14 | 10 | 8.625 | 9.75 |
| 14 | 11 | 8.25 | 9.375 |
| 15 | 6 | 20.625 | 21.75 |
| 15 | 7 | 17.25 | 18.375 |
| 15 | 8 | 12 | 13.125 |
| 15 | 9 | 9 | 10.125 |
| 15 | 10 | 8.625 | 9.75 |
| 15 | 11 | 8.625 | 9.75 |

### Reference ignition angle — cal +0x12390 (ECU 0x852390), 16x12, °

76 of 192 cells changed. Rows: RPM 640..6624 (KCC axis); columns: load.

| row | col | stock | new |
|---|---|---|---|
| 6 | 6 | 25.875 | 27 |
| 6 | 7 | 24 | 25.125 |
| 6 | 8 | 23.625 | 24.75 |
| 6 | 9 | 24 | 25.125 |
| 6 | 10 | 24 | 25.125 |
| 6 | 11 | 23.625 | 24.75 |
| 7 | 6 | 28.5 | 29.625 |
| 7 | 7 | 26.25 | 27.375 |
| 7 | 8 | 25.875 | 27 |
| 7 | 9 | 25.875 | 27 |
| 7 | 10 | 25.875 | 27 |
| 7 | 11 | 25.125 | 26.25 |
| 8 | 0 | 45 | -12 |
| 8 | 1 | 45 | -12 |
| 8 | 6 | 29.625 | 30.75 |
| 8 | 7 | 27.375 | 28.5 |
| 8 | 8 | 27 | 28.125 |
| 8 | 9 | 27 | 28.125 |
| 8 | 10 | 27.375 | 28.5 |
| 8 | 11 | 27.75 | 28.875 |
| 9 | 0 | 45 | -12 |
| 9 | 1 | 45 | -12 |
| 9 | 6 | 30 | 31.125 |
| 9 | 7 | 28.125 | 29.25 |
| 9 | 8 | 28.125 | 29.25 |
| 9 | 9 | 28.5 | 29.625 |
| 9 | 10 | 28.5 | 29.625 |
| 9 | 11 | 28.5 | 29.625 |
| 10 | 0 | 45 | -12 |
| 10 | 1 | 45 | -12 |
| 10 | 6 | 30.75 | 31.875 |
| 10 | 7 | 29.625 | 30.75 |
| 10 | 8 | 29.625 | 30.75 |
| 10 | 9 | 31.125 | 32.25 |
| 10 | 10 | 31.5 | 32.625 |
| 10 | 11 | 32.25 | 33.375 |
| 11 | 0 | 43.125 | -12 |
| 11 | 1 | 43.125 | -12 |
| 11 | 6 | 31.125 | 32.25 |
| 11 | 7 | 29.25 | 30.375 |
| 11 | 8 | 30.375 | 31.5 |
| 11 | 9 | 33.375 | 34.5 |
| 11 | 10 | 35.25 | 36.375 |
| 11 | 11 | 34.5 | 35.625 |
| 12 | 0 | 40.125 | -12 |
| 12 | 1 | 40.125 | -12 |
| 12 | 6 | 31.5 | 32.625 |
| 12 | 7 | 31.875 | 33 |
| 12 | 8 | 33 | 34.125 |
| 12 | 9 | 32.25 | 33.375 |
| 12 | 10 | 31.875 | 33 |
| 12 | 11 | 31.875 | 33 |
| 13 | 0 | 38.25 | -12 |
| 13 | 1 | 38.25 | -12 |
| 13 | 6 | 29.625 | 30.75 |
| 13 | 7 | 30 | 31.125 |
| 13 | 8 | 31.125 | 32.25 |
| 13 | 9 | 34.125 | 35.25 |
| 13 | 10 | 34.125 | 35.25 |
| 13 | 11 | 34.125 | 35.25 |
| 14 | 0 | 37.875 | -12 |
| 14 | 1 | 37.875 | -12 |
| 14 | 6 | 29.25 | 30.375 |
| 14 | 7 | 29.25 | 30.375 |
| 14 | 8 | 30.375 | 31.5 |
| 14 | 9 | 34.875 | 36 |
| 14 | 10 | 34.875 | 36 |
| 14 | 11 | 34.875 | 36 |
| 15 | 0 | 37.875 | -12 |
| 15 | 1 | 37.875 | -12 |
| 15 | 6 | 29.25 | 30.375 |
| 15 | 7 | 29.25 | 30.375 |
| 15 | 8 | 30.375 | 31.5 |
| 15 | 9 | 34.875 | 36 |
| 15 | 10 | 34.875 | 36 |
| 15 | 11 | 34.875 | 36 |

### Overrun fuel-cut DT switch lc_dt_pu_ena — cal +0x04342 (ECU 0x844342), 1x1, flag

1 of 1 cells changed.

| row | col | stock | new |
|---|---|---|---|
| 0 | 0 | 0 | 1 |

### Overrun fuel-cut min delay ip_t_min_pu_at_dt — cal +0x03462 (ECU 0x843462), 1x6, s

6 of 6 cells changed. Rows: ; columns: RPM 800..6016.

| row | col | stock | new |
|---|---|---|---|
| 0 | 0 | 1 | 2 |
| 0 | 1 | 1 | 2 |
| 0 | 2 | 1 | 2 |
| 0 | 3 | 1 | 2 |
| 0 | 4 | 0.3 | 2 |
| 0 | 5 | 0.1 | 2 |

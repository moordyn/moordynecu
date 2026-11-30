# Phase 2: EMS16 checksum and TCM receive handler verification

## Scope
Offline analysis only. No raw user capture or proprietary ROM is redistributed. Inputs are the SHA-256 identified ROM and PCAP in live-capture-01.md. ROM offsets below are file offsets, not runtime virtual addresses. Reproduce disassembly with LLVM objcopy (-I binary -O elf32-powerpc -B powerpc) and llvm-objdump -D. Run validate_capture.py on the original PCAP. The parser is tailored to this logger's variable-length big-endian SocketCAN PCAP, not a universal capture reader.

## EMS16 (0x260) checksum solved for captured variant
Byte 7 low nibble = (sum(high_nibble(b) - low_nibble(b) for b in bytes 0..6) + high_nibble(byte7)) modulo 16.
Counter occupies byte7 bits 4..5. Bit 6 is a varying status bit of unknown meaning; bit 7 was always zero in this capture. The entire upper nibble participates in the checksum.
Derivation: remove the counter contribution, group on first seven bytes plus byte7 upper status bits; 7,969 distinct groups, zero conflicting residuals. Solve modular linear equations on nibble features, simplify to symmetric high-minus-low expression, then verify on every frame. 35,200/35,200 matches, 15,499 distinct complete payloads. No held-out vehicle; unobserved values of constant fields remain untested. This is a capture-matched formula rather than proven universal OEM code.
Examples of counter progression with fixed first seven bytes 03 04 08 00 01 AA 5F: byte7 06,17,28,39. This matches all four checksum/counter combinations.
0x2A0 byte0 bits 5..6 also increment modulo four: 34,926/35,198 transitions advance one, 191 advance two, 69 advance three, 12 repeat. These counters cannot quantify every lost frame.

## Verified mailbox dispatch
Mailbox index encoded by argument bits 5..9, controller by bits 10..11 (see driver 0x98074..0x980b0). ROM mailbox table at 0x174640.
| CAN ID | Controller/mailbox | Dispatcher call | Handler |
|---|---|---|---|
| 316 TX | 0/7 | CE270 | CD5C0 |
| 329 TX | 0/6 | CE2BC | CD978 |
| 545 TX | 0/5 | CE308 | CDCE4 |
| 2A0 TX | 0/11 | CE354 | CDE64 |
| 260 TX | 0/15 | CE3A0 | CDEE0 |
| 43F RX | 0/10 | CE648 | CEAF0 |
| 440 RX | 1/0 | CE6B0 | CED08 |
| 370 RX | 1/7 | CE718 | CEDB4 |
| 153 RX | 0/8 | CE79C | CE85C |
| 350 RX | 1/8 | CE818 | CF17C |

Important correction: CEDB4 belongs to 370 and CF17C belongs to 350, NOT 652 and 430. The latter IDs are configured in the ROM but handlers are not established.

## Torque reference and requested limits
329 byte0 bits 6..7 == 3 selects torque reference; low six bits always 35 in 8,496 captured mux-3 frames. The ROM uses the same calibration byte r13-30226 when building 329 (CDA98..CDAA0) and normalizing torque (CDF04..CDF40). The reference is 350 Nm, based on XDF indicated torque scale 1/32 Nm/internal count and the ROM factor 320 per calibration unit, consistent with related Hyundai DBC convention of 10 Nm per mux value. XDF scale is supporting evidence, not a symbol map.
853DC implements unsigned rounded multiply/divide with saturation. 260 serializer computes normalized output by round(internal torque *256/(reference_byte*320)), clamps to 255. 43F RX byte3 is converted inversely by round(raw*reference_byte*320/256) and capped at 32767 (CEC20..CEC54). Thus at 350 Nm reference the implied scale is 1.3671875 Nm/count; 0xFF is special, not an ordinary torque request. In the capture 340 non-FF samples, 11 episodes, values 48..200, implying 65.625..273.4375 Nm.
440 RX byte0 is stored directly and shifted left six (CED08..CED14). With the same torque internal units this implies 2 Nm/count. The consumption path at D48E8/D4914 uses the value in a minimum selection (864BC); this supports a separate torque ceiling rather than a direct ignition angle. Capture contains 53 non-FF samples in two episodes, raw 26..52, implied 52..104 Nm. 0xFF special.
D47EC..D4818 tests request sentinels and internal mode state before activating intervention. D4858/D4884 and D48E8/D4914 use minimum of request and calibration-dependent limit (864BC). Exact modes, timeouts and complete intervention policy remain unresolved. Do not treat a non-FF byte as unconditional permission to retard ignition or cut torque.
Capture nearest-time comparison with 260 byte1 (within observed session): median absolute request versus reported actual torque difference ~30.08 Nm for 43F and ~29.27 Nm for 440. Not exact tracking; timing, indicated vs other torque definitions, mode state and transient dynamics remain to be investigated.

## Receive fields confirmed in ROM
43F byte0 bits 0..2 gear, bit3 stored separately, bits4 and5 stored separately, bits6..7 stored as two-bit field (CEB04..CEB70). Byte1 low nibble selector, bits4..5 and6..7 separate fields (CEB74..CEB8C). Byte4 stored and tested for FF (CEC58..CEC74). Bytes5..6 LE /4 shaft RPM, FFFF invalid flag (CEC78..CECAC). Byte7 is converted through same reference scale (CEC B0..CECE8), though always zero in captured car. 440 bytes5..6 LE /4 shaft RPM (CED8C..CEDA4), byte2 stored, byte3 bit fields decoded, byte4 accepted only 23..170 else FF. All observed 440 byte4 values FF. 34086 nearest shaft pairs within 50ms, median difference 1 RPM. Capture gear and selector counts reproduced by validator.
316 byte0 bits4..5 come from state logic at CD790..CD7E4. Do not equate to a single acknowledgement bit: nearest captured 316 states during 43F requests are 0 (323) and 3 (17); during 440 requests all 53 are state3, which also occurs when no request. State machine still needs tracing.

## Important ROM/capture format difference
The supplied 2012auto20.bin serializer CDEE0 writes zero to byte7 (CE0B0..CE0B4); the live 260 has a checksum/counter in that byte. The dispatcher passes eight bytes directly to driver 98040, whose direct-copy path 9835C..983CC copies bytes unchanged. This is evidence of a format discrepancy, not proof of the cause: a different ECU calibration/software version, gateway processing, or an untraced alternate path is possible. Do not silently apply this ROM's TX payload structure to the captured vehicle. Verify actual vehicle year, ECU ID and TCM ID when available. Capture checksum matches the live format, not necessarily the supplied ROM's format.

## Next gate
Finish cross-references from TCM RX state to torque arbitration and actual torque reporting, verify response timeouts, identify exact captured ECU software and routing of both configured CAN controllers. Build read-only decoder and offline replay fixtures before bench-only experimental transmit implementation. No experimental road tests or physical writes authorized by this analysis.

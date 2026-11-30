# CAN protocol research

## Directly inspected upstream sources
- https://github.com/rusefi/rusefi/blob/master/firmware/controllers/can/can_dash.cpp — Genesis dashboard code sends 0x316 and 0x329 at 50 ms.
- https://github.com/rusefi/rusefi/blob/master/firmware/config/engines/hyundai.cpp — commonGenesisCoupe embeds a 100 Hz Lua script sending 0x316, 0x329, 0x260, 0x2A0, 0x545, 0x382, 0xA0, 0xA1, 0x18F, 0x608, mostly fixed payloads. Inspect actual enabled configuration to avoid duplicate senders. Existing code is not proof of factory message layout, ownership or timing.
- https://github.com/commaai/opendbc/blob/master/opendbc/dbc/hyundai_santafe_2007.dbc
- https://github.com/commaai/opendbc/blob/master/opendbc/dbc/hyundai_i30_2014.dbc
- https://github.com/commaai/opendbc/blob/master/opendbc/dbc/hyundai_2015_ccan.dbc
- https://github.com/OpenGK-org/opengk-simk/tree/master/DBC — SIMK4x related-platform database.
- https://github.com/rusefi/rusefi/blob/master/firmware/config/boards/hellen/hellen154hyundai_f7/connectors/main.yaml — Hellen K77 CAN-H, K78 CAN-L.

## Candidate frames, NOT verified BK1 automatic protocol

| Hex ID | Candidate function | Evidence |
|---|---|---|
| 316 | Engine speed and torque/status | Existing rusEFI + related DBCs; differing RPM scaling/byte order |
| 329 | Coolant, throttle, configuration | Existing rusEFI + related DBCs; differing formats |
| 260 | Normalized min/actual/target/max torque | Santa Fe 2007 and 2015 DBCs; current Lua fixed payload |
| 545 | Engine status / other data | Related DBCs + existing Lua |
| 2A0 | Engine data | OpenGK + existing Lua |
| 43F | Gear/selector/input speed | 2007 Santa Fe DBC; OpenGK names TCM frame |
| 440 | TCM data | 2014 i30 DBC |
| 112 | Torque limit, spark retard, fuel cut, gear | 2015 DBC only |
| 113 | Target gear/shift phase/gradient | 2015 DBC only |
| 153 | ESC torque intervention | Related DBCs |

Priority: find RX/TX descriptors, actual payload lengths, endianness, scaling, periodic scheduling, integrity fields, timeout behavior, torque reference, shift request and acknowledgement. Do not apply newer Hyundai definitions directly to BK1.

## Validation requirements
1. Establish ROM memory mapping and identify actual CAN driver/register access; use calibration cross-references to locate torque computation.
2. For each claimed signal record ROM offset/function, observed encoding, confidence, and independent evidence.
3. Acquire passive captures with factory ECU and TCM, synchronized with diagnostic RPM, gear, TPS, torque and shift data. Verify bus wiring and bitrate on the specific car.
4. Retain OEM TCM, starter/range interlocks and ESC. Do not suppress faults or fabricate torque/acknowledgements. Design timeout and invalid-data handling before enabling torque intervention.
5. Replay offline; verify checksums, counters, scheduling and no duplicate CAN IDs. Test hardware on isolated bench/HIL before controlled vehicle validation. No live ECU flashing or CAN injection authorized by this research.

No BK1-specific complete CAN database or verified torque request decoding has been produced yet.

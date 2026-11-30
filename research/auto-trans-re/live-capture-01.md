# BK1 automatic — first live capture findings

## Provenance and limitations
Owner-provided passive ELM327 capture, classic PCAP big endian, linktype 227, SHA-256 98c848efcb4aba92840c749dfcc74a75fcb42857666dd9f0269bbb44803b9b39. Raw capture not redistributed. Exact vehicle VIN/model year and ECU/TCM calibration IDs not independently established. Expected BK1 2.0T five-speed automatic based on project context and observed gears. Host arrival timestamps, not hardware CAN timestamps. ELM327 clone at 500000 serial baud; ATCSM1 unsupported, actual silent operation not independently verified. Prior console showed malformed frames discarded. No physical ECU writes or CAN injection performed.

## Capture integrity
472416 records; 972.730575 s elapsed; 15076415 bytes; 23 IDs, no backward timestamps, incomplete packet or DLC-length mismatch. 465596 eight-byte frames, 6819 two-byte, one one-byte. Structural validity does not exclude corrupted but plausible frames. IDs with only 1–4 observations (30F,311,32D,438,445,540) are suspect, not proven real. Observed median host interval ~25 ms for primary engine and TCM IDs; do not infer exact OEM TX period from host timestamps. No 430,652,350,690 observed; absence does not establish they are unnecessary.

| ID hex | Count |
|---|---:|
|0A0|35197|
|0A1|35196|
|153|48637|
|18F|35194|
|1F0|16215|
|1F1|16220|
|260|35200|
|2A0|35199|
|30F|1|
|311|1|
|316|35199|
|329|35196|
|32D|1|
|370|34088|
|438|1|
|43F|34086|
|440|34088|
|445|4|
|540|2|
|545|35196|
|5A0|339|
|5A1|339|
|5F0|6817|

## ROM cross-check
Re-read owner-supplied 2012auto20.bin SHA-256 da09aa04099c2c617da330e6231d4775a8381b3e7dfa31807e7864b6cb86dbd6, reproduced mailbox extractor from root 0x174640. Controller 0 RX 6A0,153,430,43F,7E0,7DF; TX 6A1..6A4,545,329,316,2A0,7E8,260. Controller 1 RX 440,652,370,350,690 and two 7FF placeholders; TX 18F,0A0,0A1 and six 7FF placeholders. Both sets of configured IDs appear in single OBD capture; this does not prove both physical buses accessible independently or determine gateway routing.

## Signal candidates (zero-based bytes)
- 316 bytes 2–3 LE /4 RPM (0–6112); byte 6 km/h (0–109); bytes 1 and 4 normalized torque candidates, byte 5 friction candidate. 
- 329 byte 1 *0.75-48 deg C (81–95.25); byte 5 *0.4694836-15.0234742 throttle candidate; byte 6 *0.390625 pedal % (0–99.21875). Byte 7 always 0x14 consistent with 2.0 L under candidate definition. Mux byte 0 values 0C,40,E3,86,80.
- 43F byte 0 low 3 bits gear: 0 no forward gear, 1..5 forward, 7 reverse; counts 13915,3492,3276,3487,1650,6556,1710 respectively. Byte 1 selector candidates confirmed by sequence: 40 P,47 R,46 N,45 D,48 manual. Byte 0 bit 3 shift-active candidate; bits 6/7 lockup candidates unconfirmed. Bytes 5–6 LE /4 input shaft RPM candidate (0–5874), also in 440 bytes 5–6; nearest-time absolute difference median 1 RPM, p99 17 RPM. 440 byte 2 speed agrees with nearest 316 byte 6 within 1 km/h at p99.
- 43F byte 3 normally FF, non-FF in 340 frames over 11 contiguous episodes (raw 48–200). 440 byte 0 normally FF, non-FF in 53 nearest-aligned 43F samples over 2 episodes (raw 26–52). All aligned samples coincided with 43F byte 0 bit 3 set. Candidate torque intervention fields; scaling/semantics and response/acknowledgement unknown.
- 260 byte 1 normalized actual torque candidate (*0.390625%), byte 0 minimum, byte 2 target, byte 5 maximum (related Hyundai DBC candidates). Byte 6 candidate ignition timing *0.375-35.625 degrees. Example 43F request episode relative time 363.49–364.28 s: decoded median timing before 22.125, during -0.5625, after 21 degrees; second episode 446.66–447.73 s: before 14.625, during 1.5, after 10.125. Correlation, not proof of causal handshake. 
- 260 byte 7 bits 4–5 modulo-4 rolling counter: 34930 of 35199 adjacent transitions increment by one (99.24%); delta 2:190; delta 3:67; delta 0:12. Lower bound on anomalous transitions, not an absolute frame-loss measurement; multiples of four can be invisible and duplicates/reset possible. Low nibble checksum candidate not solved. Simple tested nibble sums and byte sums do not match all frames.
- 153 nearly constant: 48636/48637 frames byte 3 FF and byte 5 FF; no ESC intervention established.

## Next steps
Reproduce parser with strict lengths; solve 260 checksum and exact semantics via ROM; establish message periods independent of host timestamps; derive torque normalization and TCM request/acknowledgement logic; resolve controller routing and missing 430/652/350/690; bench validate with factory TCM or appropriate simulator, including startup, fail-safe timeouts and torque model. No road testing experimental control firmware until bench validation and safety review. Capture is sufficient for continued offline research, not proof of complete protocol.

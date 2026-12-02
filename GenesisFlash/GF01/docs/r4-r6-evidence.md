# Physical evidence and revision history

| Revision | Flash used | Static SRAM | Application SHA-256 |
|---|---:|---:|---|
| R4 | not remeasured | not remeasured | d665430d0b64f4184ddad77fc3a0cbc8372a8e8f1353cc44ea6aaaebb30a4906 |
| R5 | 5782 | 427 | 1036893ab5560d25aeab374a8dd8553eb93e6acf671353535dee036fc5f29d9b |
| R6 | 8050 | 447 | c5d492bd7f1537242337eea3feb12d858f2327638053a0c51185e3b06827692d |

HXC6 earlier retrieved a checksum-valid calibration but had unreliable transmission/arbitration; HXCB later stopped on a transmission fault after a reported 9000-byte acquisition. Do not characterize either as reliable.

R4: 121 packets plus EOT ACK; paced 1 ms per byte at 460800 matched full application SHA. Unpaced readback UART errors; SPI reads all zero and health gate failed. Local controller reset did not repair SPI. Independent watchdog entry (kind 6 ticket, kind 8 ACK, FTDI 19200, fresh HW46 identity) physically succeeded.

R5: restored HXCB GPIO/SPI setup, explicit config and CNF1 pattern checks, 64-byte interrupt RX ring (63 usable), 115200 default baud. Both unpaced complete readbacks matched, diagnostics (8,0,1,0,10622111,0,0,0,0,0,0), registers 01 80 80 00 00 00 00 00 00 00 00 00 00 00 00 00. State VERIFIED_APPLICATION_BENCH_PENDING. Historical log r5-session-20261202_034504. Qualification expected empty bus but vehicle was attached. Sample returned standard CAN ID 0x316, DLC 8, status 1, restored true, zero errors (payload omitted). Live sampling passed 515 iterations and failed at index 515 with status 2, restored true, hardware_overflows 2, software_overflows 0, SPI errors 0. Repeated latched overflow may have been counted twice. UART test initially omitted identity; host refused before sampling; corrected handshake.

R6: fixed reply filter, explicit internal loopback and restricted read-only CCP, one-shot TX, reply ID/counter checking, bounded timeout, abort and restoration. Retry only for controller-reported lost arbitration under specific flags; physical behavior not yet tested. Duplicate latched overflow count corrected. Offline 10k simulated loopbacks, 10k simulated external replies, 100k framing iterations, injected failures, 100 simulated resets, 1000 simulated qualification loopbacks, two simulated calibration reads. No physical conclusion follows from mock. Packet hash 887077bbe46909182cbd57b599ca498ad56d7ef946155910a841f6cacba0c61d. 121 ACK and EOT ACK, two matching readbacks. Log r6-session-20261202_035639.

Initial physical R6 diagnostics (8,0,1,0,10610585,0,0,0,0,0,0); registers 01 80 80 00 00 00 00 00 00 00 00 00 00 00 00 00. State VERIFIED_APPLICATION_BENCH_PENDING. Qualification failed at qualification.py:121 require(sample["status"]==0 and sample["restored"],"isolated sample was not empty/restored"). Latest actual diagnostics (8,0,1,0,91186115,0,0,0,0,0,0); registers 01 80 80 00 00 03 ac 00 00 00 00 00 00 00 66 60. Config mode restored, no fault counters. OBD isolation during R6 test unknown; do not assert cause until sample printed and isolation confirmed. No R6 loopback/live read results. Failure reporting omitted sample; fix host test separately.

## GF01 protocol
Wire delimiter 7e, escape 7d XOR 20, version byte 1, command byte, little-endian 32-bit sequence, payload length up to 32, CRC16-CCITT initial ffff. R5 identity GF01 04 and caps (4,32,1023,115200); R6 GF01 06 and caps (6,32,4095,115200). Commands 1 identity, 2 health, 3 passive sample, 4 capabilities, 5 diagnostics, 6 ticket, 7 controller reset, 8 watchdog reset, 9 fixed registers, 10 application readback (30-byte offsets), 11 timing echo, 12 guarded boot handoff, 13 internal CCP loopback, 14 restricted read-only CCP. No generic write/erase.
Diagnostics tuple: reset flags, requested reset, passive_ok, fault, elapsed ticks, controller resets, UART errors, parser errors, hardware overflow, software overflow, SPI errors. Registers: success, CANSTAT, CANCTRL, 1c,1d,CNF3,CNF2,CNF1,CANINTE,CANINTF,EFLG,TXB0CTRL,TXB1CTRL,TXB2CTRL,RXB0CTRL,RXB1CTRL. Sample status 0 empty, 1 frame, 2 fault; restored indicates config return. Confirm exact source before using.

# Phase 09 — fixed-rate passive sampling and host v2 reference

## Design

The next audit candidate uses 460800 baud (UBRR0=0, normal speed, assumed 7.3728 MHz clock), already exercised by legacy HXCB, not yet measured on GF01. No baud switching. A bounded sample request (kind 3, zero payload) checks configuration mode, writes and reads back fixed timing and receive-control registers, requests only listen-only mode, and verifies CANSTAT before polling. Returns to configuration mode and verifies restoration, or latches a fault. The sample stops after the first received batch, 5000 Timer1 ticks (nominal 5.43 ms), or 128 polls, whichever occurs first; mode changes have separate bounded waits. No normal-mode request, RTS, TX buffer writes, or ECU commands are present in this source.

CNF1/2/3 = 00/ac/03, matching prior working 500 kbit/s setup with assumed 16 MHz oscillator; 16 TQ, 75% sample point. Controller reference: Microchip MCP2515 DS20001801K, section 10.3, https://ww1.microchip.com/downloads/en/DeviceDoc/MCP2515-Family-Data-Sheet-DS20001801K.pdf. Listen-only receives even frames that would otherwise fail filters, so this is not a complete bus trace or proof of frame validity.

Identity reply now identifies revision 2. Sample response kind 0x83 has 30 bytes: status (0 no sample, 1 sampled, 2 fault), configuration restoration flag, observed batch count, first frame flags, LE 32-bit ID, DLC, data length, eight data/padding bytes, LE cumulative hardware overflow, software overflow, SPI error counters (four bytes each). Additional frames and residual frames are not exported; host always marks complete_capture=False. No sample data is accepted on a fault. If SPI fails, mode restoration may be unconfirmable; the only requested modes remain configuration and listen-only. Host uses one outstanding request, requires identity before sampling, and rejects bad status, counts, identifiers, lengths, padding and counters. This is a Python offline reference, not a hardware USB implementation.

## Actual tests

Desktop AVR-GCC 16.1.0 build via build_config_audit.ps1:
- .text 3482, .data 6, .bss 297: 3488 bytes application flash and 303 bytes static SRAM.
- No unresolved symbols, within guard limits.
- Inert deployment status: NOT_FOR_FLASH ELF and map only. There is no adapter package.
- First expanded build used 3514 flash bytes; final build includes late-poll fault correction.

Desktop Python host tests:
- PASS: 100000 fragmented round trips and malformed-frame recoveries
- PASS: escaped maximum payload, truncation and bounded overflow
- PASS: identity/status, stale reply, invalid identity, timeout, sequence exhaustion
- PASS: sample, timeout, fault latch, invalid sample status/frame/counters

Native Linux mock test:
```sh
gcc -std=c99 -Wall -Wextra -Werror -pedantic -fsanitize=address,undefined -no-pie -Icore tests/test_listen_sample.c -o /tmp/gf01-sample-test
/tmp/gf01-sample-test
```
PASS: sample, residual drain, timeout, mode readback faults, stale buffer, overflow, receive/SPI fault, timer rollover, no normal-mode request.

This harness checks mode orchestration using mocked SPI and receive functions; not physical hardware. Review caught a late-poll failure that could retain a prior empty-sample result. Fixed before deployment and covered by regression. Verified Git blobs match native-tested header 0dbed0c5f2e7ea23c2006de723954404792e4a0d and test ce903489b0cfe82ff532b7d7412e393a7112c4f8.

## Remaining requirements

460800 baud reduces UART time per byte but gives only 160 nominal CPU cycles per byte at the assumed MCU clock. Physical timing and overrun stress tests remain necessary. This synchronous sample command assumes stop-and-wait host operation, not concurrent streaming. No complete capture, bus transmission, firmware deployment, live ECU reading, or programming has been tested or enabled in this milestone. Next qualify startup/watchdog behavior and actual timing on a controlled adapter setup, and keep active diagnostic and programming qualification separate. No ECU or adapter changes performed.

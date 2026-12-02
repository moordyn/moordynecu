# Phase 08 — host reference codec and build guards

## Actual implementation

host/host_codec.py is a Python reference for the existing v1 wire envelope and configuration-only identity/status commands. No hardware access or generic command transmission. The codec handles escaped delimiters, CRC16, bounded input, partial chunks and invalid lengths. Session correlation rejects stale, duplicate or unexpected replies and requires a fresh session object after a fault; it never automatically replays a request. This does not establish a device-side fresh-session handshake across reset; that remains a requirement for future operational commands. A production C# port is planned but not implemented.

## Observed desktop tests

Ran python host_codec.py on the Windows development desktop:

- PASS: 100000 fragmented round trips and malformed-frame recoveries
- PASS: escaped maximum payload, truncation and bounded overflow
- PASS: identity/status, stale reply, invalid identity, timeout, sequence exhaustion

The test uses Python reference encoder and decoder, not an AVR executing the parser; the malformed test mutates the version byte. Cross-language wire interoperability and hardware latency remain unverified. Source commit 6688cf179ae85d8e135e68e8841f897ca3a118e6.

The machine has .NET runtimes but dotnet --list-sdks returned no SDK entries. Do not claim the production C# host has been built. Python remains an offline test reference.

## Build audit

build_config_audit.ps1 rebuilt the existing configuration-only main and SPI module with AVR-GCC 16.1.0, checked unresolved symbols and imposed an application code/data ceiling of 0x3bfe and a conservative 512-byte static SRAM ceiling. The budget is a design guard, not a stack proof.

Observed output: PASS: config-only audit ELF; flash=2546 static SRAM=303; no unresolved symbols.

Produces an audit ELF and map, not an installable package. No hardware was opened. The phase 07 comment referring to receive polling is forward-looking; the current main has no receive polling.

## Stability/performance constraint

Microchip MCP2515 family datasheet DS20001801K, section 10.3, p.59: https://ww1.microchip.com/downloads/en/DeviceDoc/MCP2515-Family-Data-Sheet-DS20001801K.pdf

Listen-only is silent but can receive valid and invalid messages regardless of masks/filters. A 230400-baud 8N1 UART carries at most 23040 raw bytes/s before protocol overhead; a loaded 500 kbps CAN bus may outrun it. Do not rely on listen-only hardware filtering or assert lossless full-bus capture. Qualification must measure frame rate, queue occupancy, overflow and UART starvation; distinguish sampled capture from complete capture. Preserve raw loss counters and reject incomplete data.

Next: integrate and validate passive receive startup and timing, cross-language protocol tests, startup/watchdog and memory audit, then controlled hardware qualification. No new firmware installed; no vehicle operations or programming path.

# Phase 07 — fixed-rate UART and configuration-only application

## Source and scope

core/passive_main.c, commit f4ae7a8fb6dea4a929126e63ababf6759d1b2c6a. Integrates the framing parser, UART register binding, timer-based incomplete-frame timeout, local SPI startup/configuration check, and identification/status replies. Controller remains in configuration mode; CAN listen-only and transmit are not enabled. No host-controlled SPI access. The receive core is included for shared state/layout, but no receive polling is called by main. This is an engineering audit executable, not a functional CAN bridge.

230400 baud is a design choice (UBRR0=1, normal speed, inferred 7.3728 MHz clock). It has not been validated on this board. UART errors and malformed frames are counted, and partial parser state is discarded. Single outstanding request/reply is required; premature requests while a reply is pending are counted and ignored. Replies use a bounded buffer and transmit one byte per main-loop iteration when UART is ready. No dynamic allocation. Timer1 prescale eight gives an inferred 32.55 ms inter-byte timeout. No claim of sustained UART/CAN concurrency yet.

The first compilation failed because directly including avr_spi.c collided with avr-libc register macros. Separately compiling avr_spi.c and declaring its interface resolved that conflict.

## Actual AVR-GCC 16.1.0 build, Windows desktop

From core directory:

```powershell
avr-gcc -mmcu=atmega162 -std=c99 -Os -Wall -Wextra -Werror -fstack-usage passive_main.c avr_spi.c -o GF01_CONFIG_AUDIT_NOT_FOR_FLASH.elf -Wl,-Map,GF01_CONFIG_AUDIT.map
avr-size -A GF01_CONFIG_AUDIT_NOT_FOR_FLASH.elf
avr-nm -u GF01_CONFIG_AUDIT_NOT_FOR_FLASH.elf
```

Observed .text 2540, .data 6, .bss 297 bytes. Static SRAM 303 bytes, leaving 721 bytes of the nominal 1024 for stack and other runtime needs. Compiler stack-usage entries: main 17, answer 51, receive take 59, rx_poll 13, snapshot 16, SPI exchange 2 bytes. Individual entries are not a complete call-chain/interrupt stack bound; no stack watermark measurement. No unresolved symbols. UART timing, watchdog startup behavior, hardware wiring and physical controller response remain unverified.

## Stability and optimization policy

Combine future changes into coherent qualification milestones instead of deploying each component separately. Keep HXCB fallback and immutable backups. Do not ship the config audit ELF. Before a hardware candidate, review all runtime startup, clock, watchdog, memory, framing and fault paths, measure realistic timing budgets, validate host response correlation and test malformed/partial input, stale sessions, overrun, reset, and timeout using deterministic fault injection. Independent bus observations are necessary to distinguish controller transmission/reception from software bookkeeping. Prefer measured throughput improvements and bounded queues; do not mask data loss or claim loopback proves physical reliability.

No physical adapter or ECU operation performed. Remaining work: actual passive CAN binding, host protocol integration, independent transport validation, supported programming/recovery research. No programming path enabled.

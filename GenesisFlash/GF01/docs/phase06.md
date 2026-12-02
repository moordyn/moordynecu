# Phase 06 — Windows AVR toolchain and link audit

## Environment

Installed ZakKemble.avr-gcc 16.1.0 using WinGet on the development desktop. Installer hash verification succeeded. GNU Binutils 2.46.1. Added the package bin directory to the user PATH; the reproducible build script can also locate it independently of inherited PATH. A separate ATmega162 compile/link/objcopy smoke test succeeded.

## Full module link

Fetched framing.c, rx_core.c, avr_spi.c and lifecycle.c from the repository main branch. Compiled with AVR-GCC 16.1.0, -mmcu=atmega162 -std=c99 -Os -ffreestanding -Wall -Wextra -Werror. Linked with the standard AVR runtime and an inert infinite-loop main, explicitly retaining the module sections. This is a link audit only, not operational firmware.

Run from the GF01 folder:
```powershell
powershell -NoProfile -File .\build_link_audit.ps1
```
If execution policy prevents running a locally trusted script, use a process-scoped policy override in accordance with the machine's policy. Script commit: 1692a5d505276d5318dc61cb370a4d93e1fe3161.

Observed output:
- ELF format elf32-avr, architecture avr:5, start address 0x00000000.
- .text 2428 bytes; .data 0 bytes. Inert main allocates no application state; this does NOT measure integrated SRAM use.
- No unresolved symbols.
- gf_feed, rx_poll, gf_spi_exchange, gf_submit retained.
- Linker map generated.
- PASS: all four modules retained and linked; no unresolved symbols; inert ELF only.

Source blobs used: framing 7edd51e3458939cf99e11c0bf8f2ce430490a546; RX 40e8ecb20279074c636f1aa5a3bafe14daacc0ff; SPI ce9b23899cbf3100144362c746ba2119b5bce169; lifecycle 051d4836a8cf76d87c5deb8fb4986e58b11a46f7.

Local files under C:\Users\Public\gf01_toolchain\build-link-audit. No operational firmware or installation package generated. No adapter or vehicle operations.

## Next

Fixed-rate UART binding, passive controller configuration, framed passive command integration, SRAM/stack accounting and memory layout audit. Hardware qualification and supported ECU programming/recovery remain separate unverified gates. The linker availability blocker is resolved, not the full transport problem.

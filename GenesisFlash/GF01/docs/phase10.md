# Phase 10 — startup and application boundary audit

## Verified against the existing desktop lab

The 16,384-byte HW46 reference SHA-256 matches the existing record (74dd842393635f4e0e582eb5e673ebbeeec66c7980413c9773c53d13d9c5e1c9). Its original application CRC passes the legacy local validation. The prior build script reserves 0x3c00–0x3fff for the bootloader and the preceding two bytes for the application CRC. These are reference-derived boundaries, not independent proof of the installed device's boot configuration. No proprietary reference bytes are published.

## Startup correction

Moved watchdog disable from main to an early .init3 fall-through assembly fragment. AVR disassembly on the desktop confirms reset vector at 0, zero-register/SREG setup at 0x70, stack at 0x04ff, early watchdog instructions at 0x7c–0x87, data copy at 0x88, and BSS clear at 0x9e. The two timed watchdog writes are adjacent. No function call or return in the early fragment. This reduces startup risk but does not establish actual fuse/watchdog behavior or bootloader recovery on hardware.

## Actual build and audit

AVR-GCC 16.1.0 desktop build passed with no unresolved symbols. .text 3478 bytes, .data 6, .bss 297; flash 3484, static SRAM 303. Application load end (exclusive) 0x0d9c. Remaining nominal SRAM 721 bytes, not a measured stack margin. Stack usage report lists main 64, answer 51, take 59 bytes individually. No cumulative worst-case stack proof.

audit_layout.py reads an ELF without producing an installation image. Validates ELF identity, machine and entry, SRAM section layout, application load segment bounds and known startup instruction sequence. A changed toolchain/startup layout intentionally requires review. Actual desktop execution passed the current ELF and original reference checks. Three in-memory negative tests rejected invalid ELF magic, a load segment moved past the application boundary, and a changed early startup instruction.

Observed ELF SHA-256: 4a298d581003d5424006650398679704f0afc17b74d2702d2cb5120bd73e28a0. This is the local audit ELF, not a reproducible binary hash guarantee for arbitrary build paths.

Source commits: early startup d9dff7422470d79e00f426dce6bae33d86a81231; layout checker 5e43252ffab6619151f1516f586c7baabf69750e.

## Qualification gates

No adapter firmware package generated; no adapter or ECU accessed. Actual bootloader compatibility, installed fuse state, rollback/re-entry, fixed UART timing and passive CAN behavior still require controlled hardware qualification. Preserve known-good recovery materials. A running vehicle is not an appropriate target for firmware deployment. Active diagnostics and ECU programming remain disabled. Phase 10 is a static audit, not hardware or packaging sign-off.

# GF01 R6 engineering handoff — 2026-12-02

## Objective and current status
Reliable adapter transport, original ECU backup, offline tuning/checksum correction, and verified calibration-only programming/restoration. The target in the existing GF01 README is a 2012 BK1 2.0T automatic SIM2K-141; independently verify target identity. Do not assume this is the owner's separate standalone/manual build.
R6 is installed and application readbacks match. Physical qualification stopped on the inherited empty-bus assertion. Internal loopback and live R6 CCP transactions remain untested. No ECU programming or full live ROM read has been established. Do not reflash simply to fix a host test. No ECU writes without explicit authorization, verified compatible access, stable power, safe stationary conditions and proven recovery.

## Hardware
HW46 HEX-V2 clone, FTDI VID 0403 PID FA24, ATmega162 (16 KiB flash, 1 KiB SRAM, 512 B EEPROM). Application 0x0000–0x3BFF, bootloader 0x3C00 onward. Inferred clock 7.3728 MHz; MCP2515 presumed 16 MHz. Verified HXCB initialization disassembly 0x256–0x270: PD5 and PD4 high/output, PB3 low/output, PB6 MISO input, PB4/PB5/PB7 outputs, SPCR 0x50, SPSR 1. SPI mode 0, double speed. Preserve those settings. The exact board schematic is unverified.

## Local development inventory
All paths relative to C:\Users\Public on the development Windows PC unless noted. Laptop receives packages over SSH/SCP; desktop tools do not directly access attached adapter. Local addresses, credentials and device-specific data excluded from public documentation.
- gf01_r6_dev: passive_main.c, avr_spi.c, rx_core.c, listen_sample.h, ccp_transport.h, framing.c, maintenance.h, host_codec.py, update_protocol.py, qualification.py, test_ccp_transport.c, read_calibration.py, build_config_audit.ps1, audit_layout.py, release_preflight.py, R6_READ_TRANSPORT.md.
- gf01_r5_dev and gf01_toolchain: earlier C revisions. Do not overwrite.
- GF01_R4_Bench: original reference and two EEPROM backups, bench-candidate, rollback, validate.py, install_bench.py, verify_rollback_model.py. rollback/flash_lab.py is the legacy updater.
- GF01_R5_Bench: R5 package, install_r5.py, test_install_r5.py, R5_STABILITY.md, historical logs.
- GF01_R6_Bench: R6 package, install_r6.py, test_install_r6.py, qualify_r6.py, manifest.json, mock_qualification.json, read_calibration.py and verify_original_backup.py. ZIP adjacent.
- hxc1_lab, hxc1_spi_lab, hxc2_lab through hxc6_lab, hxc6_deploy, hxc7_stage, hxc8_stage, hxc9_bench_stage, hxca_bench_stage, hxcb_bench_stage: historical implementations, mainly AVR assembly; inspect files and actual binary sizes before comparing.
- hxcb_bench_stage/hxcb.application.bin: known working GPIO reference.
- genesis_ecu_lab: existing ECU research and host/tuning software; see ECU roadmap.
- AVR-GCC 16.1.0 Windows package installed through ZakKemble.avr-gcc under LOCALAPPDATA Microsoft WinGet Packages; VS Build Tools 18 with vcvars64.bat; Python, PyUSB/libusb-package.

## Architecture audit priorities
Compare HXC and GF01 actual flash and stack measurements, not feature counts alone. R6 build uses -Os, no explicit LTO. R6 8050 flash bytes and 447 static SRAM; .data 54, .bss 390, .noinit 3. Stack estimates main 84, answer 51, USART ISR 12 bytes are individual frame estimates, not total worst case. Assess nested stack and interrupts, queue sizing, escaped reply buffer, moving constants to PROGMEM, repeated filter writes and config/normal mode changes, CRC, UART throughput. Retain verified interrupt RX and GPIO. Prefer host-side ECU logic; assembly only where measured useful. Review mock fidelity against real MCP2515 datasheet, arbitration flags and retry semantics; mock does not establish physical correctness. Test current build before redesign. No blind repeat of 100-reset suites while a basic transaction is unverified.

## Repository hygiene
This is a public repository. Publish original source and sanitized research, never proprietary vendor/ECU binaries, raw vehicle logs, EEPROM dumps, VINs, private addresses, credentials. Current local R5/R6 source/package contents are not automatically synchronized by this documentation update. Existing phase documents describe earlier implementation and must be read as historical records.

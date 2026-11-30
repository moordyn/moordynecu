# Open JP6 — independent Q-PRO+ firmware research

Goal: create fully independent, reproducibly buildable, open-source firmware and host software for the user-owned Alientech JP6 programmer, specifically for the BK1 Hyundai Genesis Coupe 2.0T SIM2K-141 ECU. The initial release is a dedicated Genesis Coupe reader, followed by calibration writing and recovery. Generic adapters, other ECU families, J2534, and standalone touchscreen features are out of scope until the Genesis Coupe workflow is proven. Retaining vendor firmware or proprietary protocol files as runtime dependencies is not the goal. Related work: [automatic transmission research](../auto-trans-re/).

## Evidence

- PCB silkscreen ALIENTECH JP6_03; LPC2478FBD208 ARM7 MCU; external SDRAM and NAND.
- USB VID:PID 0471:114A, vendor-defined HID, 64-byte interrupt reports, endpoints 01/81.
- Python HID open succeeded. Original console capture: 61 requests, 61 responses, 1,191 incoming reports; all packet checksums validated.
- Host framing: 10 channel length_be16 payload checksum8, padded to 64 bytes. Response: 30 length_be16 payload checksum8, followed by report padding. Checksum is additive modulo 256.
- Stored-file transfer verified, but it is NOT a programmer firmware dump or a raw SIM2K-141 read. Raw CAN access is not established.
- NXP documents two CAN controllers, UART0 ISP and JTAG. Actual transceiver population, pin routing and debug header functions require electrical verification.
- The supplied console is not a demonstrated SIM2K-141 programming implementation. Device firmware replacement is a separate effort.

## Read-first engineering sequence

0. Prioritize USB-only installation research: analyze the legitimate manager update image and captured update traffic offline (see [USB update notes](usb-update.md)). Establish image layout, supported installation path and recovery before any replacement. If a documented USB-only route is not available, report that limitation rather than assuming it works.
1. Identify transceiver part numbers and connector routing; map UART0 TX/RX, reset, ISP strap P2.10, ground, reference voltage and JTAG signals by unpowered continuity. Do not assume unpopulated header pinouts.
2. Query the documented bootloader/debug identification without erase or unlock operations. If access is permitted, preserve and independently verify original internal flash. Determine whether external NAND contains essential state before considering permanent changes. If read protection prevents backup or RAM execution, stop; do not erase to gain access.
3. If documented access permits, run a small volatile RAM-only diagnostic application; reset should return to original firmware. Start with UART heartbeat, then CAN receive in listen-only mode. Confirm clock and pin mux first. No vehicle attached during development.
4. Add USB transport and offline/isolated-bench ISO-TP testing. Keep ECU-specific programming logic on the host initially.
5. Research the SIM2K-141 read protocol; validate on a spare bench ECU with stable power, obtain two matching 2 MiB images and compare calibration identifiers against the reference ROM.
6. Only later implement calibration writing, checksum verification, recovery and safe rejection of mismatched hardware. No ECU writes or permanent programmer changes without explicit approval.

## References

- [NXP LPC2478 datasheet](https://www.nxp.com/docs/en/data-sheet/LPC2478.pdf)
- [NXP LPC24xx user manual](https://www.nxp.com/docs/en/user-guide/UM10237.pdf)
- [SIM2K-141 full flash read / calibration write capability](https://ecutools.eu/publications/md-flasher-license-91-25052022/)

This public repository intentionally excludes raw USB captures, private identifiers, original console software, extracted vendor files, tune files and flash images. No hardware operations have been performed as part of this documentation commit.

## Open development requirements

- Write original firmware and host code using documented MCU interfaces and appropriately licensed dependencies; do not redistribute vendor executables, update images or vehicle dumps.
- Publish board revision compatibility, verified pin mappings, startup/linker layout, build instructions, firmware image checks and installation/recovery instructions as evidence becomes available.
- Implement only the CAN and USB transport needed by the Genesis Coupe workflow: CAN receive/listen-only first, followed by isolated-bench transport tests. Avoid unnecessary general-purpose abstractions; future expansion is optional. No claimed arbitrary-code USB execution until demonstrated.
- Preserve original application/bootloader or obtain a verified recovery procedure before replacing firmware. Do not defeat read protection or authentication. No permanent hardware or ECU writes without explicit approval.
- Publish source and reproducible tests before offering any installable binary. Select a software license after reviewing dependency compatibility.

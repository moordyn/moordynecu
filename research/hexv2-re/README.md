# HEX-V2 / ATmega162 — independent interface research

## Goal

Investigate an owner-supplied ATmega162-based HEX-V2-style adapter as a low-cost USB CAN/K-line transport for the BK1 Genesis Coupe SIM2K-141 ECU and automatic TCU research. Prefer existing USB access and independent host software. Custom adapter firmware is a separate milestone and is not yet demonstrated.

Related: [Q-PRO+ research](../qpro-re/) and [automatic transmission research](../auto-trans-re/).

## Observed hardware

- ATmega162-16U-TH (U2); 16 KiB flash, 1 KiB SRAM.
- FT232RQ USB interface (U4), device revision 0x0600.
- MCP2515 CAN controller (U6).
- IC5 marked VEH1057; likely CAN transceiver, exact identity not confirmed.
- Six unpopulated through-hole pads; suspected programming header, routing not verified.
- USB VID:PID 0403:FA24, product name Ross-Tech HEX-USB. No OBD power required for the observed identification commands.

## Verified Windows transport

Windows initially reported Code 28. A generic FTDI driver was not automatically matched to the custom PID; forcing FT4222 was incorrect. Zadig with libusb-win32 successfully bound the device. PyFtdi enumerated and opened it.

Dependencies: `py -m pip install pyftdi pyusb libusb-package`.

Register the custom PID using `Ftdi.add_custom_product(0x0403, 0xFA24, 'hexusb')`. Open `ftdi://ftdi:hexusb/1` with only the intended adapter connected, configure 115200 baud, 8N1, DTR/RTS false. This is not a COM port and does not need VCDS. Do not change the FTDI EEPROM.

## Application protocol observations

Host frame: 53 length opcode payload XOR. Response frame: 4D length opcode payload XOR. Length includes entire frame. The XOR of all bytes in a complete valid frame is zero.

| Query | TX hex | Observed result |
|---|---|---|
| Version | 53 04 02 55 | 4D 07 02 01 60 46 6F |
| Identity | 53 04 04 53 | Identity reply received; raw device-specific data withheld |
| Boot state | 53 04 0D 5A | 4D 05 0D 02 47 |
| Counter 1 | 53 04 16 41 | 4D 05 FF 01 B6 (error response) |
| Counter 2 | 53 04 17 40 | 4D 08 17 00 80 70 00 A2 |

Eight configuration pages (indices 0–7) were queried with opcode 0B, using request bytes 53 06 0B index 00 XOR. Each returned a 44-byte packet, including 40 bytes of opaque payload (320 bytes total). These are not a verified EEPROM or flash backup. Preserve them locally, not in this public repository. A local JSON backup command was supplied; successful local file creation has not yet been confirmed.

## Status and next steps

- [x] Identify hardware and establish USB access on Windows.
- [x] Validate application version and boot-state queries on the actual adapter.
- [x] Retrieve eight configuration pages.
- [ ] Confirm local backup exists and independently validate the captured frames.
- [ ] Establish meaning of boot state 0x02 from reliable documentation.
- [ ] Research a documented USB bootloader protocol, readback and recovery path offline.
- [ ] Attempt permitted read-only original firmware backup if supported; do not defeat read protection or authentication.
- [ ] Map CAN/K-line interfaces and develop an independent transport using documented interfaces.
- [ ] Validate receive-only CAN and isolated bench diagnostics before any ECU programming.

USB access is not evidence that the application can be replaced via USB. Do not assume the six pads are ISP or that a bootloader entry operation is reversible. No soldering, permanent adapter modifications, erase/unlock operations, or ECU/TCU writes without explicit approval and a verified recovery plan.

## External research references

- https://git.010.ee/Alex/vcds — third-party application protocol research (verify against hardware).
- https://github.com/pabloaul/vag157-adapter — similar adapter hardware research.
- https://github.com/uholeschak/ediabaslib — related AVR automotive interface firmware, not a verified drop-in replacement for this board.
- https://eblot.github.io/pyftdi/ — USB transport documentation.
- https://zadig.akeo.ie/ — generic Windows USB driver installer.

No vendor firmware, cracked software, raw configuration payloads, device-specific identifiers, or vehicle dumps are included. This folder contains research notes only; no hardware operations were performed by this commit.

## Follow-up capture results (2026-12-01)

The Windows hardware run of usb_probe.py at commit e03f191 passed its offline self-test and returned version 0x0160, boot state 0x02, and K-line status response 4D 06 82 00 00 C9. The latter reports two zero status bytes, not demonstrated ECU communication. All 16 configuration frames across two passes validated. Page 0 changed 39/40 payload bytes; pages 1–7 changed 40/40 each (319/320 total). Both captures were saved locally as capture03.json. The data is non-repeatable and is not a verified restorable backup. Its transformation remains unidentified. Stop configuration probing for now; prioritize documented, volatile transport tests with no vehicle connected, then isolated bench diagnostics. USB bootloader entry and recovery remain unverified.

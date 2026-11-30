# USB-only firmware investigation

## Sources and scope
Static IL inspection of user-supplied QproConsole.7z, plus existing QPRO_USB_Initial.pcapng. No vendor program executed, no live USB commands issued. PWGCommand.dll SHA-256: 2c7dfaa7a8250a60526d3a307e1168aec199bb6dd311c28a1bee08e57c2c641e. Console executable SHA-256: c584166b551940cdb4796e15094ed6274709a777a1eae446ce7ff9cc031207e4.

## Capture evidence
- Packet 8088: version query 0x11; reply mode 0x00, HW 0x0643, SW 0x0200 (boot).
- Packet 11057: session change to 0x11; successful response status 0.
- Packet 30539: version query; reply mode 0x11, HW 0x0643, SW 0x0211 (application).
- No D0/D1/D2 exchange in the capture. USB boot session is established; custom image execution is not.

## Static method map (RVA within PWGCommand.dll)
| Method | RVA | Finding |
|---|---|---|
| Start_Boot | 0x26cc | Checks mode; requests boot session if not already there |
| Start_Application | 0x2700 | Switches to application mode and polls identification |
| Update_Manager | 0x39c0 | Reads 32-bit BE image length at file offset 4; copies payload starting at offset 16; switches to boot and reconnects |
| Upload_Manager | 0x3a58 | Requests upload, sends 4096-byte blocks, invokes installation |
| Request_Upload_Application | 0x6e40 | D0 |
| Upload_Application | 0x6ec0 | D1 |
| Install_Application | 0x6f70 | D2 |
| UploadRamFile | 0x497c | Ordinary file write followed by CRC32/database-record operation, not evidence of RAM execution |
| Update_Protocol | 0x3b8c | Copies .prt files into Protocol directory |
| USB_COMMAND | 0x7614 | Inserts channel into logical packet, recalculates checksum, transmits 64-byte HID reports |

## Image availability
UpgradeDevice explicitly reads manager.mng. Console mySearchUpdates uses a vendor service download list and writes downloaded files into StaticGlobals.UpdateDir. It compares file metadata/CRC32 and uses an MD5 comparison for certain local files. This is not proof of the bootloader's image authentication policy. The supplied archive contains neither manager.mng nor .prt files. The host strips a 16-byte prefix; other prefix fields, payload structure, flash addresses, integrity checks and device-side authentication remain unknown.

## Next step
Locate a legitimate cached manager.mng update image on the Windows machine, or obtain a vendor-provided matching update package without installing it. Analyze it offline. Do not trigger updates, application uploads, install, erase, format, session changes or write operations as an experiment. Preserve a recovery route before any future permanent modifications. The eventual goal is a read-first generic CAN interface and a verified full SIM2K-141 read. No ECU protocol/write support is claimed yet.

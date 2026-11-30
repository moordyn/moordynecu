# USB mass-storage image analysis

User successfully activated installed factory protocol 152 (opcode 1C; success response 30 00 01 00 31), then requested mass-storage mode (opcode 48; same success response). Windows enumerated Alien Msc device, USB, 16777216 bytes. Prior standalone opcode 48 returned 7F 48 55, with no disk.

Offline examination of supplied qpro_msc_20261130_030358.bin:
- Length 16777216 bytes; SHA256 650c2b88df71fdf41bc7a5d19ebd5ade4c90ee3fde5fd44d49163844bfb4603a.
- FAT16 superfloppy boot sector at offset zero, OEM MSWIN4.1, 512-byte sectors, 2 sectors per cluster, 1 reserved sector, two 64-sector FATs, 256 root entries, 32767 declared volume sectors.
- FAT copies identical; allocated clusters 2, 3, 4 only. Root directory at 0x10200, data at 0x12200.
- Root contains System Volume Information, with WPSettings.dat (12 bytes) and IndexerVolumeGuid (76 bytes), consistent with Windows-created metadata.
- 16700988 bytes are FF (99.5456457%); all bytes from 0x12C00 onward are FF. No other allocated or residual file payloads found.
- No executable firmware recovered. Evidence is consistent with a dedicated recovery staging volume, not raw NAND or MCU flash access. Underlying physical storage mapping is unknown.

Do not write firmware or arbitrary SCSI commands to this volume. USB-only firmware readback and RAM execution remain unverified. No device operations performed by the offline analysis, and no private image or identifiers committed.

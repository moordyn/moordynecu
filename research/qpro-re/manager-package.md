# Manager application update package

User supplied Manager.mng after the download-only console experiment. No hardware operation was performed during this audit.

- File size: 361536 bytes.
- SHA256: dec754384a7be4837c469ea259e9b9177aca5f839b534516e384508be7736e1e
- Header: 5A 5A 5A 5A 00 05 84 30 00 00 00 00 00 00 00 00.
- Big-endian length at offset 4: 361520 bytes, exactly matching file size minus 16.
- Payload SHA256: a142933c598bb86ac559ec5dd2dd8bc4f1218f67381bac1317d022f59c49a0f3
- Payload CRC32 (independently computed, not a vendor-provided checksum): 7A3F7CB3.
- Entropy 7.991517 bits/byte; byte frequencies significantly nonuniform (chi-square 4395.84, 255 degrees of freedom). No duplicate aligned 8- or 16-byte blocks. The payload is not established as raw executable, standard compressed stream, or any specific cipher. Standard zlib/raw DEFLATE/gzip/bzip2/xz decoders reject it at offset 0; no ELF signature or PE signature. LPC vector checksum test at payload offset zero does not match a native boot vector (not decisive for an application).
- Verified original PWGCommand.dll directly from QproConsole.zip: UpgradeDevice RVA 0x2780 calls File.ReadAllBytes then Update_Manager RVA 0x39c0. Update_Manager reads the length, copies bytes from offset 16, switches boot mode and calls Upload_Manager RVA 0x3a58. Upload_Application RVA 0x6ec0 copies payload bytes directly into the transport buffer. No decoding or decryption in this path. Transfer would contain 88 full 4096-byte blocks and a final 1072-byte block.
- The existing bootloader likely handles the encoded payload, or stages it for another device-side component. Exact algorithm, target flash address, execution entry, signature policy and bootloader version compatibility remain unknown.

This is an original application update package candidate, not a verified bootloader dump or complete recovery backup. Do not test installation or arbitrary replacement images until the recovery route and compatibility are verified. Seek documented native UART ISP readback (subject to code read protection) and verified board pin mapping, or an authorized vendor development/recovery interface. Preserve the private original package; no vendor binaries committed.

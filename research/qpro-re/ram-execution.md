# USB-only volatile execution audit

Reopened original QproConsole.zip, extracted PWGCommand.dll (SHA256 2c7dfaa7a8250a60526d3a307e1168aec199bb6dd311c28a1bee08e57c2c641e), and reran original USB capture analyzer. Decoded 251 method bodies in the DLL and 377 in Qpro Console.exe using local IL parser.

- Start_Application RVA 0x2700 calls Change_Session with mode 0x11, sleeps, polls identification, sets date/time. No application bytes transferred by this method. Original capture validates 61 logical requests/responses; startup uses session change rather than application upload.
- UploadRamFile RVA 0x497c calls Open_Write_File, Write_File in 4096-byte blocks, computes CRC32, then calls Get_DBRecord_fromFile (RVA 0x6710). No explicit RAM address or execution entry point is supplied. The name alone is not evidence of RAM code execution.
- Update_Manager RVA 0x39c0 removes header and enters boot mode; Upload_Manager RVA 0x3a58 calls Request_Upload_Application, Upload_Application, then Install_Application. Device-side staging destination and erase timing are unknown; even omitting the final install command is not demonstrated safe.
- RIV_SpecialCommand is another host wrapper but device-side meaning is unknown; no direct callers were found in the inspected method bodies. Do not test unidentified operations.
- No demonstrated USB-only volatile execution or internal flash readback interface identified. A legitimate vendor RAM loader/debug interface, documented readback route or native MCU programming interface remains required. No live USB commands issued, no firmware modified.

Scope: prioritize USB-only routes where supported; keep the original device intact. No proprietary binaries committed.

# USB firmware readback investigation

The updated console ZIP contains no manager.mng. The captured update did not transfer a manager application. This does not establish whether the bootloader permits reading its internal flash.

## Verified vendor DLL evidence
- PWGCommand.dll Get_HwFw_Version (RVA 0x4c20) uses opcode 0x11; reply contains operating mode, hardware version and software version.
- View_Dir (0x6448) uses opcode 0x30. The constructor sets the root name to <root>. The observed response to a correctly checksummed directory request was 30 00 03 7f 30 03 e5. Error 0x03 is USB_INVALID_COMMAND_ERR, according to the DLL enum. The operating mode at that time was not recorded, so the cause is not established.
- Prepare_Backup (0x5178) uses opcode 0x1A with one argument. Download_Backup (0x51e0) passes 0, downloads a generated backup.tmp under tmp, and deletes that temporary file. Upload_Backup passes 1 after writing a backup file; do not invoke it during readback research.
- The known backup generation request is 10 A0 00 02 1A 00 CC, padded to a 64-byte HID report. It may create a temporary NAND file; it is not a proven internal-flash reader.
- BackupFilesForRecovery traverses filesystem directories and downloads named files; this is separate from Download_Backup.
- The enumerated application update operations D0/D1/D2 are upload/install only; no internal-memory readback method is identified in the supplied host assembly. This is not evidence that no such command exists on the device.

Next: query current mode using the known version command; test vendor backup generation in application mode without restore, install, erase, or cleanup operations. Inspect any successfully retrieved backup offline, without publishing private device data. No hardware operations were performed by this research commit.

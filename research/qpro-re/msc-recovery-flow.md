# JP6 mass-storage recovery flow

Re-extracted PWGCommand.dll from user-supplied QproConsole.zip; SHA256: 2c7dfaa7a8250a60526d3a307e1168aec199bb6dd311c28a1bee08e57c2c641e. Static ECMA-335 IL inspection only.

- UpgradeDevice RVA 0x2780: checks for manager.mng, reads it at IL_00fe, calls Update_Manager at IL_0107, then Start_Application at IL_0144. Conditional Format_NAND at IL_01ab occurs later. RestoreFilesAndUpgradeDeviceMassStorage call at IL_0203 occurs after these branches.
- RestoreFilesAndUpgradeDeviceMassStorage RVA 0x2c84: PF0152.prt selection, protocol activation, copying backed-up files, protocol .prt/.dat files and language files, end-of-transfer signaling, wait for HID. Separate PF0197.prt branch handles database .dev files. The uploaded inventory lists PF0197.PRT at 6520 bytes.
- The associated predicate at RVA 0x8082 explicitly excludes .zip and .mng files from the local update-file enumeration. The MSC path is not the documented manager installer.
- ConvertPWG3InHID RVA 0x3790 polls USB reconnection, rather than sending an identified application execution command.
- Prior user-supplied 16 MiB image is consistent with staging filesystem, not full flash.

Conclusion: no demonstrated supported route to load independent firmware from the staging disk. Do not trigger a recovery/import or format for testing, or treat copying a binary as a safe RAM execution test. Seek manufacturer-supported development/recovery path or native ISP after pin verification; existing HID firmware update path remains encoded and validation/storage layout unknown. No device operations, private binaries or speculative payloads committed.
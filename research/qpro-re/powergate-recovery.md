# Powergate 3-family USB recovery investigation

Evidence from the user-supplied QproConsole.zip, reopened for this audit: PWGCommand.dll InstallPrtToConvertPWG3InMassStorage RVA 0x3650 reads a local PRT, uploads it to the Protocol directory, calls Install_Protocol with the protocol number, then calls Start_Mass_Storage (RVA 0x57f0). It waits for a new Windows device matching VEN_ALIEN and PROD_MSC_DEVICE&REV_1.0. RestoreFilesAndUpgradeDeviceMassStorage RVA 0x2c84 selects PF0152.prt and calls this helper; the larger routine also writes files to the resulting disk and must not be treated as a read-only backup.

The user-supplied inventory.json lists PROTOCOL/PF0152.PRT, 6564 bytes; REPORT.TXT records CRC32 0A70A8F1 and size 0x19A4. The file itself has not yet been supplied. Retrieve the existing file through the already-validated HID filesystem read path for offline analysis before considering any mode switch. Mass storage does not establish raw NAND access, internal MCU flash access, volatile execution or arbitrary application acceptance.

Public Powergate 3+ documentation confirms a separate Slave Manager/Decoder management tool (https://www.manualslib.com/manual/1463272/Alientech-Powergate3Plus.html). No verified public JP6 memory readback or volatile loader found in this search. Third-party branded console download listed at https://clarkturnertuning.com/powergate-3-instructions/; not inspected or executed. Do not connect alternate branded software to the device without checking its behavior.

No hardware commands issued, no proprietary binaries committed. USB-only remains the priority; native UART is deferred.

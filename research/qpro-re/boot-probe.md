# Physical JP6 mode probe

User ran the informational probe in bootloader mode, then in application mode after starting and closing the vendor console. No update/install/erase command was sent.

| Opcode | Bootloader 0x0200 | Application 0x0211 |
| --- | --- | --- |
| 0x11 | HW 0643, mode 00, SW 0200 | HW 0643, mode 11, SW 0211 |
| 0x1F | 7F 1F 03 | 00 3F A1 |
| 0x53 | 7F 53 03 | 00 01 |
| 0x54 | 7F 54 03 | 00 00 00 9E 9A |
| 0x55 | 7F 55 03 | 00 ASCII DA9015F6 |

All response checksums validate. PWGCommand.dll defines 03 as USB_INVALID_COMMAND_ERR. The data establish mode-dependent availability for these queries only; they do not prove that the bootloader has no memory read command.

In the uploaded QproConsole.zip, inspection of Qpro Console.exe mySearchUpdates shows the service MakeDownloadList call at IL_024e, firmware version comparison at IL_0375–039f, explicit manager.mng filename check at IL_039f–03b1, and conditional DownloadFile call at IL_0465–0478. This is a credible explanation for the absent manager image: current firmware is not selected for download in the observed update. Seek a legitimate matching manager/recovery package from the vendor. No arbitrary opcode sweeps, spoofed version or installation attempts have been performed. Preserve the original device; documented native UART ISP readback is a separate option, subject to read protection and verified pin routing.

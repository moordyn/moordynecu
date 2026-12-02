# Windows lab command runbook

Commands below are historical or source-verified, not blanket authorization to execute hardware writes. No ECU flash command exists. Separate offline checks from isolated adapter installation. Never fake isolation flags. Never rerun an uncertain transfer. No hardware was accessed in preparing this document.

## Environment
PowerShell on desktop:
```powershell
winget list --name avr-gcc
Get-Command avr-gcc.exe -ErrorAction SilentlyContinue
py --version
py -m pip show pyusb libusb-package
cd C:\Users\Public\gf01_r6_dev
& .\build_config_audit.ps1
py audit_layout.py .\build-config-audit\GF01_CONFIG_AUDIT_NOT_FOR_FLASH.elf
py host_codec.py
cmd /c 'call "C:\Program Files (x86)\Microsoft Visual Studio\18\BuildTools\VC\Auxiliary\Build\vcvars64.bat" >nul && cl /nologo /std:c11 /W3 /O2 test_ccp_transport.c /Fe:test_ccp_transport.exe && test_ccp_transport.exe'
py read_calibration.py --simulate C:\Users\Public\genesis_ecu_lab\backups\KCC0RP1B_20261202_000416.bin --output .\new_mock_backup
```
The compile script uses -mmcu=atmega162 -std=c99 -Os -Wall -Wextra -Werror -fstack-usage and link map. Legacy final print saying no CAN TX is stale for R6. release_preflight.py CLI produces a padded offline-only application under historical R4 filename; R6 package generation instead used build_image plus validated local packet mapping. Do not blindly use R4 filenames for R6.

## Transfer and offline check
Replace placeholders with actual laptop account/IP kept privately.
```powershell
scp C:\Users\Public\GF01_R6_Bench.zip <user>@<laptop-ip>:C:/Users/Public/
# In laptop PowerShell:
Expand-Archive C:\Users\Public\GF01_R6_Bench.zip C:\Users\Public -Force
cd C:\Users\Public\GF01_R6_Bench
py install_r6.py --check
```
R4 and R5 sibling packages must remain available. Inspect mode requires physically isolated USB adapter and known source R5; not for already-installed R6.

## Historical adapter installation commands
**Archived instructions; no reinstallation is needed now.** Source version and exact target hash must match; physically disconnect OBD, keep USB connected, explicitly approve adapter-only writes. Not ECU programming.
```powershell
cd C:\Users\Public\GF01_R4_Bench
$common = @('--rollback','rollback','--model','validate.py','--reference','reference/Flash1.96_HW_0x46.bin','--backup-a','backups/eeprom_1.bin','--backup-b','backups/eeprom_2.bin','--backup-hash','af880323caa46d9efec50fd3dd471cde988263ab062e6f2955b001261898ad53')
py install_bench.py @common --check
# HXCB at 19200 only; historical first install form, verify --help/preflight:
py install_bench.py @common --install-isolated --confirm-usb-only --confirm-hxcb-at-19200 --confirm-application-sha d665430d0b64f4184ddad77fc3a0cbc8372a8e8f1353cc44ea6aaaebb30a4906
cd C:\Users\Public\GF01_R5_Bench
py install_r5.py --check
py install_r5.py --install --usb-only --confirm-sha 1036893ab5560d25aeab374a8dd8553eb93e6acf671353535dee036fc5f29d9b
cd C:\Users\Public\GF01_R6_Bench
py install_r6.py --check
py install_r6.py --install --usb-only --confirm-sha c5d492bd7f1537242337eea3feb12d858f2327638053a0c51185e3b06827692d
```
R4 command reconstructed from actual CLI, not claimed verbatim shell history. R5 and R6 use dedicated source-specific installers. R5->R6 source at 115200 (FTDI divisor 001a); R4->R5 source paced at 460800 (4006). Existing proven watchdog recovery path uses maintenance ticket then kind 8 and immediately switches to 19200 (809c), preserving fresh HW46 boot ID (observed raw FTDI 01 60 46, status stripped by Link). Header + 120 application packets, ACK each, EOT, then two application readbacks and controller checks. Preserve original boot region and EEPROM. Don't equate ACK with successful flash; stop on transfer uncertainty.

Rollback files: GF01_R4_Bench/rollback/{hxc7,hxca,hxcb}.application.bin and matching packets + manifest. Offline check:
```powershell
cd C:\Users\Public\GF01_R4_Bench\rollback
py flash_lab.py --check
py flash_lab.py --help
```
Legacy CLI provides --write-hxc7, --write-hxca, --write-hxcb, --auto, --obd-disconnected; --auto supports legacy HXC identity at 19200 only, NOT GF01. Do not launch legacy rollback against installed GF01; a separately validated GF01-to-rollback procedure and authorization are required. Original bootloader and rollback model verified offline; interrupted physical rollback not proven.

## Current read-only diagnostics
Laptop, R6 directory. No ECU write or adapter reset:
```powershell
py -c "from qualification import UsbBench; from update_protocol import R4Session; b=UsbBench(); s=R4Session(b.exchange); print('Identity:',s.request(1)); print('Diagnostics:',s.request(5)); print('Registers:',s.request(9).hex(' ')); b.close()"
py -c "from qualification import UsbBench; from update_protocol import R4Session; b=UsbBench(); s=R4Session(b.exchange); print(s.request(1)); print('Sample:',s.request(3)); b.close()"
```
Proposed next internal loopback, physically isolated (not yet run):
```powershell
py -c "from qualification import UsbBench; from update_protocol import R4Session; b=UsbBench(); s=R4Session(b.exchange); print(s.request(1)); print('Loopback:',s.request(13,bytes([1,1,1,0,0,0,0,0]))); print('Diagnostics:',s.request(5)); b.close()"
```
Expected (0, True, b'\x01\x01\x01\x00\x00\x00\x00\x00'). Diagnose first failure instead of reflash. A new session must identify first.

## Qualification
Offline on desktop:
```powershell
cd C:\Users\Public\GF01_R6_Bench
py test_install_r6.py
py qualify_r6.py --report new_mock_qualification.json
py host_codec.py
```
Physical USB-only (blocked at inherited empty bus check; do not bypass):
```powershell
py qualify_r6.py --usb-only --report r6_hardware_qualification.json
```
Historical R5 test: py qualification.py gf01_r5.application.bin --bench-isolated --count 10000 --resets 100 --report r5_hardware_qualification.json. Both tests require actual isolation. R6 defaults 10k requests, 100 resets, 1000 loopbacks, two readbacks. Test failure at initial sample is not evidence that later tests ran. Correct reporting and distinguish passive sampling from independent loopback qualification.

## ECU read, after physical qualification only
Stationary vehicle, ignition on, engine off, stable supply; verify adapter and target identity. Source-verified command, not previously executed on R6:
```powershell
py read_calibration.py --read-ecu --stationary-ignition-on --qualification r6_hardware_qualification.json --output .\new_live_backup
```
This is read-only, two passes, not a full ROM or ECU flash. Preserve partial files; no automatic resume. Compare independent live captures and prior original using verify_original_backup.py. Offline sector simulation only: py flash_plan.py <original-full-reference-image> <edited-image>. No verified live ECU erase/program command available.

## Command history limitations
The commands above reconstruct the verified workflow from source and available conversation, not a literal complete shell transcript. Historical HXC commands and original complete logs remain in local hxc* directories. Consult their --help and saved logs before use. No passwords, laptop IP, private hardware serials or raw proprietary dumps published.

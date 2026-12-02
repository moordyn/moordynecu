# R4 isolated-bench installation candidate

## Delivered and verified on desktop

- Private candidate application: 15,360 bytes; CRC residue zero; SHA256 d665430d0b64f4184ddad77fc3a0cbc8372a8e8f1353cc44ea6aaaebb30a4906.
- Candidate stream: 121 packets; SHA256 704529bc0ab6a6a54046b6ffde0a834d34d6a72fc8d08bb66c288da5104d5e0a. The existing private packet producer and reference model map all 120 application pages to the R4 candidate and preserve the reference boot region. Regenerating all three existing fallback streams reproduced their bytes exactly. Candidate and private model/reference materials are not published.
- prepare_bench_candidate.py prepares and checks the candidate with the existing local model; install_bench.py rechecks the package, fallback mapping, and matching historical EEPROM backups before importing USB modules. Default mode is offline. Hardware modes require explicit USB-only and known HXCB-at-19200 confirmation. Write mode additionally requires the exact candidate hash.
- First installation path deliberately restricted to HXCB at 19200, with source application and EEPROM verification twice before boot entry. Reuses the existing legacy Link and handshake and preserves buffered post-ACK boot identity. Switches to the R4 protocol after EOT and requires two full matching application readbacks. No automatic transfer retry or rollback; no vehicle ECU operations.
- test_install_bench.py passed the concrete channel with fake USB and the prior updater's real Link: success with coalesced boot ACK/identity, two exact R4 readbacks, EEPROM mismatch, wrong boot identity and packet-60 failure.
- Local wrapper gf01_bench.ps1 and offline check passed. Candidate directory is private on the desktop. No USB access occurred.

## Next step: actual isolated source inspection

The R4 binary and packet stream are prepared, but not a physically qualified release. Physically disconnect the adapter from the vehicle and ensure USB-only power, then reinitialize the existing application to its verified startup state. Inspect source identity/application/EEPROM without entering bootloader or writing flash. Stop if any mismatch or uncertain state. Actual installation requires separate explicit approval for this candidate and a controlled setup. Never deploy on a running vehicle.

A real first installation, actual 460800 UART performance, watchdog behavior, passive CAN reception, physical rollback and R4-to-bootloader transition remain unproven. The R4-to-R4 updater path is mock-tested only; future updater support is not physically qualified. Internal CAN loopback, stack watermark and active CAN implementation remain outstanding. No adapter or ECU firmware has been changed.

# Phase 11 — R4 release-readiness audit

## Implementation

Protocol revision 4 retains the existing framed transport, guarded local resets and bounded listen-only sampler. Added fixed MCP2515 register diagnostics (kind 9), readback of the application allocation in 30-byte blocks (10), uptime/parser timing response (11), and guarded local bootloader handoff (12). No CAN transmit capability, EEPROM write or ECU reset. LEDs untouched by GF01. The legacy bootloader itself owns GPIO initialization during its execution.

The existing HXC source and private HW46 reference disassembly identify the original bootloader entry at byte address 0x3c00. The new firmware requires a one-use maintenance ticket and confirmed controller configuration mode before acknowledging handoff; it drains UART TX, disables watchdog and SPI, stops Timer1 and jumps to the existing entry. This is compiled, not physically proven. The previous updater uses a different identity and readback protocol and has not yet been adapted into an operational R4 installer. A fresh HW46 bootloader response and correct UART transition must be observed on isolated hardware before any transfer. No live boot entry was attempted.

## Actual Windows desktop results

- Existing HXCB updater --check: PASS, HXCB and both rollback images, hashes, CRCs and packet sequences.
- AVR-GCC 16.1.0 strict-warning build and link: .text 5164, .data 30, .bss 323, .noinit 3. Total application load 5194 bytes, static SRAM 356 bytes. No unresolved symbols.
- ELF layout and early watchdog audit passed; load end 0x144a; reference SHA-256 and application CRC passed.
- R4 host codec: 100000 fragmented round trips, malformed recovery, truncation/overflow, stale replies, sample fault handling, reset tickets, all 512 application readback blocks and guarded handoff mock passed.
- release_preflight.py assembled an offline-only 15360-byte application image from ELF load segments, preserving the boot boundary and reserved application CRC; CRC residue zero. Verified HXC7, HXCA and HXCB manifests and packet framing. No reference firmware, EEPROM or packet contents published.
- qualification.py default mock: 11534 transactions, 10000 stress requests, 100 simulated adapter reset/reconnect cycles, one simulated controller reset, two byte-identical full image readbacks and empty isolated sample. Mock latency is not physical performance. The explicitly isolated USB bench mode has not run.
- Private local audit image SHA-256: d665430d0b64f4184ddad77fc3a0cbc8372a8e8f1353cc44ea6aaaebb30a4906. ELF SHA-256: bbf56fcd716e61158d23b0c93a1064d5053ebb22b35e76f26beb48dd06768eca.
- Local location: C:\Users\Public\gf01_toolchain\release-audit. Audit image explicitly NOT_FOR_FLASH; no new packet stream generated and no USB/ECU access performed.

## Remaining release gates

Complete the operational updater adaptation (legacy-to-GF01 entry, post-update binary identity, byte-identical application readback and rollback). Verify the exact installed hardware/bootloader behavior in an isolated bench setting before deployment. Qualify actual UART timing, watchdog reset/reconnection, controller registers and passive receive. Independent real CAN observation is necessary for positive receive and later TX qualification. Hardware loopback, true stack watermark and EEPROM/boot-region readback are not implemented in R4. Do not treat mock tests or the image CRC as evidence of physical reliability. No deployment on a running vehicle. Active CAN transmission and ECU programming remain separate future milestones.

# Updater integration and consolidated release checks

## Delivered
- update_protocol.py: injected transport update state machine, strict R4 identity and capabilities, application readback verification, guarded boot handoff, size/CRC/SHA and packet envelope checks. Requires independently verified packet-to-image mapping; that boolean is an integration precondition, not proof.
- legacy_bridge.py: connects the existing HW46 updater transaction pattern to the R4 binary application protocol. Requires a qualified physical channel supplied by caller. Both legacy HXCB and R4 source paths verify application contents twice before bootloader entry. Fresh boot identity is mandatory. No automatic retries or rollback.
- verify_rollback_model.py: verifies three existing rollback images against their manifests, two matching private EEPROM backups, and existing local reference bootloader model. Does not publish private firmware/EEPROM data or generate packets.
- test_update_protocol.py and test_legacy_bridge.py: synthetic transfer and compatibility regressions. Synthetic payloads are not installable firmware.
- run_release_checks.ps1: consolidated offline compilation, layout, host codec, release preflight, rollback model, updater and qualification checks.

## Actual desktop results
The complete runner passed on the Windows desktop. AVR build remains 5194 bytes application load, 356 bytes static SRAM. Existing R4 audit application SHA256 d665430d0b64f4184ddad77fc3a0cbc8372a8e8f1353cc44ea6aaaebb30a4906; application CRC residue zero. Host tests passed 100000 fragmented round trips and invalid-frame handling. Mock qualification passed 11534 transactions, 10000 stress requests, 100 simulated adapter resets, one simulated controller reset, two full readbacks and isolated empty-sample test.

All 121 synthetic packet ACK failure positions stopped without replay. Source mismatch, unverified mapping, corrupt packets, wrong boot identity, EOT failure, reconnect failure, stale/extra response and readback mismatch were rejected. Both HXCB-to-R4 and R4-to-R4 mock compatibility paths passed.

Existing HXC7, HXCA and HXCB rollback packet streams each map to the expected 120 application pages in the private reference model, with the reference boot region unchanged. Both saved EEPROM reads match the existing recorded hash. This is offline evidence, not a physical rollback guarantee.

## Remaining gates
A concrete isolated hardware channel (including actual bootloader entry timing, fresh identification and UART transitions) must be qualified before use. No new GF01 update packet stream or executable installer was generated. Firmware remains NOT_FOR_FLASH. No USB access, no firmware installation and no ECU access occurred. The live hardware channel and the physical reset, readback and rollback path are not proven by the mock. Internal CAN loopback, measured stack watermark and active CAN transmission are not completed. Do not deploy with the vehicle running. The next controlled bench stage requires vehicle isolation and explicit authorization for adapter writes.

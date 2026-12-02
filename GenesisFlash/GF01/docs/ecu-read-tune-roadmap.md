# ECU research and remaining workflow

## Proven versus unproven
Historical HXC6 read a checksum-valid calibration span of 117760 bytes, not full ROM. Original file private under genesis_ecu_lab/backups/KCC0RP1B_20261202_000416.bin. SHA-256 37cad2b7714af18ae5b5853b879646fe2337cd9a039f3e80c54158882ca2e6f0, CVN 1871C149. Identity KCC0RP1B691P100. Base 0x840000, coverage relative half-open intervals [0,192), [576,65536), [65536,117760). Verify exact ECU compatibility; no extrapolation of calibration-only access to full flash. Full 2 MiB reference, geometry and programming recovery not established on live ECU.

## Existing research
genesis_ecu_lab: genesisflash.py, GenesisFlashGUI.py, GenesisTune.py, tune_core.py, flash_plan.py, checksum_research.py, verify_original_backup.py, diagnostic_inventory.py, research_profile.py, compare_calibration.py, rom_inventory.py, test_tune_core.py, a2l_relocate.py, relocate_descriptors.py, relocate_code_refs.py, linear_preview.py. Directories GenCoupeDefinitions, GKFlasher, google_code_archive, protocol_reference, torquecloud_reference, portable_src, calibration_validation, genesisflash_simulation.
hxc6_deploy: ccp_backup.py, ccp_identify.py, ccp_read_probe.py, ccp_flash_sample.py, ccp_resume.py, ccp_stress.py, ccp_test.py, rom_probe.py, kwp_identify.py, diagnostics_hxc6.py, hxc4_api.py, isotp_reliability.py, uart_stress.py. Use existing read-only evidence and review actual scripts, not assumptions.
500 kbit/s classic CAN, request 0x6A0, response 0x6A1, CCP station 1; exact configuration and responses in source. Host firmware allowlists read-only operations. No security bypass, write, page switch, ECU reset or erase implemented. Reference-ROM sector tables at 0x10E60 and 0x16FE98; calibration region 0x40000–0x5FFFF (two 64 KiB sectors), checksum word 0x401C4. Reference findings only. Offline flash_plan.py checks geometry, application identity, calibration-only differences and synthetic recovery. Simulation cannot prove real recovery.

## Next work
1. Diagnose current R6 test with actual sample and verified isolation; run internal loopback independently. Inspect error cases and compare HXC architecture before any new build.
2. Qualify targeted transport physically, including response integrity, timing, arbitration and failure recovery. Maintain reliable USB updates.
3. Repeat calibration read twice independently, validate checksum and compare previous original. Add robust interrupted-read recovery without resuming across identity changes.
4. Establish supported complete ROM read and preserve immutable backup, verify flash geometry against target.
5. Use existing calibration definitions, A2L relocation and tune_core checks; validate specific changes and checksum independently.
6. Only after authorized programming access, stable battery supply, compatibility checks and independently proven recovery, design validated programming workflow. Do not erase/flash on assumption. Keep ECU programming disabled until explicitly approved.

## Claude Code setup
Suggested plugins: superpowers, clangd-lsp, pyright-lsp, context7, code-review, code-simplifier, github, claude-md-management (official marketplace). Install only what is useful; AVR-GCC remains authoritative. Generate compile_commands.json with AVR-specific flags before relying on clangd. Use actual compiler/map/disassembly and hardware evidence rather than agent review alone. Preserve this evidence ledger in project instructions.

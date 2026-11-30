# BK1 automatic transmission reverse engineering

Target: 2010–2012 Hyundai Genesis Coupe BK1 2.0T five-speed automatic (A5SR1), using Hellen154Hyundai Rev E / STM32F7 and retaining the factory TCM. No PCB changes are proposed here. This folder is research-only; no production firmware, CAN injection, or vehicle writes are authorized by these notes.

## Workspace
- [ROM and calibration inventory](rom-inventory.md): uploaded file fingerprints, verified observations and public upstream download locations.
- [CAN protocol evidence and plan](can-protocol.md): candidate messages, source distinctions, open questions and validation gates.

- [Phase 1 ROM analysis](phase1-rom-can.md): address mapping, initializer and direction evidence.
- [Mailbox CSV](bk1-can-mailboxes.csv): 32 configured mailboxes.
- [Extractor](extract_can_mailboxes.py): reproduce the CSV locally with `python3 extract_can_mailboxes.py /path/to/2012auto20.bin`. Extraction logic tested against supplied ROM: 32 unique controller/mailbox pairs; mutated image rejected by hash check.

## Status
- [x] Obtain engine ECU image and calibration definitions.
- [x] Inspect image size, initial bytes, RTOS identification string and relevant XDF entries.
- [ ] Verify exact ECU part number, image provenance and memory mapping.
- [x] Locate and disassemble CAN initialization; extract all 32 configured TX/RX mailboxes.
- [ ] Trace application-level TX/RX handlers and payload encoders/decoders.
- [ ] Build a BK1-specific DBC with evidence and confidence for each signal.
- [ ] Compare to passive factory automatic CAN captures and stock diagnostic data.
- [ ] Develop native rusEFI integration in an appropriate firmware fork, avoiding duplicate transmitters.
- [ ] Unit tests, bench/HIL validation, controlled low-load validation, review before vehicle deployment.

The original vendor ECU binary is not redistributed here. Retrieve it from the linked source or use the owner's local copy and verify SHA-256. Calibration definitions are also referenced, not duplicated. The engine ECU image is not a TCM dump. No protocol claims are considered proven merely because related Hyundai vehicles share an ID.

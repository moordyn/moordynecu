# Phase 1 — ROM-derived CAN controller configuration

## Verified input
Owner-provided 2 MiB engine ECU ROM SHA-256 da09aa04099c2c617da330e6231d4775a8381b3e7dfa31807e7864b6cb86dbd6. Disassembled locally using LLVM 19 PowerPC big-endian decoder. No ECU or TCM writes.

## Address mapping evidence
Application file offsets 0x80000 onward map at runtime offset +0x200000 for the pointers examined. At file 0x80008, an absolute branch to 0x36643C reaches plausible startup code at file 0x16643C. That code initializes r1 to 0x7F8700, r13 to 0x7FFFF0, r2 to 0x847FF0. The boot code at file 0xD5E4 calls 0xE938 using descriptor pointer 0xDC38, indicating a separate low-address region. Do not apply the application mapping indiscriminately to calibration or boot regions.

## Controller initialization
NXP MPC561/563 reference manual: https://www.nxp.com/docs/en/data-sheet/MPC561RM.pdf (TouCAN module register map). ROM accesses the corresponding peripheral offsets relocated into the 0x70xxxx region. At file 0x1602A0 is a configuration initializer; caller 0x156EC8–0x156ED0 loads r3=0x374640. At 0x1602E4–0x160304 it computes 0x707080 + controller_index*0x400. At 0x1609B4–0x1609EC it follows the mailbox descriptor pointer, shifts its encoded ID right by three, then shifts the standard identifier left by five and writes the hardware ID halfword. At 0x160C70–0x160CAC the mailbox descriptor byte 2 bit 0 selects receive-empty code 4 versus transmit-inactive code 8. This independently supports the RX/TX classification.

Root file 0x174640: two controller descriptors starting at file 0x17495C, 16 bytes each. Their first bytes 0x10 and 0x50 select controller indices 0 and 1, each with 16 mailbox entries. Entry lists at 0x17479C and 0x1748DC, 8 bytes each. Each points to a 12-byte record containing encoded ID, mask and optional pointer. See extract_can_mailboxes.py for reproducible extraction.

## Configured IDs
Controller 0 TX: 0x6A1, 0x6A2, 0x6A3, 0x6A4, 0x545, 0x329, 0x316, 0x2A0, 0x7E8, 0x260.
Controller 0 RX: 0x6A0, 0x153, 0x430, 0x43F, 0x7E0, 0x7DF.
Controller 1 TX: 0x18F, 0x0A0, 0x0A1, plus six 0x7FF slots (possible placeholders).
Controller 1 RX: 0x440, 0x652, 0x370, 0x350, 0x690, plus two 0x7FF slots (possible placeholders).

The ROM directly supports 0x43F and 0x440 as configured receive IDs, consistent with related Hyundai TCM databases. Importantly, 0x43F and 0x440 are on different controller indices; their physical wiring, whether both buses are active on the target car, and which module transmits each must be checked. The older hypothesized 0x112 and 0x113 do not appear in this static application configuration; not proof of global absence. The current rusEFI script broadcasts IDs across both factory controller groups on a single interface and also broadcasts 0x382, absent from this table. Do not assume these are all safe or necessary on the same network. Hardware routing and filtering must be confirmed.

## Remaining tasks
Trace mailbox transmit callers, RX dispatch, software scheduling, variable cross-references, payload encoders and decoders for 0x316, 0x329, 0x260, 0x43F, 0x440, and 0x430. Determine actual torque reference and signal layouts, DLC, counters/checksums, timeout and shift acknowledgement. Compare against passive captures. Static mailbox table is not an operational CAN log and does not prove application sends or consumes every configured ID. No usable transmission-control firmware yet.

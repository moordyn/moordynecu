# ROM and calibration inventory

Inspected owner-provided files on 2026-11-29.

| File | Size (bytes) | SHA-256 |
|---|---:|---|
| 2012auto20.bin | 2097152 | da09aa04099c2c617da330e6231d4775a8381b3e7dfa31807e7864b6cb86dbd6 |
| 2012bk1auto20.xdf.txt | 64985 | cce5f7c22fffd4f4dac25ac40ccaf8a062f1cc9370d384d3056ee8f700ffe95a |

Upstream candidate sources (verify downloaded hashes):
- https://github.com/ElDominio/GenCoupeDefinitions/blob/master/BINs/2012auto20.bin
- https://github.com/ElDominio/GenCoupeDefinitions/blob/master/Definitinions/2012bk1auto20.xdf

## Verified observations
- BIN begins with bytes `48 00 00 02` followed by zeros.
- At file offset `0x8FC80`, printable text identifies ERCOSEK V4.1.16 MPC56x (c)ETAS Nov 29 2001. This supports a PowerPC MPC56x investigation; exact MCU variant and memory map are not established.
- XDF parses as XML, identifies Genesis Coupe 2.0T BK1, specifies a 0x200000-byte region and contains 32 table definitions. This does not independently prove the binary is stock or the XDF matches its exact software revision.

## Relevant XDF file offsets (not runtime addresses)

| Definition | Offset | Rows x columns | Element size |
|---|---|---|---|
| Indicated engine torque at reference conditions | 0x52054 | 16 x 12 | 16 bit |
| Driver interpretation map for automatic transmission vehicle | 0x4E2B2 | 12 x 12 | 16 bit |
| Nominal idle speed with A/C on (A/T) | 0x4CE82 | 6 x 6 | 16 bit |
| Nominal idle speed with DRIVE engaged | 0x4D6EA | 6 x 6 | 16 bit |
| Nominal idle speed with DRIVE and A/C | 0x4D6A2 | 6 x 6 | 16 bit |
| Nominal idle speed without additional load (A/T) | 0x4F6B2 | 6 x 6 | 16 bit |
| Nominal idle speed in reverse with A/C | 0x4FB02 | 6 x 6 | 16 bit |
| Nominal idle speed in reverse | 0x4FB4A | 6 x 6 | 16 bit |
| Basic mass fuel flow at start for automatic | 0x58CBE | 4 x 12 | 16 bit |

Torque table XDF equation: x * 0.03125. Driver interpretation equation: x * 0.000030517578. Axis definitions in the XDF use placeholder labels; do not assume axis units or real breakpoints until traced. Next step: establish mapped addresses and cross-references in a PowerPC big-endian disassembler. No executable routines have yet been decoded.

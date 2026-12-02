# Phase 03 — MCP2515 passive receive core

## Implementation and sources

Implemented independently in core/rx_core.c. It has an abstract SPI exchange callback and no physical IO binding, transmit routines, controller-mode configuration, or ECU commands. A single owner must serialize exchange calls and hold chip select for each transaction.

References reviewed:
- Linux MCP251x driver, pinned revision aa5e9884a2d63aa20fc3396d369382c1ecd16109: https://kernel.googlesource.com/pub/scm/linux/kernel/git/torvalds/linux/+/aa5e9884a2d63aa20fc3396d369382c1ecd16109/drivers/net/can/spi/mcp251x.c
- Microchip MCP2515 datasheet DS20001801K, section 12: https://www.microchip.com/content/dam/mchp/documents/APID/ProductDocuments/DataSheets/MCP2515-Family-Data-Sheet-DS20001801K.pdf

The dedicated receive-buffer operation clears the corresponding receive flag on chip-select release. A fresh status snapshot after RX0 detects a new RX1 arrival; a bounded polling call services at most two buffers. An eight-frame queue preserves legitimate identical frames and reports rather than hides overflow. The original raw DLC is retained, with data length bounded to eight. Hardware overflow and SPI failure latch a fault; a caller must not assume the remaining queue represents a complete trace.

## Verified tests

Compiled and executed the exact committed C source in a Linux development container:

```sh
gcc -std=c99 -Wall -Wextra -Werror -pedantic -fsanitize=address,undefined -DGF01_TEST core/rx_core.c -o rx_test
./rx_test
```

Observed:
```
PASS: 200000 mock buffer reads, arrivals during RX0, identical frames retained
PASS: extended identifier, remote frame and DLC bounds
PASS: software overflow, hardware overflow, SPI failure latch
```

Source commit: 47ec53922cd352c11aca667d8d099acfa548e19a
Git blob: daed182c236e2e2414708bd9d1c57586d19feb29 (verified by fetching committed file)
SHA-256: 531310bdadd43eb090fe66ad81f92f14d7d0d50b281a42ee8d1d639e45cfc3ff

## Remaining gates

This test assumes correct behavior of the mock SPI device and does not demonstrate physical bus reliability, wire ordering across both buffers under arbitrary traffic, AVR timing, or absence of duplicates on real hardware. The queue capacity and poll cadence require measurement on the actual MCU. The AVR compiler is not currently available in the development container. The next steps are to establish the cross-build environment, confirm hardware bindings, and qualify an isolated passive receiver before any live transmit implementation is considered. No new adapter image has been generated or installed, and no ECU operation was performed.

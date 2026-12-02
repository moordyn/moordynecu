# Phase 02 — board evidence and portable framing

2026-12-02. No device IO or adapter flashing performed.

## Legacy source audit

Local lab source hxc6.S and build_hxc6.py were inspected. These are prior implementation evidence, not independently measured PCB wiring:

| Item | Prior source |
| --- | --- |
| MCU | ATmega162 |
| USART | USART0, 7.3728 MHz assumed; legacy UBRR 23 at 19200, 0 at 460800 |
| SPI | PB4 output / SS, PB5 MOSI, PB6 MISO, PB7 SCK; PD5 controller chip select |
| Other GPIO | PD4 and PB3 initialized by legacy source; board role/polarity still requires verification |
| MCP clock | 16 MHz assumed; prior successful 500 kbps communication supports but does not measure it |
| Application image | 0x0000 through 0x3bff inclusive; legacy image builder pads code to 0x3bfe and adds two CRC bytes |
| Boot region | 0x3c00 onward excluded by legacy application builder; fuses and actual boot entry still need confirmation |
| Build | Legacy script uses clang AVR assembler, llvm-objdump and llvm-objcopy |

The previous build toolchain is not currently on the desktop PATH; limited checks of typical installation directories did not locate it. Do not treat the host-native build as an AVR build. No deployable image generated.

## CAN reference findings

- Microchip DS80000179H, section 2: https://ww1.microchip.com/downloads/en/DeviceDoc/80000179H.pdf
- Linux source (pinned): https://linux.googlesource.com/linux/kernel/git/torvalds/linux/+/be762d8b6dd7efacb61937d20f8475db8f207655/drivers/net/can/spi/mcp251x.c
- Historical fix: https://cos.googlesource.com/third_party/kernel/+/cab32f39dcc5b35db96497dc0a026b5dea76e4e7

The previous normal-mode setup uses CANCTRL=0x08 (one-shot), whereas the reference Linux driver uses ordinary normal mode. An aborted/arbitration-lost snapshot is consistent with one-shot mode and does not by itself prove a defective controller. Do not conflate arbitration loss with duplicate response generation. Verify this hypothesis against independent bus observation in controlled conditions. Use the dedicated MCP2515 receive-buffer operation with its automatic flag handling rather than the prior register-read/explicit-clear approach; distinguish genuine physical duplicate frames from queue artifacts. Keep logical submissions and physical transmission observations separate.

## C framing core

Source: core/framing.c; commit 2e0e1ef6bcb4a55bcda0086c189aea494372f865.

Draft frame envelope: 0x7e delimiter, 0x7d escape with XOR 0x20; body version (1), message type (1), little-endian sequence (4), payload length (1), payload (0–32), big-endian CRC-16/CCITT-FALSE (2). Session identity belongs in a future higher-level handshake; not yet implemented. A timeout calls parser reset. The parser has no command dispatch or hardware operations. This draft does not yet define a live wire protocol.

Native test command:

```sh
gcc -std=c99 -Wall -Wextra -Werror -pedantic -fsanitize=address,undefined -DGF01_TEST core/framing.c -o framing-test
./framing-test
```

Observed in the Linux development container:

```
PASS: CRC vector, 100000 framing round trips and corruptions, truncation, overflow, escapes, timeout recovery
```

Tested source SHA-256: 7606fab482c17a7504dfcd26c3352d9da127e876a9d79c163b196a672157b796.

The corruption loop mutates the version byte; this is not exhaustive CRC fault injection. Native sanitizer execution does not prove AVR timing, linker placement, physical CAN behavior, or deployment safety. Next steps are a real AVR toolchain, verified pin/clock/fuse evidence, portable lifecycle implementation, and isolated qualification of the hardware binding. No ECU programming or live transport is enabled.

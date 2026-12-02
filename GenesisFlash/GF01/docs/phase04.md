# Phase 04 — AVR SPI binding and cross-build

## Verified toolchain

Linux development container: Clang 17.0.0, revision 10999b6d034fe318f3d56c83bddb6572593a8bb0, AVR target available. Native GCC available. AVR GNU linker and avr-libc unavailable. Package index refresh failed because DNS resolution was unavailable; LLD 17 rejected the AVR emulation. A complete linked firmware image is therefore still blocked.

## Source and hardware evidence

core/avr_spi.c, commit 02e800b24b4f23e399e983d17ed20fbbf7bfac3f, blob ce9b23899cbf3100144362c746ba2119b5bce169 (verified against tested local file), SHA-256 28fded788b3e5048eac829cde675ed65a58a2aefed247ed0a3f410ee7f48305a.

Register definitions verified against ATmega162 datasheet summary 2513LS–AVR–03/2013, page 9: https://ww1.microchip.com/downloads/en/devicedoc/atmel-2513-8-bit-avr-microntroller-atmega162_datasheet-summary.pdf

Pin assignments remain supported by the previous HW46 assembly, not independently verified continuity. CS is PD5, SPI pins PB4–PB7. The draft binding uses SPI Mode 0, master, CPU clock divided by four (conservative starting point; actual timing not measured). Other port bits are preserved. A bounded polling loop releases CS and disables SPI on timeout or collision; the caller must latch the fault and not retry ambiguous operations. No controller mode changes or CAN command dispatch are implemented.

## Reproduction and observed results

```sh
gcc -std=c99 -Wall -Wextra -Werror -pedantic -fsanitize=address,undefined -DGF01_TEST core/avr_spi.c -o spi-test
./spi-test
clang --target=avr -mmcu=atmega162 -ffreestanding -Os -Wall -Wextra -Werror -c core/avr_spi.c -o avr_spi.o
readelf -h avr_spi.o
llvm-objdump -h avr_spi.o
readelf -r avr_spi.o
```

Native test output: PASS: register masks, mock exchange, bounds, timeout, collision, CS release

Cross-build: ELF32 little endian, Atmel AVR, avr:5, relocatable object; .text 0xa8 (168 bytes), no relocations. Inspection of disassembly confirms SPI and GPIO I/O addresses; the available disassembler did not decode every instruction. The mock register array does not reproduce hardware timing or actual SPI flag semantics.

## Next gates

Obtain a compatible AVR linker/runtime and verify startup, memory layout and boot boundary; integrate passive controller initialization and UART framing; validate resource use and timing; bench qualification. The object requires normal AVR ABI initialization (including zero register and stack). It is not a firmware image and must not be flashed. No physical adapter or ECU operation was performed.

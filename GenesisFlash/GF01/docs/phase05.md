# Phase 05 — C lifecycle and complete module cross-compilation

## Changes

- core/lifecycle.c: commit 121624b0159c5349b7bedc372e74eca67ad6d57b; blob 051d4836a8cf76d87c5deb8fb4986e58b11a46f7; SHA-256 3e48a02823a5a468f78adbe0965d1db5b3cd7fdcf4c89ab1e19b838b6712f8ef.
- core/rx_core.c: commit a6ebd687c42acced579fc13b05ec83527895fa08; blob 40e8ecb20279074c636f1aa5a3bafe14daacc0ff; SHA-256 adda23cdab713d7fde419fdd77768ee39093a41a6377d1da2164e24059731c9c.

The C lifecycle separates accepted tokens, observed logical starts, arbitration events and definite completions. Admission is simulation-only, not hardware arming. A second logical start, stale completion, premature completion or ambiguous completion faults the lifecycle. The sequence is exhausted at UINT32_MAX, requiring a fresh epoch rather than accepting an old token after rollover. Epoch identity is currently RAM-local: a future handshake must protect against reuse across resets. Cumulative counters saturate; per-token state is separate. The receive source no longer includes a host libc header in its freestanding build; test behavior is unchanged.

## Verified results (Linux development container)

Re-ran each native test with GCC, strict warnings and address/undefined-behavior sanitizers; cross-compiled all four C modules using Clang 17. The Git blobs of the two changed sources were checked against the tested local files.

| Module | Native regression | AVR .text bytes |
| --- | --- | ---: |
| framing.c | 100000 round trips and corrupted frames; truncation, overflow, escapes, timeout | 424 |
| rx_core.c | 200000 mock buffer reads; arrival during RX0; extended/remote frame and overflow/failure cases | 1122 |
| avr_spi.c | Register masks, mock exchange, bounds, collision, timeout, CS release | 168 |
| lifecycle.c | 100000 synthetic transactions including 14286 arbitration events; ambiguous completion, stale epoch, duplicate start, sequence exhaustion | 1300 |

Total .text across individual objects: 3014 bytes. This is not linked image size or SRAM usage. The receive object still references memcpy and memset because of compiler-generated aggregate operations; those must be resolved by a verified AVR runtime. The transaction model has no actual TX driver or physical bus verification.

Reproduction from GF01 directory on Linux:

```sh
for src in core/framing.c core/rx_core.c core/avr_spi.c core/lifecycle.c; do
  name=$(basename "$src" .c)
  gcc -std=c99 -Wall -Wextra -Werror -pedantic -fsanitize=address,undefined -no-pie -DGF01_TEST "$src" -o "/tmp/gf01-$name-test" || exit 1
  "/tmp/gf01-$name-test" || exit 1
  clang --target=avr -mmcu=atmega162 -ffreestanding -Os -Wall -Wextra -Werror -c "$src" -o "/tmp/gf01-$name.o" || exit 1
  readelf -SW "/tmp/gf01-$name.o"
done
```

## Blockers and next steps

AVR GNU linker and avr-libc remain unavailable in the current container; LLD reports unknown emulation avr. A desktop PATH and limited common installation-directory check also found no toolchain. Do not package relocatable objects as flash images. Obtain a supported toolchain, validate startup/vector layout and linker map, then integrate a fixed-rate UART and passive controller binding. Physical transmission and programming remain separate, unverified gates.

No physical adapter or ECU changes were performed.

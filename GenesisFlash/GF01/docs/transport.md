# Transport design and upstream review

Date: 2026-12-02. Status: design baseline, not hardware-validated.

## Source review

Primary upstream code inspected:
- Linux MCP251x driver, pinned tree: https://linux.googlesource.com/linux/kernel/git/torvalds/linux/+/be762d8b6dd7efacb61937d20f8475db8f207655/drivers/net/can/spi/mcp251x.c
- Historical repeated-frame fix: https://cos.googlesource.com/third_party/kernel/+/cab32f39dcc5b35db96497dc0a026b5dea76e4e7
- Microchip MCP2515 product documentation and errata index: https://www.microchip.com/en-us/product/mcp2515

The Linux driver separates TX buffer loading from its dedicated request-to-send operation (mcp251x_hw_tx). The historical fix explains why Mode 0 alone is insufficient if software initiates TX by writing TXREQ. The RX path uses dedicated buffer reads for MCP2515, distinguishes the older MCP2510's explicit flag clearing, and rechecks pending RX flags after servicing the first buffer to avoid races. Its interrupt handler serializes access, tracks TX ownership, distinguishes error states and counts overflow.

GF01 will use independently authored code informed by those design principles, not a copied kernel driver. If upstream source is ever incorporated, its license and attribution must be respected.

## Observed failure ledger

HXCB improved startup and read handling but duplicate responses persisted. Identical CCP response payloads with different receive timestamps prove duplicate entries in the adapter's reported batch; they do not prove two physical transmissions. Latest fault reported configuration mode and an aborted/lost-arbitration TX snapshot. Because status may be sampled during fault recovery, order of events and causation remain unknown. No claim that a silicon erratum alone explains the failure.

## Proposed architecture

- Fixed host UART rate (final divisor dependent on board clock verification); no in-session speed switching.
- Bounded framed protocol with version, sequence, length, integrity check, and explicit session identity. Invalid input never initiates CAN traffic.
- One serialized controller owner. Explicit distinction between host acceptance, controller submission, pending, completion and uncertain delivery.
- Independent counters for accepted commands, controller TX starts, completion events, RX-buffer reads, enqueued frames, overflows and faults.
- No application-level retransmission after ambiguous delivery; hardware arbitration behavior must be characterized against independent traffic observation.
- Passive startup; no automatic restoration of active traffic after reset or fault.
- Keep hardware binding, transport state, and ECU protocol separate. Verify pin map, oscillator, boot section, memory budget and LED polarity against actual hardware before generating an installable image.

## Acceptance gates

1. Offline: state-model tests, framing corruption, truncation, duplicate sequence, rollover, reset, queue overflow, and ambiguous completion tests.
2. Bench: build and inspect image boundaries, bootloader preservation, passive startup, sustained loopback, USB reconnect and reset.
3. Independent bus validation: compare physical bus captures with logical submissions, completions and RX counters under load; document faults. Loopback alone does not establish external bus integrity.
4. Vehicle read acceptance: appropriate stationary diagnostic conditions, known ECU identity, repeat read and exact hash equality, no unexplained loss or duplicates.
5. Programming readiness is separate; no writer enabled by transport acceptance alone.

Targets such as 100,000 simulated transactions are acceptance goals, not claimed results.

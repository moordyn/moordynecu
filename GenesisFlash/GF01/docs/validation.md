# Validation log

## 2026-12-02 — initial transport lifecycle model

Executed `python GF01_tx_model.py` on the Windows development desktop before committing the identical source as `model/tx_model.py`.

Observed output:

```
PASS: 100000 synthetic transactions; no extra logical starts
PASS: 32-bit sequence rollover
PASS: uncertain completion and stale-session rejection
PASS: bounded receive queue and overflow fault
MODEL ONLY: hardware, packet parser and physical bus untested
```

Model source commit: 00056bc11ed7e5969e9f16ca2db9dfd1cc1e5fdf.

These are deterministic software assertions, not transmitted CAN frames. They verify the proposed transaction lifecycle in a model. They do not validate the controller silicon, AVR timing, SPI waveforms, protocol framing, board wiring, ECU compatibility, or firmware deployment.

Next: inspect the actual board binding and legacy build artifacts, establish a pinned AVR toolchain and memory layout, implement and test the portable C core and framed-parser layer, and build a non-deployable candidate before hardware qualification. No physical adapter or ECU changes were performed during this milestone.

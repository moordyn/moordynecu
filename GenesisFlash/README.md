# GenesisFlash

Development workspace for GenesisFlash Studio and its remote Windows vehicle agent (V4).

## Scope
- Reuse the tested HXC5 USB/CAN transport and existing read-only ECU diagnostic engine.
- Keep local/standalone operation and V3 as a fallback.
- Execute vehicle operations on the agent; use authenticated encrypted transport for desktop controls, progress, logs and verified backup transfers.
- Default to simulation; require explicit confirmation for live stationary, ignition-on/engine-off diagnostics.
- Serialize adapter access, keep passive capture listen-only, and retain local job records if the client disconnects.
- ECU programming is not implemented or authorized. Live ROM readback remains experimental until validated on the target vehicle.

## Planned layout
`src/` — agent, Studio, shared protocol and transport code

`tests/` — simulation, remote API, recovery and packaging tests

`docs/` — deployment, protocol and vehicle validation notes

Do not commit credentials, signing keys, tokens, VIN-bearing traces, proprietary ECU images, or vehicle backups to this public repository.

## Baseline
GenesisFlash V3 runtime simulation passed; HXC5/WinUSB adapter test passed five consecutive times on the Windows laptop. Remote V4 implementation and real-vehicle validation remain pending.

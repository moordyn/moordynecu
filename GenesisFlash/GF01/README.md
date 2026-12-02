# GenesisFlash GF01

Clean transport rewrite for the 2012 BK1 Genesis Coupe 2.0T automatic / SIM2K-141 research project. This is a separate workstream within the existing GenesisFlash workspace; existing Studio, rusEFI and transmission research are not replaced.

## Goal and scope

A repeatable, authorized read / offline edit / calibration-only programming / stock restoration workflow. First target is a dependable CAN diagnostic transport using existing ATmega162 + FT232RQ + MCP2515 hardware. No new hardware purchases are planned, but independent bus observation and a recoverable bench setup are still required for hardware acceptance. K-line is deferred; support on this exact ECU is not established.

## Current status (2026-12-02)

- A 117,760-byte calibration read and matching calculated CVN were obtained in the prior lab work; independent repeat and complete backup are outstanding.
- Two application probes succeeded. The most recent HXCB run committed 9,000 bytes at approximately 345 B/s, then stopped on a transmission fault. These results are reported lab observations, not GF01 tests.
- Full 2 MiB ROM, exact target flash geometry, supported programming access and recovery are not verified.
- GF01 is initially a specification and offline simulation. No adapter image or ECU writer is released or authorized by this commit.

## Layout

- docs/transport.md — upstream reference review, requirements and acceptance gates.
- docs/roadmap.md — evidence ledger, ordered work, programming research boundaries.
- model/tx_model.py — offline transport-state contract and regression checks.

Run the offline model with Python 3: `python model/tx_model.py`. It does not import USB/CAN libraries or open hardware.

## Safety and repository hygiene

Default to simulation and passive monitoring. Active vehicle diagnostics only in appropriate stationary diagnostic conditions; programming remains disabled until verified supported access, correct image/geometry, stable supply, independent transport validation, and recovery are demonstrated. Never replay ambiguous programming requests. Do not defeat access restrictions or vehicle safety interventions.

This repository is public. Do not commit proprietary firmware, vehicle backups, VIN-bearing logs, secrets or local credentials. Keep original images immutable in the private lab and publish only sanitized evidence, original source, and references.

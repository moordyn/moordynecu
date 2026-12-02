# Read / edit / restore roadmap

## Why CAN first

Commercial capability references:
- https://ecutools.eu/chip-tuning/bitbox/kia-hyundai-petrol-can/
- https://ecutools.eu/odometrs/mdflasher/copy/license-91-hyundai-kia-siemens-sim2k-ecu-bench-obd-ii/

These describe full-flash read and calibration-area writing for SIM2K-141 family over CAN. They establish that such products advertise the capability, not the exact protocol, credentials or compatibility of this target version. No vendor binary or private implementation has been examined here. Prior lab CAN diagnostic reads are stronger evidence for our hardware than untested K-line support.

## Ordered work

| Stage | Deliverable | Status |
| --- | --- | --- |
| 0 | Preserve evidence and establish architecture | Started |
| 1 | Portable transport state model and tests | Initial model |
| 2 | Verify board mapping and build clean adapter application | Pending |
| 3 | Bench and independent bus qualification | Pending |
| 4 | Repeat calibration read; supported full-image read | Partial legacy evidence |
| 5 | Offline map validation, diff and checksum verification | Partial legacy evidence |
| 6 | Document supported authorized programming and restoration requirements | Research only |
| 7 | Controlled restoration and readback verification | Blocked |
| 8 | Release read/edit/restore workflow | Blocked |

## Evidence distinctions

The previous calibration checksum calculation matched the reported ECU CVN. That is not a proof of complete flash coverage. Partial application data and an older reference ROM do not establish the exact current software layout. Do not substitute a reference ROM for the actual target backup or assume commercial flash capability proves the current CCP session can write.

Programming research should prioritize public service documentation, supported tools, and authorized recovery options. Document access refusals as boundaries, not as invitations to bypass protections. Do not implement or enable a live programming path before the exact ECU, image, geometry, supply, and recovery requirements are established and explicitly approved.

The offline editor may be developed independently using synthetic fixtures and validated map definitions; it must preserve non-target bytes and safety interventions. No tune artifact is marked flashable until these gates pass.

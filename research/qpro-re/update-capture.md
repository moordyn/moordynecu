# JP6 protocol update capture audit

Source: user-supplied LatestCapture.pcapng. Only target USB VID:PID 0471:114A traffic inspected; unrelated peripherals ignored. Offline analysis, no USB commands issued.

## Results

- 464,224 parsed USB records; target (interface 0, bus 1, device 15): 69,224 records.
- 32,775 outbound and 1,827 inbound 64-byte interrupt reports.
- 1,527 logical requests and 1,527 logical responses; all additive checksums valid; one response per request; no incomplete messages.
- Multi-report framing uses logical length, not a new header in each report. Outbound report padding can contain nonzero residual bytes, which are outside the checksum.
- 131 complete file uploads, 554 data blocks, 2,002,298 payload bytes. All lengths and recorded CRC32 values match independently reconstructed data.
- 86 Test PRT files, 9 Protocol PRT files, 36 Protocol DAT files.
- No manager.mng, no D0/D1/D2 application-update exchange. Firmware query at packet 5800: boot mode 00, HW 0643, SW 0200. Queries at 23603 and 436735: application mode 11, HW 0643, SW 0211, unchanged.
- PRT entropy range 7.963–7.994 bits per byte, compatible with compressed or encrypted payloads; not established as directly disassemblable ARM code.

## Conclusion
The console updated the protocol library, not the application manager. The capture validates large USB transfer framing but does not contain a verified executable manager or internal flash backup. Do not treat this as a recovery image. Next: inspect the updated console cache for a legitimate manager.mng image or matching vendor recovery package; investigate documented recovery and installation options before any custom firmware upload. Genesis Coupe read-first scope remains unchanged.

No raw capture, proprietary files, device-specific identifiers or firmware payloads committed.

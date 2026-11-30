# Manager structure: held-out statistical audit

Reopened Manager.mng (SHA256 dec754384a7be4837c469ea259e9b9177aca5f839b534516e384508be7736e1e) and PF0152.PRT. Manager payload: 361520 bytes, 72304 five-byte groups. No USB I/O.

- Histogram heterogeneity (Pearson chi-square/df) at period 5: Manager 15.3582, PF0152 0.9856. At period 10: 7.4333 and 0.9766. The PRT does not show the same periodicity.
- Within each of four trailing byte positions, compare 256-bin conditional histograms for first byte k and k+128, k=0..127. Mean Pearson correlation by position: 0.693982, 0.698596, 0.683950, 0.693878. Adjacent unmatched-class controls: -0.012172, -0.015260, -0.003264, -0.011261. Strong evidence for a shared statistical class indexed by the low seven bits of the first byte; high bit function unknown.
- Fit per-class, per-lane modal values on even records only; XOR-normalize the odd records (36152 independent held-out observations). Raw zero rates 0.409%, 0.293%, 0.221%, 0.349%; normalized zero rates 6.929%, 7.090%, 6.550%, 6.578%. The statistical relationship generalizes to held-out records, but this normalization is NOT a verified decoder.
- Held-out normalized records containing 0/1/2/3/4 zero bytes: 26649/9194/307/2/0. Across full sample 72141 distinct normalized four-byte groups out of 72304. ARM AL-condition nibble frequency 6.19–6.67% across lanes; no clear fixed ARM instruction ordering. Further exploratory histogram alignment did not establish executable code.
- No validated firmware decoding, memory map, USB RAM execution or recovery procedure. Avoid installing speculative payloads. A second legitimate manager revision or supported device-side readback would provide substantially stronger independent evidence. Public Powergate search found no verified firmware decoder.

No vendor payloads, guessed keys or candidate executable images committed. Original user device unchanged by this analysis.

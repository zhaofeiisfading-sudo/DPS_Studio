# TASK-044 Production GUI verification

Baseline `main` at `705395e16ae60312721410c6edb373cd1278aaf9`.

- Real-file replacement from `20260607.csv` to `20260701.csv` fits both raw axes immediately. Channel selection refits voltage independently of the time zoom.
- Quick Analysis reaches Step 3 on CSV and DAT inputs, including when it starts with an empty workspace. The CLI and GUI share band retry and the display curve. The STFT-only workflow still opens Step 2 for manual boundaries.
- `20260607.csv` channel 2 has 218 pre-event display samples at 0.0 m/s. `20201210m.dat` selected the same 0.20 GHz cutoff as the CLI and recovered 279 of 307 measured frames. The two shots' GUI display traces match their CLI CSVs point for point.
- The 29 protected raw/config files match the preflight SHA-256 inventory. The current and TASK-043 raw/gated velocity CSVs match byte for byte for the two paired comparisons.
- The full suite passed all 1,082 tests. Ruff, strict mypy and repository hygiene passed. The English resource compiled 973 translations with 0 unfinished.

The [Coordinator report](../../../artifacts/task044/codex_report.md) links the five reviewed Chinese screenshots, check logs and capture measurements.

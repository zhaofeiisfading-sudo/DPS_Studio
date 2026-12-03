# TASK-044 Production GUI verification

Baseline `main` at `705395e16ae60312721410c6edb373cd1278aaf9`.

- Real-file replacement from `20260607.csv` to `20260701.csv` fits both raw axes immediately. Channel selection refits voltage independently of the time zoom.
- Quick Analysis reaches Step 3 on CSV and DAT inputs, including when it starts with an empty workspace. The CLI and GUI share band retry and the display curve. The STFT-only workflow still opens Step 2 for manual boundaries.
- `20260607.csv` channel 2 has 218 pre-event display samples at 0.0 m/s. `20201210m.dat` selected the same 0.20 GHz cutoff as the CLI and recovered 279 of 307 measured frames. The two shots' GUI display traces match their CLI CSVs point for point.
- The 29 protected raw/config files match the preflight SHA-256 inventory. The current and TASK-043 raw/gated velocity CSVs match byte for byte for the two paired comparisons.
- The full suite passed all 1,082 tests. Ruff, strict mypy and repository hygiene passed. The English resource compiled 973 translations with 0 unfinished.

The [Coordinator report](../../../artifacts/task044/codex_report.md) links the five reviewed Chinese screenshots, check logs and capture measurements.

---

## Windows Re-Build, Frozen Smoke & In-Place `v0.2.2` Release Closeout

- **Local Git Commits (`main`, not pushed)**:
  - Code & tests: `6bd019b89fc4d7d12e3a9dd072d935925eda88b6` (23 files)
  - Pre-packaging verification report: `d2c7aec63b26fb755a79e3c5d21a18a7408e0ec0`
  - Rollback anchor `v0.2.1` tag & `backup/v0.2.1` branch intact at `32b3414f610164eec5e6b9ecf301f94f01b9451c`; `v0.2.1` ZIP and setup executable verified untouched.
- **Frozen Runtime & Installer Build (`build/task044_windows_installer/`)**:
  - `onedir_verification/report.json`: `exit_code: 0`, `0.2.2`, `analysis_smoke: PASS`, `packaged_files_unchanged_after_execution: true`, `5/5` GUI scenarios `PASS`, frozen CLI `pdv 0.2.2` continuous parity verified (`pdv_channel_1` `620` rows `d0777e9f...`, `pdv_channel_2` `620` rows `c11f94fb...`), all 6 `velocity_display.csv` exports have `620` rows / `0` empty / `0` non-finite.
  - Inno Setup (`iscc.log`): `Successful compile (69.031 sec)`, PE `FileVersion: 0.2.2.0` / `ProductVersion: 0.2.2` / `ProductName: PDV Studio`; `verify_installer()` halted cleanly at its HKCU collision safety guard preserving live `D:\apps\PDV Studio`.
  - Frozen `.bat` smoke (`一键分析_1550nm_LiF_0度.bat` on `synth_a.csv` + `synth_b.dat`): exit `0`, both `velocity_display.csv` `620` rows / `0` empty / `0` non-finite.
- **Published In-Place `v0.2.2` Deliverables (`release/`)**:
  - `release/PDV-Studio-Setup-x64.exe`: `74,277,117` bytes, SHA-256 `695864f0ea3d0798b765f5ad05f5f22289db81c3fa53316126cf3e20c90c43a5`, Authenticode `NotSigned` (`.sha256` updated).
  - `release/PDV_Studio_v0.2.2_Windows.zip`: `75,109,763` bytes, SHA-256 `ca9ebb4f6a6801d55616a1cc513b6065d9cf2dc9963ebbe2625640dea017a10c`, `testzip() == None`, 5/5 member checksums verified:
    - `PDV_Studio_v0.2.2/PDV-Studio-Setup-x64.exe`: `74,277,117` bytes (`695864f0ea3d0798b765f5ad05f5f22289db81c3fa53316126cf3e20c90c43a5`)
    - `PDV_Studio_v0.2.2/说明书.pdf`: `1,606,625` bytes (`dcb52b4c8a822b9cc57b4a79207bdd87617770b61cff62a0fd8e103f5c2cdd4c`)
    - `PDV_Studio_v0.2.2/README_for_agent.md`: `7,031` bytes (`17abd6ff21710227ed5e0be2b324d2426a14cb958ee328b7205f4b8d4d49b48e`)
    - `PDV_Studio_v0.2.2/一键分析_1550nm_LiF_0度.bat`: `4,111` bytes (`44b157b9abd2633bfeffecd4916bf866ad7168e59d02310b93bdd87a0b08aeae`)
    - `PDV_Studio_v0.2.2/一键分析_1550nm_无窗口_0度.bat`: `4,118` bytes (`d74e8ba44a85d4135cfbd9c4ba26b386d70343db604f0b33b9c6ad25516a8d91`)
- **Integrity & Hygiene**: `27/27` `data/raw/` files SHA-256 unchanged; `check_repo_hygiene.py` exit `0` (`unexpected_root: []`, `tracked_generated: []`, `large_tracked: []`, `duplicate_packages: []`, `raw_copies_in_artifacts: []`).


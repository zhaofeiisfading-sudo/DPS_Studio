# TASK-043 Verification Report (`PDV Studio v0.2.2` In-Place Polish & Repackage)

## 1. Scope, Sequential Multi-Agent Execution & Rollback Anchor

- **Repository**: `d:\Code\Python_Projects\DPS_Studio` (Production checkout, branch `main`)
- **Rollback Anchor (Preserved Intact)**:
  - Annotated tag `v0.2.1` & branch `backup/v0.2.1` -> `32b3414f610164eec5e6b9ecf301f94f01b9451c`
  - `release/PDV_Studio_v0.2.1_Windows.zip` (`75,001,441` bytes, SHA-256 `f750f9440a37762c1029549a5654eeb24d32c0fa32f2fd38a21224bc1034a9e7`) and `release/PDV_Studio_v0.2.1_Windows/PDV_Studio_v0.2.1/PDV-Studio-Setup-x64.exe` (`74,169,483` bytes, SHA-256 `3a8e9bcd70565c22b21c5969fa4e535e0a1d7b03fdcf8e2e385e24a88cfec079`) verified unchanged.
- **Sequential Single-Writer Execution**:
  - **Stage 1 (Backend/Core/CLI — Codex CLI `gpt-6.2-sol`, `xhigh`)**:
    - Restored plain STFT (`detrend=False`, `detrend_applied=False`) as the default across core/CLI/portable-reference, with opt-in per-window demean (`detrend=True` / `--stft-detrend`).
    - Decoupled whole-waveform DC removal (`SignalPreprocessingConfig.demean: bool = False`, `--preprocess-demean`) orthogonally from `PreprocessFilterType` (`highpass`/`lowpass`/`bandpass`/`remove_sinusoid`, with legacy `DEMEAN` kept backward-compatible).
    - Tuned `build_display_velocity_curve()` (`src/dps_studio/core/export/bundle.py`) under default plain STFT with 0 Hz complex DC-sidelobe leakage exclusion (`dc_leakage_intervals`) while preserving `velocity_raw.csv` and `velocity_gated.csv` byte-identically.
  - **Stage 3 (Frontend/GUI/Translations — Claude Code CLI `claude-opus-5-5`, `high`)**:
    - Upgraded visual system (`styles.py`, `plot_chrome.py`) to layered cool-gray instrument surfaces (`#E6EAEF` / `#F7F9FB`), metallic-white bevel tactile secondary buttons, and Deep Instrument Navy Blue primary buttons & active step pills (`#28528C -> #16335E`, removing `#18181B` pure black buttons/pills and ghost corridor buttons).
    - Wired independent `去直流均值` (`preprocessDemeanCheck`) and `STFT 去均值` (`stftDetrendCheck`, default unchecked) toggles decoupled from `滤波类型` (`无`/`高通`/`低通`/`带通`/`去正弦`), with debounced immediate live application & automatic STFT/result refresh (coalescing edits while busy; redundant `应用预处理` button hidden).
    - Reduced UI copy and visual clutter across Steps 1–4 (compact 2-column grids, short instrument labels, `0.0°` compact angle display, valid-state banners & redundant status lines hidden while keeping warnings/errors visible, concise plot footers with tooltips).
    - Updated `pdv_studio_en.ts` and compiled `pdv_studio_en.qm` (`974` finished, `0` unfinished).
  - **Coordinator (Antigravity)**: Audited 7 real-data backend plots & 5 `zh_CN` GUI screenshots, synced `RELEASE_NOTES_0.2.2.md` / `USER_QUICK_START.md` / `README_for_agent.md` / `.agents/skills/pdv-studio/SKILL.md`, verified full static & test gates, committed locally, and re-packaged `v0.2.2` in-place.

---

## 2. Static Checks & Full Test Suite (Post-All Edits)

Executed with `D:\miniconda3\envs\dps-studio\python.exe -B`, `OPENBLAS_NUM_THREADS=1`, `OMP_NUM_THREADS=1`:

- **Ruff**: `All checks passed!` (exit `0`)
- **Mypy (`--strict` on `src/dps_studio`)**: `Success: no issues found in 106 source files` (exit `0`)
- **Pytest (`tests`, full non-GUI + GUI suite)**: **`1078 passed in 198.54s (0:03:18)`** (0 failed, 0 skipped; log at `artifacts/task043/pytest_full.log`)
- **Qt Translations**: `pyside6-lrelease` -> `974` finished, `0` unfinished

---

## 3. Real-Data Display Verification & `zh_CN` GUI Visual Checks

- **9-Waveform / 13-Channel Real-Data Batch (`artifacts/task043/display_checks/`)**:
  - `8,995` finite in-window cells in `velocity_display.csv`, `0` blanks, `0` non-finite cells; all `3,083` pre-onset display cells are `0.0`.
  - `20260607.csv` `pdv_channel_2`: onset `554.667454 µs`; all `208` pre-onset frames within `554.0–554.7 µs` stay at `0.0` (eliminating demeaned pre-onset noise burst).
  - Visually inspected all 7 comparison PNGs (`20201210m.png`, `20201211m.png`, `20201214m.png`, `20260607.png`, `20260630-1.png`, `20260630-2.png`, `20260701.png`): trailing DC plateaus and spikes cleanly suppressed while raw/gated exports remained byte-identical.
- **5 `zh_CN` Real-Data GUI Screenshots (`1280×780`, `artifacts/task043/screenshots/`)**:
  - `01_step1_raw_preproc.png`, `02_step2_spectrogram.png`, `03_step2_ridge_ch2.png`, `04_step3_velocity_ch2.png`, `05_step4_export.png`: visually verified tactile physical buttons, deep-navy primary actions & active step pill, compact 2-column grids, decoupled `去直流均值` & `STFT 去均值`, concise `0.0°` angle, clean Step 3/4 sidebars without redundant banners, and concise ridge quality footer (`可信 379/620 (61.1%)`).

---

## 4. Local Commit, Windows Re-Build, Smoke Test & In-Place Release Closeout

- **Local Code/Tests/Docs Commit**: `main` at `7157e091da8d80a78c8202d79e543ff478e04678` (37 files; **not pushed**).
- **Windows Frozen Build & Onedir Verification** (`build/task043_windows_installer/`):
  - `onedir_verification/report.json`: `exit_code: 0`, `startup.version: "0.2.2"`, `startup.gui_version: "0.2.2"`, `analysis_smoke: "PASS"`, `packaged_files_unchanged_after_execution: true`.
  - **5 / 5 `gui_workflows` `PASS`** (`zh_CN` 1366×768 @ 1.0 ×2, 1440×900 @ 1.5; `en` 1366×768 @ 1.25, 1024×640 @ 2.0).
  - Frozen CLI parity (`pdv 0.2.2`): `pdv_channel_1` (`620` rows, `d0777e9f...`) & `pdv_channel_2` (`620` rows, `c11f94fb...`); all 6 `velocity_display.csv` files under `onedir_verification/` have `620` rows, `0` empty, `0` non-finite.
  - Inno Setup (`iscc.log`): `Successful compile (60.140 sec)`, PE `FileVersion: 0.2.2.0` / `ProductVersion: 0.2.2` / `ProductName: PDV Studio`; `verify_installer()` halted cleanly at its HKCU safety guard so the live user install (`D:\apps\PDV Studio`) was left untouched.
- **Frozen `.bat` Launcher Smoke Test** (`artifacts/task043/bat_batch_smoke/input_mix/{synth_a.csv,synth_b.dat}`):
  - Exit code `0`; both `synth_a/velocity_display.csv` and `synth_b/velocity_display.csv` verified (`620` rows each, `empty=0`, `nonfinite=0`).
- **In-Place Published `v0.2.2` Deliverables (`release/`)**:
  - `release/PDV-Studio-Setup-x64.exe`: `74,267,163` bytes, SHA-256 `9f8b5a0f97072486db7bc5bd0523892f70a2471cc9f6e9aa3b767ef370bf506d` (`.sha256` updated).
  - `release/PDV_Studio_v0.2.2_Windows.zip`: `75,099,981` bytes, SHA-256 `4bd85696f65ff015bd0e7f2082329e585741fcd54251b60a5790d885f0324676`, `testzip()` passed (`None`), 5/5 member checksums verified:
    - `PDV_Studio_v0.2.2/PDV-Studio-Setup-x64.exe`: `74,267,163` bytes (`9f8b5a0f97072486db7bc5bd0523892f70a2471cc9f6e9aa3b767ef370bf506d`)
    - `PDV_Studio_v0.2.2/说明书.pdf`: `1,606,625` bytes (`dcb52b4c8a822b9cc57b4a79207bdd87617770b61cff62a0fd8e103f5c2cdd4c`)
    - `PDV_Studio_v0.2.2/README_for_agent.md`: `7,031` bytes (`17abd6ff21710227ed5e0be2b324d2426a14cb958ee328b7205f4b8d4d49b48e`)
    - `PDV_Studio_v0.2.2/一键分析_1550nm_LiF_0度.bat`: `4,111` bytes (`44b157b9abd2633bfeffecd4916bf866ad7168e59d02310b93bdd87a0b08aeae`)
    - `PDV_Studio_v0.2.2/一键分析_1550nm_无窗口_0度.bat`: `4,118` bytes (`d74e8ba44a85d4135cfbd9c4ba26b386d70343db604f0b33b9c6ad25516a8d91`)
- **Raw Data & Hygiene Closeout**:
  - `27/27` files under `data/raw/` match `artifacts/task043/raw_hashes_before.json` exactly.
  - `check_repo_hygiene.py --json` (`artifacts/task043/hygiene_after.json`): exit `0`, `unexpected_root: []`, `tracked_generated: []`, `large_tracked: []`, `duplicate_packages: []`, `raw_copies_in_artifacts: []`, only the 5 historical `task029`–`task031` `misplaced_packages`.

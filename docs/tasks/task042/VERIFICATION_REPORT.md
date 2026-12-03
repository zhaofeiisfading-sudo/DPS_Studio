# TASK-042 Verification Report (`PDV Studio v0.2.2` Re-Engineered & Re-Packaged)

## 1. Task Scope, Collaboration Architecture & Rollback Anchor

- **Repository**: `d:\Code\Python_Projects\DPS_Studio` (Production checkout, branch `main`)
- **Pre-Task `v0.2.1` Rollback Anchor (Preserved Intact)**:
  - Annotated Tag `v0.2.1` -> `32b3414f610164eec5e6b9ecf301f94f01b9451c`
  - Branch `backup/v0.2.1` -> `32b3414f610164eec5e6b9ecf301f94f01b9451c`
  - Prior `v0.2.2` baseline before `TASK-042`: `8fc398975e563418f1be1b3cf90b6840497e9515`
  - Rollback command if needed: `git checkout v0.2.1` or `git reset --hard v0.2.1`
- **Multi-Agent Execution (Single-Writer Sequential Handoff)**:
  - **Stage 1 (Backend/Core/Algorithms — Codex CLI `gpt-6.2-sol`, `xhigh`)**: Universal per-window demeaned STFT across all modes; optimized `velocity_display.csv` (`build_display_velocity_curve()`) matching manual fine-bounded behavior without sacrificing `velocity_raw.csv` or `velocity_gated.csv` honesty.
  - **Stage 3 (Frontend/GUI/UI Redesign — Claude Code CLI `claude-opus-5-5`, `xhigh`)**: Removed `四视图` (`OverviewQuadView`) + fixed tab-jump on search-band drag; upgraded manual boundary editing into persistent vertex-adjust mode (`draw` vs `adjust` vs `redraw`); fixed dual-channel `频谱脊线`/`速度曲线` visibility & automatic-result fallback; removed duplicate checkbox icons & noisy plot/enum clutter; applied Apple / Claude Code minimalist neutral/obsidian desktop styling & updated `pdv_studio_en.qm` (`909` finished translations).
  - **Coordinator (Antigravity)**: Verified backend/frontend gates, inspected real-data plots & `zh_CN` UI screenshots, polished `BatchAnalysisDialog` progress bar text visibility and `RidgeView`/`VelocityView` status-bar channel sync, updated documentation, ran final verification, and re-packaged Windows `v0.2.2`.

---

## 2. Static Checks & Full Test Suite (Post-Final Code/Doc Edits)

Executed with explicit Python 3.12 (`D:\miniconda3\envs\dps-studio\python.exe -B`), `OPENBLAS_NUM_THREADS=1`, `OMP_NUM_THREADS=1`:

- **Ruff**:
  `D:\miniconda3\envs\dps-studio\python.exe -B -m ruff check --cache-dir artifacts\task042\ruff_cache src tests scripts\build\build_windows_installer.py`
  -> `All checks passed!` (exit `0`)
- **Mypy (`--strict`)**:
  `D:\miniconda3\envs\dps-studio\python.exe -B -m mypy --strict --cache-dir artifacts\task042\mypy_cache src\dps_studio`
  -> `Success: no issues found in 106 source files` (exit `0`)
- **Pytest (Full Suite — GUI + Non-GUI)**:
  `D:\miniconda3\envs\dps-studio\python.exe -B -m pytest -q -o cache_dir=artifacts\task042\pytest_cache --basetemp=artifacts\task042\pytest_tmp tests`
  -> **`1062 passed in 186.54s (0:03:06)`** (0 failed, 0 skipped; log saved at `artifacts/task042/pytest_post_polish.log`)
- **Qt Translation Compilation**:
  `pyside6-lrelease` on `src/dps_studio/gui/translations/pdv_studio_en.ts` -> `Generated 909 translation(s) (909 finished and 0 unfinished)`

---

## 3. Real-Data Backend & `zh_CN` GUI Visual Verification

- **Real-Data Demeaned STFT & Display Export (`artifacts/task042/display_checks/`)**:
  - Verified across 9 raw waveforms / 13 channels (`20260607.csv`, `20260630-1.csv`, `20260630-2.csv`, `20260701.csv`, `20201210m.dat`, `20201211m.dat`, `20201214m.dat`, `20231019-ch1.dat`, `20221017a.dat`): `8,995` finite in-window display cells and `0` blanks (`summary.json`).
  - Visually inspected all 7 comparison PNGs (`20201210m.png`, `20201211m.png`, `20201214m.png`, `20260607.png`, `20260630-1.png`, `20260630-2.png`, `20260701.png`): confirmed elimination of `0 GHz` DC strip, suppression of trailing `~36.77 m/s` DC plunges and outlier spikes (`20201210m` trailing max step dropped `1,461.1 -> 7.9 m/s`, `20201211m` `2,189.5 -> 0 m/s`), while `velocity_raw.csv` and `velocity_gated.csv` preserve original semantics.
- **`zh_CN` Real-Data GUI Screenshots (`artifacts/task042/screenshots/`)**:
  - `01_raw_step1.png` (`20201210m.dat` Step 1): clean neutral Apple/Claude card chrome, segmented step bar, readable typography.
  - `02_spectrogram_manual.png` (`20201210m.dat` Step 2 demeaned STFT + adjust mode): no bright `0 GHz` baseband strip, no `显示定义` clutter, no `四视图` tab, clear orange active boundary handles + separate `重绘` buttons.
  - `03_ridge_dual_ch2.png` (`20260607.csv` Step 2 `频谱脊线`): switching to `pdv_channel_2` automatically renders `自动结果` with concise quality footer (`正式可信帧 384 / 620 (61.9%) · 工作脊线覆盖 100.0%`).
  - `04_velocity_dual_ch2.png` (`20260607.csv` Step 3 `速度曲线`): `pdv_channel_2` curve + `±1σ` band, single-box checkboxes (`□ 显示诊断曲线   ☑ ±1σ 不确定度`), bottom status bar synchronized (`通道: pdv_channel_2`).
  - `05_batch_dialog.png`: `BatchAnalysisDialog` clean hairline group boxes and sleek `4px` progress track without clipped `0%` text.

---

## 4. Windows Re-Build, Frozen Smoke, Release Packaging & Hygiene Closeout

### 4.1 Local Git State & Rollback Anchor

- **Branch / Code+Docs+Tests Commit**: `main` at `650f32f731cd4f936b4195bee72c82ce8effd902` (44 changed/new files committed locally prior to Windows packaging; **not pushed**).
- **Rollback Anchor Intact**: annotated tag `v0.2.1` and branch `backup/v0.2.1` both remain pinned to `32b3414f610164eec5e6b9ecf301f94f01b9451c`; `release/PDV_Studio_v0.2.1_Windows.zip` (`75,001,441` bytes, SHA-256 `f750f9440a37762c1029549a5654eeb24d32c0fa32f2fd38a21224bc1034a9e7`) and `release/PDV_Studio_v0.2.1_Windows/PDV_Studio_v0.2.1/PDV-Studio-Setup-x64.exe` (`74,169,483` bytes, SHA-256 `3a8e9bcd70565c22b21c5969fa4e535e0a1d7b03fdcf8e2e385e24a88cfec079`) verified unchanged.

### 4.2 Windows Frozen Build & Onedir Verification

- **Command**: `build_windows_installer.py --output-root build\task042_windows_installer --release-root release\_staging_task042 --analysis-smoke-input data\raw\20260607.csv` (with `OPENBLAS_NUM_THREADS=1`, `OMP_NUM_THREADS=1`).
- **Onedir Runtime Verification** (`build/task042_windows_installer/onedir_verification/report.json`):
  - `exit_code: 0`, `startup.version: "0.2.2"`, `startup.gui_version: "0.2.2"`, `startup.analysis_smoke.status: "PASS"`.
  - `packaged_files_unchanged_after_execution: true`.
  - **5 / 5 GUI workflow scenarios `PASS`**: `zh_CN` (`1366x768 @ 1.0 DPR` x2, `1440x900 @ 1.5 DPR`) and `en` (`1366x768 @ 1.25 DPR`, `1024x640 @ 2.0 DPR`).
  - **Frozen CLI parity**: `cli.version == "pdv 0.2.2"`, `continuous_csv_parity` verified for `pdv_channel_1` (`620` rows, SHA-256 `37904ab0c473b2c92b2ed410f1b74291674ae6aa9167fee4f0b0f29af3913a66`) and `pdv_channel_2` (`620` rows, SHA-256 `4fd3f4abd29937f2409c723f5a87261a0ec4a953685f2a006edc461e28375311`), outputting the 5-file bundle (`run_summary.json`, `spectrogram_ridge.png`, `velocity_display.csv`, `velocity_gated.csv`, `velocity_raw.csv`).
  - All 6 `velocity_display.csv` exports under `onedir_verification/` contain `620` rows with `0` empty cells and `0` non-finite cells.
- **Inno Setup Compiler** (`build/task042_windows_installer/iscc.log`):
  - `Successful compile (62.922 sec)` -> `PDV-Studio-Setup-x64.exe` (`74,255,605` bytes; PE `FileVersion: 0.2.2.0`, `ProductVersion: 0.2.2`, `ProductName: PDV Studio`).
  - As expected on this machine, `verify_installer()` halted cleanly at its HKCU collision safety guard (`RuntimeError: A current-user installation already owns HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\{8D6E4A72-5C39-4E91-9B1A-4D2F7A8C0200}_is1`) so the user's live `D:\apps\PDV Studio` (`v0.2.1`) installation was left untouched.

### 4.3 Frozen `.bat` Launcher Mixed-Format Batch Smoke Test

- Executed frozen launcher `build/task042_windows_installer/dist/PDV_Studio_v0.2.2/launchers/一键分析_1550nm_LiF_0度.bat` against synthetic multi-format directory `artifacts/task042/bat_batch_smoke/input_mix` (`synth_a.csv`, `synth_b.dat`).
- Exit code `0`; `batch_summary.json` reports `software_version: "0.2.2"`, `pattern: "*.csv;*.dat;*.txt"`, `total: 2`, `succeeded: 2`, `failed: 0`.
- Both `synth_a/velocity_display.csv` and `synth_b/velocity_display.csv` passed inspection (`620` rows each, `empty=0`, `nonfinite=0`).

### 4.4 Published `v0.2.2` Release Deliverables & Checksums

- **Installer**: `release/PDV-Studio-Setup-x64.exe`
  - Size: `74,255,605` bytes
  - SHA-256: `242dc5148d0f7cac4bbb9e6a252b427e0c94ac9ee4f22b7d75b116b72680169d` (checksum file: `release/PDV-Studio-Setup-x64.exe.sha256`)
  - Authenticode: `NotSigned`
- **Release ZIP Archive**: `release/PDV_Studio_v0.2.2_Windows.zip`
  - Size: `75,088,596` bytes
  - SHA-256: `ede35e06d428e5e700659305dbe71b03127d8a045af075b2ad1fa55d7f46dcea`
  - Integrity: `zipfile.testzip()` returned `None` (`PASS`), zero staging zips or setup installers remain under `build/task042_windows_installer/`.
  - Verified archive members (5/5 size + SHA-256 exact match):
    - `PDV_Studio_v0.2.2/PDV-Studio-Setup-x64.exe`: `74,255,605` bytes (`242dc5148d0f7cac4bbb9e6a252b427e0c94ac9ee4f22b7d75b116b72680169d`)
    - `PDV_Studio_v0.2.2/说明书.pdf`: `1,606,625` bytes (`dcb52b4c8a822b9cc57b4a79207bdd87617770b61cff62a0fd8e103f5c2cdd4c`)
    - `PDV_Studio_v0.2.2/README_for_agent.md`: `6,831` bytes (`9a1063ddd5cd7cf3e3fe706ef97180f8816d453191a0ab0cd456aa64a3207ca1`)
    - `PDV_Studio_v0.2.2/一键分析_1550nm_LiF_0度.bat`: `4,111` bytes (`44b157b9abd2633bfeffecd4916bf866ad7168e59d02310b93bdd87a0b08aeae`)
    - `PDV_Studio_v0.2.2/一键分析_1550nm_无窗口_0度.bat`: `4,118` bytes (`d74e8ba44a85d4135cfbd9c4ba26b386d70343db604f0b33b9c6ad25516a8d91`)

### 4.5 Raw Data & Repository Hygiene Closeout

- **Raw Data Integrity**: `27/27` files in `data/raw/` match `artifacts/task042/raw_hashes_before.json` byte-for-byte.
- **Repository Hygiene** (`scripts/maintenance/check_repo_hygiene.py --json` -> `artifacts/task042/hygiene_after.json`):
  - Exit code `0`: `unexpected_root: []`, `tracked_generated: []`, `large_tracked: []`, `duplicate_packages: []`, `raw_copies_in_artifacts: []`, `misplaced_packages` limited strictly to the 5 historical `task029`–`task031` build zips.


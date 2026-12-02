# TASK-041 Verification Report (`PDV Studio v0.2.2`)

## 1. Task Scope & Rollback Anchor

- **Repository**: `d:\Code\Python_Projects\DPS_Studio` (Production checkout, branch `main`)
- **Pre-Task Rollback Anchor**:
  - Tag `v0.2.1` -> `32b3414f610164eec5e6b9ecf301f94f01b9451c`
  - Branch `backup/v0.2.1` -> `32b3414f610164eec5e6b9ecf301f94f01b9451c`
  - Rollback command if needed: `git checkout v0.2.1` or `git reset --hard v0.2.1`
- **Target Version**: `0.2.2`
- **Key Deliverables**:
  1. Gapless `velocity_display.csv` via Working Ridge backfill (`_backfill_from_working_ridge()` in `src/dps_studio/core/export/bundle.py`) across GUI and CLI, while keeping `velocity_raw.csv` and `velocity_gated.csv` unchanged.
  2. Multi-pattern batch analysis (`*.csv;*.dat;*.txt`) in CLI (`discover_batch_inputs`), drag-and-drop folder `.bat` launchers (`packaging/launchers/*.bat`), and Desktop GUI (`BatchAnalysisDialog` in `src/dps_studio/gui/batch_dialog.py`).
  3. Opt-in time-domain preprocessing (`demean`, Butterworth `highpass`/`lowpass`/`bandpass`, odd `median`, SIRHEN-style `remove_sinusoid` in `src/dps_studio/core/preprocessing/filters.py`) wired into CLI (`--preprocess-*`), `cli_config.py`, and GUI (`MainWindow` + `AnalysisSession`).
  4. Dolan (2010) pointwise dynamic velocity uncertainty (`src/dps_studio/core/quality/uncertainty.py`) exported to `*_detail.csv`, summarized in `run_summary.json["quality"]["dolan_2010_uncertainty"]`, and toggled in `VelocityView` (`±1σ` band).
  5. Single-page 2x2 synchronized quad overview tab (`OverviewQuadView` in `src/dps_studio/gui/overview_view.py`), `.toml`/`.json` analysis config export/import, and stale-result banner (`stale_result_banner`).
  6. Updated Chinese/English Qt translations (`pdv_studio_en.ts` / `pdv_studio_en.qm`) and documentation (`docs/RELEASE_NOTES_0.2.2.md`, `docs/README_for_agent.md`, `docs/USER_QUICK_START.md`, `.agents/skills/pdv-studio/SKILL.md`).

---

## 2. Static Checks & Full Test Suite (Post-Final Code/Version Edits)

Executed with explicit Python 3.12 (`D:\miniconda3\envs\dps-studio\python.exe -B`), `OPENBLAS_NUM_THREADS=1`, `OMP_NUM_THREADS=1`:

- **Ruff**:
  `D:\miniconda3\envs\dps-studio\python.exe -B -m ruff check --cache-dir artifacts\task041\ruff_cache src tests scripts\build\build_windows_installer.py`
  -> `All checks passed!` (exit 0)
- **Mypy (`--strict`)**:
  `D:\miniconda3\envs\dps-studio\python.exe -B -m mypy --strict --cache-dir artifacts\task041\mypy_cache src\dps_studio`
  -> `Success: no issues found in 107 source files` (exit 0)
- **Pytest (Full Suite)**:
  `D:\miniconda3\envs\dps-studio\python.exe -B -m pytest -q -o cache_dir=artifacts\task041\pytest_cache --basetemp=artifacts\task041\pytest_tmp tests`
  -> `1045 passed in 144.50s (0:02:24)` (saved in `artifacts/task041/pytest_v022.log`)
- **Qt Translation Compilation**:
  `D:\miniconda3\envs\dps-studio\Scripts\pyside6-lrelease.exe` on `src/dps_studio/gui/translations/pdv_studio_en.ts`
  -> `Generated 908 translation(s) (908 finished and 0 unfinished)`

---

## 3. Real-Data & GUI Visual Verification Summary

Real-data CLI runs executed against raw waveforms under `data/raw/` (logs/outputs in `artifacts/task041/real_data_checks/`):

- `data/raw/20260607.csv` (620 rows):
  - `ch1`: `390/620 (62.9%)` measured, bridged `15`, backfilled `195`, `velocity_display.csv` empty cells = `0`, `velocity_gated.csv` empty cells = `230`, Dolan median `0.136 m/s`.
  - `ch2`: `379/620 (61.1%)` measured, bridged `16`, backfilled `7`, `velocity_display.csv` empty cells = `0`, `velocity_gated.csv` empty cells = `241`, Dolan median `0.036 m/s`.
- `data/raw/20260701.csv` (620 rows):
  - `ch1`: `340/620 (54.8%)` measured, bridged `1`, backfilled `215`, `velocity_display.csv` empty cells = `0`, `velocity_gated.csv` empty cells = `280`, Dolan median `0.051 m/s`.
  - `ch2`: `313/620 (50.5%)` measured, bridged `0`, backfilled `106`, `velocity_display.csv` empty cells = `0`, `velocity_gated.csv` empty cells = `307`, Dolan median `0.082 m/s`.
- `data/raw/PDV数据-质量中等/1/20201210m.dat` (307 rows):
  - `ch1`: `279/307 (90.9%)` measured (auto-retry `0.20 GHz`), bridged `5`, backfilled `7`, `velocity_display.csv` empty cells = `0`, `velocity_gated.csv` empty cells = `28`, Dolan median `0.741 m/s`.
- `data/raw/PDV数据-质量中等/2/20201211m.dat` (307 rows):
  - `ch1`: `199/307 (64.8%)` measured (auto-retry `0.20 GHz`), bridged `4`, backfilled `31`, `velocity_display.csv` empty cells = `0`, `velocity_gated.csv` empty cells = `108`, Dolan median `0.752 m/s`.
- **GUI Visual Screenshots Inspected (`artifacts/task041/screenshots/`)**:
  - `overview_quad.png`, `batch_dialog.png`, `preprocessing_panel.png`, `velocity_uncertainty.png`: verified layout, text legibility, and plot alignment without overlap or clipping.

---

## 4. Windows Build, Frozen Smoke & Release Verification

- **Local Implementation Commit (`main`, not pushed)**: `727292c59ed8712f47807c7cadf38915f0dc6122` (32 files changed, `3112` insertions / `213` deletions). Rollback anchors `v0.2.1` tag and `backup/v0.2.1` branch both remain pinned at `32b3414f610164eec5e6b9ecf301f94f01b9451c`.
- **Windows Onedir & Inno Setup Build**:
  - Command: `D:\miniconda3\envs\dps-studio\python.exe -B scripts\build\build_windows_installer.py --output-root build\task041_windows_installer --release-root release\_staging_task041 --analysis-smoke-input data\raw\20260607.csv`
  - PyInstaller runtime (`build/task041_windows_installer/dist/PDV_Studio_v0.2.2/`): built and verified in `build/task041_windows_installer/onedir_verification/report.json` (`exit_code: 0`, `startup.version == "0.2.2"`, `startup.gui_version == "0.2.2"`, `startup.analysis_smoke.status == "PASS"`, 5/5 `gui_workflows` across `zh_CN`/`en` & `1366x768`/`1440x900`/`1024x640` `PASS`, `packaged_files_unchanged_after_execution == true`, frozen `pdv 0.2.2` CLI continuous CSV parity verified with 620 rows on `pdv_channel_1` & `pdv_channel_2`).
  - Inno Setup 6 (`iscc.log`): compiled `PDV-Studio-Setup-x64.exe` in `50.141s` (`74,242,605` bytes, `FileVersion: 0.2.2.0`, `ProductVersion: 0.2.2`, `NotSigned`).
  - **Per-User Installer Cycle Note**: `verify_installer()` halted safely at `RuntimeError: A current-user installation already owns HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\{8D6E4A72-5C39-4E91-9B1A-4D2F7A8C0200}_is1` because the machine's live `PDV Studio 0.2.1` install in `D:\apps\PDV Studio\` owns that key; live installation was intentionally preserved untouched.
- **Frozen Launcher Mixed-Format Folder Batch Smoke**:
  - Invoked `build/task041_windows_installer/dist/PDV_Studio_v0.2.2/launchers/一键分析_1550nm_LiF_0度.bat` against synthetic waveforms in `artifacts/task041/bat_batch_smoke/input_mix/` (`synth_a.csv` + `synth_b.dat`).
  - Exit code `0`; generated `artifacts/task041/bat_batch_smoke/input_mix_pdv_batch/batch_summary.json` (`"software_version": "0.2.2"`, `"pattern": "*.csv;*.dat;*.txt"`, `total=2`, `processed=2`, `succeeded=2`, `failed=0`, `cancelled=false`) and complete 5-file bundles for both `synth_a` and `synth_b`; both `velocity_display.csv` outputs verified `620` rows, `empty=0`, `nonfinite=0`.
- **Published Release Deliverables (`release/`, `v0.2.1` ZIP/dir preserved untouched)**:
  - [PDV-Studio-Setup-x64.exe](file:///d:/Code/Python_Projects/DPS_Studio/release/PDV-Studio-Setup-x64.exe): `74,242,605` bytes, SHA-256 `b24346660b32cdd162d703edfc70e472dd85b50f74ac5cba24fe0cb652e4bc02` (recorded in [PDV-Studio-Setup-x64.exe.sha256](file:///d:/Code/Python_Projects/DPS_Studio/release/PDV-Studio-Setup-x64.exe.sha256); `NotSigned`).
  - [PDV_Studio_v0.2.2_Windows.zip](file:///d:/Code/Python_Projects/DPS_Studio/release/PDV_Studio_v0.2.2_Windows.zip): `75,075,132` bytes, SHA-256 `50eb22253e1cc725f66d6334c3cb6d034d37364d1b38de16c5fd163c0156366c` (`testzip() == None`).
  - Archive members verified by SHA-256:
    - `PDV_Studio_v0.2.2/PDV-Studio-Setup-x64.exe` (`74,242,605` bytes, `b24346660b32cdd162d703edfc70e472dd85b50f74ac5cba24fe0cb652e4bc02`)
    - `PDV_Studio_v0.2.2/说明书.pdf` (`1,606,625` bytes, `dcb52b4c8a822b9cc57b4a79207bdd87617770b61cff62a0fd8e103f5c2cdd4c`)
    - `PDV_Studio_v0.2.2/README_for_agent.md` (`6,667` bytes, `317b8b778f6906275d83054095e5e89f54b523126c1b05e7d901adb8c973a1c0`)
    - `PDV_Studio_v0.2.2/一键分析_1550nm_LiF_0度.bat` (`4,111` bytes, `44b157b9abd2633bfeffecd4916bf866ad7168e59d02310b93bdd87a0b08aeae`)
    - `PDV_Studio_v0.2.2/一键分析_1550nm_无窗口_0度.bat` (`4,118` bytes, `d74e8ba44a85d4135cfbd9c4ba26b386d70343db604f0b33b9c6ad25516a8d91`)
- **Raw Data & Hygiene Verification**:
  - `data/raw/`: all `27/27` files match pre-task SHA-256 baseline (`artifacts/task041/raw_hashes_before.json`).
  - `scripts/maintenance/check_repo_hygiene.py --json` (`artifacts/task041/hygiene_after.json`, exit `0`): `unexpected_root: []`, `tracked_generated: []`, `large_tracked: []`, `duplicate_packages: []`, `raw_copies_in_artifacts: []`, `misplaced_packages: 5` (historical `task029`–`task031` items only).

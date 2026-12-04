# TASK-045 Production Core Velocity Alignment, UX Fixes & Dual Manuals Verification

Baseline `main` at `cc6c93a7e15a421220a9840f7e61e87b33171715`. Committed on `main` as `a2adc64` (TASK-045 core/GUI/manual changes) and `a5126d5` (restored `AnalysisRangePanel::自动` → `Auto` in `pdv_studio_en.qm`, `1011 finished, 0 unfinished`), then repackaged in-place as Windows `v0.2.2`.

## Summary of Fixes

1. **Core display velocity alignment & strict onset-gated pre-event plateau** (`src/dps_studio/core/export/bundle.py`, `src/dps_studio/cli.py`, `src/dps_studio/gui/result_views.py`):
   - `build_display_velocity_curve` and `ResultBundleOptions` now default to `use_gated_gapless=False` (`display_mode: "direct_stft_ridge"`).
   - Single-file GUI display, Step 4 preview, GUI export, and `pdv analyze` output `analysis.continuous_corrected_velocity_m_s` (exact window- & angle-corrected STFT ridge inside the selected range, matching `RidgeView`'s working ridge frame-for-frame with no gating discard, `[1,2,1]/4` smoothing, or gap bridging).
   - Pre-event plateau applies **strictly** when BOTH `pre_event_display_enabled=True` AND an explicit in-range `manual_event_reference_time_s` is selected; it never falls back to `stream_event_candidate` or dominant measured clusters in interactive/single-file mode.
   - Quality-gated gapless display (`use_gated_gapless_display=True`) is retained exclusively in batch processing (`run_batch_analysis` / `pdv batch`).
   - `ComparisonView` now plots `analysis.display_velocity_m_s` rather than gated-only `analysis.corrected_velocity_m_s`.
   - Fixed PyQtGraph `mμs` auto-SI-prefix glitch on event-relative velocity time axes (`enableAutoSIPrefix(False)` on bottom axis).
2. **Event = 0 ("起跳归零") & Step 3→Step 4 plateau sync** (`src/dps_studio/gui/main_window.py`):
   - Fixed `_set_parameter_editability` blindly enabling `export_event_time_origin_radio` and ensured `_sync_export_time_origin_controls()` runs across all onset selection/clear/refresh paths. Selecting any candidate or manual onset immediately unlocks `起跳归零` without re-running analysis.
   - Renamed `"含起跳前平台"` to `"采用起跳前平台"`, synchronized its default state from Step 3's toggle, disabled it when no onset is selected, and fixed Step 4 preview/export to respect the Step 4 checkbox directly (unchecked exports pure normal STFT corrected velocity).
3. **Border-only selection box & viewport preservation** (`src/dps_studio/gui/raw_signal_view.py`, `src/dps_studio/gui/result_views.py`, `src/dps_studio/gui/analysis_session.py`, `src/dps_studio/gui/analysis_adapter.py`, `src/dps_studio/gui/main_window.py`):
   - Locked the shaded interior of Step 1's `LinearRegionItem` (`_BoundaryOnlyLinearRegionItem`) and Step 2's `_search_region_roi` (`movable=False`, `NoButton`); only border lines resize the box, while interior drags pan the plot.
   - Propagated Step 1's narrowed `analysis_range` into Step 2's default `ridge_search_region` (clamped to STFT frame centers with tolerance).
   - Preserved active `(x, y)` viewport and channel when dragging any of the 4 search borders and when switching `结果来源` (`自动结果` / `人工范围结果`).
   - Fixed `"完整频谱"` (`show_full_spectrum`) to restore BOTH full STFT time extent (X) and full frequency extent (Y).
4. **UI copy simplification & bilingual `.ts/.qm` update**:
   - Removed `"全部结果"` button from velocity/acceleration toolbars; unified fit buttons to `"框选范围"`, `"显示完整频谱"` → `"完整频谱"`, `"频带下限/上限"` → `"分析下限/上限"`, removed redundant `"显示通道"` / `"通道"` / `"色图"` / `"结果来源"` toolbar labels.
   - Simplified onset section copy: `"事件参考"` → `"起跳点判断"`, `"自动候选"` → `"自动"`, `"检测候选"` → `"检测起跳点"`, `"选择候选"` → `"选择"`, status → `"已选择：<time> μs"` / `"未选择起跳点"`.
   - Updated `src/dps_studio/gui/translations/pdv_studio_en.ts` and compiled `pdv_studio_en.qm` (`1010 finished, 0 unfinished`).

## Dual Manuals (Authored via Claude Code & Visually Verified)

- **AI-facing detailed manual**: `docs/user_manual/PDV_Studio_AI_操作与教学说明书.md` (819 lines, 58,672 bytes — complete UI map, control/parameter spec, CLI reference, FAQ, and human teaching playbook).
- **Human-facing concise PDF manual**: `docs/user_manual/PDV_Studio_极简使用说明书.pdf` (5 A4 portrait pages, ~100 Chinese characters per page, HiDPI updated screenshots rendered cleanly via Edge headless and visually verified across all 5 `artifacts/task045/pdf_preview/page-{1..5}.png` pages).

## Verification Results

- **GPT (`codex exec`, `gpt-6.2-sol`)**: Reviewed backend diff and final complete `src/` diff; 2 edge-case refinements applied (`np.where(in_window, ...)` mask in direct mode and boundary tolerance in range clamping).
- **Full pytest suite**: `1085 passed in 267.88s` (0 failed, 0 errors, 0 warnings); targeted re-run after bottom-axis `mμs` fix: `12 passed in 23.69s` (`test_task045_fixes.py`, `test_task019a_interactions.py`, `test_task044_ux_fixes.py`).
- **Ruff & strict mypy**: `ruff check` passed with 0 issues; `mypy --strict` passed with 0 issues across all 8 modified source files.
- **Repository hygiene**: `python -B scripts/maintenance/check_repo_hygiene.py` exit `0` (`unexpected_root: 0`, `tracked_generated: 0`, `large_tracked: 0`, `duplicate_packages: 0`, `raw_copies_in_artifacts: 0`). `data/raw/` and `configs/` untouched.

## Windows `v0.2.2` In-Place Repackaging & Release Verification (Authorized)

- **Build command**: `D:\miniconda3\envs\dps-studio\python.exe -B scripts/build/build_windows_installer.py --output-root build/task045_windows_installer_v2 --release-root release/_task045_staging --analysis-smoke-input data/raw/20260607.csv` (clean source tree at commit `a5126d5`).
- **Frozen `onedir` verification** (`build/task045_windows_installer_v2/onedir_verification/report.json`):
  - Startup & real-data analysis smoke (`data/raw/20260607.csv`, input unchanged): `PASS`, `version: 0.2.2`, `packaged_files_unchanged_after_execution: true`.
  - Frozen GUI & CLI (`pdv 0.2.2`) `continuous_csv_parity`: exact match on both channels (`pdv_channel_1`: 620 rows, `pdv_channel_2`: 620 rows), `display_mode: "direct_stft_ridge"`, `pre_event_enabled: false`.
  - High-DPI bilingual GUI workflows (`zh_CN` 1.0x/1.5x, `en` 1.25x/2.0x): all 5 `PASS`; English onset radios verified as `['None', 'Auto', 'Manual']`.
  - Frozen `pdv.exe batch` smoke on synthetic waveform (`build/task045_windows_installer_v2/bat_smoke/output2/`): exit `0`, 5-file outputs + `batch_summary.json` verified, `display_mode: "gated_gapless"`.
- **Inno Setup installer compile**: succeeded (`build/task045_windows_installer_v2/iscc.log`); PE VersionInfo verified (`ProductName=PDV Studio`, `ProductVersion=0.2.2`, `FileVersion=0.2.2.0`). `verify_installer` halted cleanly at the expected HKCU live-install safety guard (`HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\{8D6E4A72-5C39-4E91-9B1A-4D2F7A8C0200}_is1`) without touching the user's live `D:\apps\PDV Studio` installation.
- **Published `release/` assets (gitignored, not committed)**:
  - `release/PDV-Studio-Setup-x64.exe` — `74,291,441` bytes, SHA-256 `f0d0861fdb63c43ff790ee4f5bd67774bc0e90cc16547bbbc76b3352264e3a4d`
  - `release/PDV-Studio-Setup-x64.exe.sha256` — `92` bytes (ASCII `<sha256>  PDV-Studio-Setup-x64.exe\n`), SHA-256 `e332a1e28dd9ff1585cb7aa8cf8900922fcb7f4de1f360638ecb79ec99ca9a53`
  - `release/PDV_Studio_v0.2.2_Windows.zip` — `75,360,448` bytes (`zipfile.testzip() == None`), SHA-256 `6acce601e13b69a0fd689ab7a4eb031c428aecf07965db1a4f0217c70ab7691d`, containing 6 files under `PDV_Studio_v0.2.2/`:
    - `PDV-Studio-Setup-x64.exe` (`74,291,441` B, `f0d0861fdb63c43ff790ee4f5bd67774bc0e90cc16547bbbc76b3352264e3a4d`)
    - `说明书.pdf` (`2,077,680` B, `e321d56b03b4526708570395299450155521a1d4bf21c41e9eeb7c41635b7ecd`)
    - `PDV_Studio_AI_操作与教学说明书.md` (`58,672` B, `8fc13f916a35824c1c306e6abab48cc603b4b5b2b5a3be3724bfae9b01f7698e`)
    - `README_for_agent.md` (`7,031` B, `17abd6ff21710227ed5e0be2b324d2426a14cb958ee328b7205f4b8d4d49b48e`)
    - `一键分析_1550nm_LiF_0度.bat` (`4,111` B, `44b157b9abd2633bfeffecd4916bf866ad7168e59d02310b93bdd87a0b08aeae`)
    - `一键分析_1550nm_无窗口_0度.bat` (`4,118` B, `d74e8ba44a85d4135cfbd9c4ba26b386d70343db604f0b33b9c6ad25516a8d91`)

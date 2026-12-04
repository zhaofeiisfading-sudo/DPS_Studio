# TASK-045 Production Core Velocity Alignment, UX Fixes & Dual Manuals Verification

Baseline `main` at `cc6c93a7e15a421220a9840f7e61e87b33171715` (uncommitted working tree, not committed or packaged).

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

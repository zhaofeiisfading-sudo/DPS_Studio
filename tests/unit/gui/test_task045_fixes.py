"""Regression tests for TASK-045 bug fixes and UI simplification."""

from __future__ import annotations

import csv
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest
from PySide6.QtCore import QEventLoop, QSettings, Qt, QTimer
from PySide6.QtWidgets import QApplication, QLabel

from dps_studio.core.export import ExportTimeOrigin
from dps_studio.core.ridge import ManualFrequencyBoundary, ManualFrequencyRegion
from dps_studio.gui.analysis_session import AnalysisRange
from dps_studio.gui.app import translation_manager
from dps_studio.gui.data_controller import DataImportController
from dps_studio.gui.import_dialog import ImportSettingsDialog
from dps_studio.gui.main_window import MainWindow


RAW = Path(__file__).resolve().parents[3] / "data/raw"
JUNE = RAW / "20260607.csv"


def _window(tmp_path: Path) -> MainWindow:
    window = MainWindow(
        translation_manager=translation_manager(),
        settings=QSettings(str(tmp_path / "layout.ini"), QSettings.Format.IniFormat),
    )
    window.resize(1366, 800)
    window.show()
    return window


def _load(window: MainWindow, source: Path) -> None:
    if not source.is_file():
        pytest.skip(f"Private real-data fixture unavailable: {source.name}")
    dialog = ImportSettingsDialog(source, window)
    try:
        window.set_loaded_result(DataImportController().load(dialog.load_request()))
    finally:
        dialog.deleteLater()


def _wait(window: MainWindow, launch: Callable[[], object]) -> None:
    loop = QEventLoop()
    timer = QTimer()
    timer.setSingleShot(True)
    timer.timeout.connect(loop.quit)
    failures: list[str] = []

    def fail(_gen: int, kind: str, msg: str, _trace: str) -> None:
        failures.append(f"{kind}: {msg}")
        loop.quit()

    window._analysis_adapter.finished.connect(loop.quit)
    window._analysis_adapter.failed.connect(fail)
    try:
        timer.start(60_000)
        launch()
        loop.exec()
        assert not failures, failures
        assert timer.isActive() and not window._busy
    finally:
        timer.stop()
        window._analysis_adapter.finished.disconnect(loop.quit)
        window._analysis_adapter.failed.disconnect(fail)


def test_real_velocity_matches_ridge_and_plateau_requires_explicit_onset(
    qapp: QApplication, tmp_path: Path,
) -> None:
    window = _window(tmp_path)
    try:
        _load(window, JUNE)
        _wait(window, window.run_automatic_analysis)
        qapp.processEvents()

        session = window.analysis_session
        analysis = session.channel_analyses["pdv_channel_1"]
        assert session.event_reference_time_s is None

        # Even with pre-event display enabled in Step 3, NO plateau is active without an onset.
        window.pre_event_display_check.setChecked(True)
        qapp.processEvents()
        _, plotted = window.velocity_view.display_curve.getData()
        np.testing.assert_array_equal(plotted, analysis.continuous_corrected_velocity_m_s)

        # Unchecking pre-event display still matches exact window-corrected STFT ridge.
        window.pre_event_display_check.setChecked(False)
        qapp.processEvents()
        _, plotted_off = window.velocity_view.display_curve.getData()
        np.testing.assert_array_equal(plotted_off, analysis.continuous_corrected_velocity_m_s)
        assert not window.export_include_pre_event_check.isChecked()

        # Bug 2: Without onset, Event = 0 and plateau export checkbox are disabled.
        assert not window.export_event_time_origin_radio.isEnabled()
        assert not window.export_include_pre_event_check.isEnabled()

        # Selecting a candidate onset immediately re-enables Event = 0 without re-running analysis!
        cand_button = window.analysis_range_panel.candidate_buttons["pdv_channel_1"]
        cand_button.click()
        qapp.processEvents()
        assert session.event_reference_time_s is not None
        assert window.export_event_time_origin_radio.isEnabled()
        assert window.export_include_pre_event_check.isEnabled()
        assert window.analysis_range_panel.event_reference_status_label.text().startswith("已选择：")

        # Event = 0 can now be selected cleanly.
        window.export_event_time_origin_radio.click()
        qapp.processEvents()
        assert session.export_time_origin is ExportTimeOrigin.EVENT

        # Enabling plateau in Step 3 defaults Step 4 checkbox to checked and applies plateau ONLY before onset.
        window.pre_event_display_check.setChecked(True)
        qapp.processEvents()
        assert window.export_include_pre_event_check.isChecked()
        ref = session.event_reference_time_s
        before = analysis.stft_result.time_s < ref
        _, plotted_on = window.velocity_view.display_curve.getData()
        np.testing.assert_array_equal(plotted_on[before], 0.0)
        np.testing.assert_array_equal(
            plotted_on[~before], analysis.continuous_corrected_velocity_m_s[~before],
        )

        # In Step 4, unchecking "采用起跳前平台" exports exact normal STFT velocity!
        window.select_workflow_step(3)
        qapp.processEvents()
        window.export_include_pre_event_check.setChecked(False)
        qapp.processEvents()
        _, preview_off = window.velocity_view.display_curve.getData()
        np.testing.assert_array_equal(preview_off, analysis.continuous_corrected_velocity_m_s)

        export_dir = tmp_path / "exports"
        export_dir.mkdir()
        window._set_export_output_directory(export_dir)
        assert window._export_current_result()
        bundle = window._last_exported_bundle_directory
        assert bundle is not None
        with (bundle / "velocity_display.csv").open(encoding="utf-8", newline="") as handle:
            exported_vals = np.array(
                [float(row["ch1_display_velocity_m_s"]) for row in csv.DictReader(handle)]
            )
        np.testing.assert_array_equal(exported_vals, analysis.continuous_corrected_velocity_m_s)

        # Clearing onset disables Event = 0 and falls back to Absolute time.
        window.analysis_range_panel.clear_event_reference_button.click()
        qapp.processEvents()
        assert session.event_reference_time_s is None
        assert not window.export_event_time_origin_radio.isEnabled()
        assert window.export_absolute_time_origin_radio.isChecked()
        assert window.analysis_range_panel.event_reference_status_label.text() == "未选择起跳点"
    finally:
        window.close()
        qapp.processEvents()


def test_region_drag_lock_viewport_preservation_full_spectrum_and_labels(
    qapp: QApplication, tmp_path: Path,
) -> None:
    window = _window(tmp_path)
    try:
        _load(window, JUNE)
        # Step 1 box interior is locked (only left/right border lines movable).
        raw_region = window.raw_signal_view.analysis_region
        assert not raw_region.acceptHoverEvents()
        assert all(line.movable for line in raw_region.lines)

        # Narrow Step 1 box and verify Step 2 default search region honors it.
        bounds = window.analysis_session.data_bounds_s()
        span = bounds[1] - bounds[0]
        narrow = AnalysisRange(bounds[0] + 0.2 * span, bounds[1] - 0.2 * span)
        window.analysis_range_panel.confirm_range_s(narrow.start_time_s, narrow.end_time_s)
        qapp.processEvents()
        _wait(window, window.run_stft_analysis)
        qapp.processEvents()

        region = window.analysis_session.ridge_search_region
        assert region is not None
        assert region.time_start_s == pytest.approx(narrow.start_time_s, abs=1e-7)
        assert region.time_end_s == pytest.approx(narrow.end_time_s, abs=1e-7)

        # Spectrogram blue box interior is non-movable / non-clickable; only 4 edges movable.
        roi = window.spectrogram_view._search_region_roi
        assert roi is not None
        assert not roi.translatable
        assert roi.acceptedMouseButtons() == Qt.MouseButton.NoButton
        assert all(line.movable for line in window.spectrogram_view._search_lines)
        assert all(line.movable for line in window.spectrogram_view._search_time_lines)

        # Clicking "完整频谱" restores BOTH full X (time) and full Y (frequency).
        stft = window.analysis_session.stft_results["pdv_channel_1"]
        window.spectrogram_view.show_full_spectrum_button.click()
        qapp.processEvents()
        full_x, full_y = window.spectrogram_view.plot_widget.viewRange()
        assert full_x[0] == pytest.approx(float(stft.time_s[0]) * 1e6, rel=1e-5)
        assert full_x[1] == pytest.approx(float(stft.time_s[-1]) * 1e6, rel=1e-5)
        assert full_y[0] == pytest.approx(float(stft.frequency_hz[0]) * 1e-9, abs=1e-5)
        assert full_y[1] == pytest.approx(float(stft.frequency_hz[-1]) * 1e-9, rel=1e-5)

        # Moving a border while zoomed in MUST preserve the zoomed viewport (no jump to full spectrum!).
        zoomed_x = (narrow.start_time_s * 1e6 + 0.05, narrow.end_time_s * 1e6 - 0.05)
        zoomed_y = (0.5, 4.5)
        window.spectrogram_view.plot_widget.setXRange(*zoomed_x, padding=0.0)
        window.spectrogram_view.plot_widget.setYRange(*zoomed_y, padding=0.0)
        qapp.processEvents()
        upper_line = window.spectrogram_view._search_lines[1]
        upper_line.setValue(4.0)
        upper_line.sigPositionChangeFinished.emit(upper_line)
        qapp.processEvents()
        after_x, after_y = window.spectrogram_view.plot_widget.viewRange()
        assert after_x == pytest.approx(zoomed_x, rel=1e-4)
        assert after_y == pytest.approx(zoomed_y, rel=1e-4)

        # Switching result source in RidgeView MUST also preserve the zoomed viewport!
        _wait(window, window.confirm_search_region_and_continue)
        times = np.asarray([stft.time_s[10], stft.time_s[-10]])
        window._ridge_constraint_changed(
            "pdv_channel_1",
            ManualFrequencyRegion(
                upper_boundary=ManualFrequencyBoundary(times, np.asarray([3.5e9, 3.5e9])),
                lower_boundary=ManualFrequencyBoundary(times, np.asarray([0.2e9, 0.2e9])),
            ),
        )
        _wait(window, window.run_guided_analysis)
        window.science_tabs.setCurrentWidget(window.ridge_view)
        qapp.processEvents()
        ridge_zoom_x = (narrow.start_time_s * 1e6 + 0.1, narrow.end_time_s * 1e6 - 0.1)
        ridge_zoom_y = (0.3, 3.8)
        window.ridge_view.plot_widget.setXRange(*ridge_zoom_x, padding=0.0)
        window.ridge_view.plot_widget.setYRange(*ridge_zoom_y, padding=0.0)
        qapp.processEvents()
        auto_idx = window.ridge_view.result_source_combo.findData("automatic")
        window.ridge_view.result_source_combo.setCurrentIndex(auto_idx)
        qapp.processEvents()
        src_x, src_y = window.ridge_view.plot_widget.viewRange()
        assert src_x == pytest.approx(ridge_zoom_x, rel=1e-4)
        assert src_y == pytest.approx(ridge_zoom_y, rel=1e-4)

        # Verify simplified UI labels and hidden redundant controls.
        assert window.raw_signal_view.fit_region_button.text() == "框选范围"
        assert window.spectrogram_view.fit_search_region_button.text() == "框选范围"
        assert window.spectrogram_view.show_full_spectrum_button.text() == "完整频谱"
        assert window.velocity_view.fit_analysis_range_button.text() == "框选范围"
        assert window.velocity_view.fit_result_range_button.isHidden()
        assert window.comparison_view.fit_analysis_range_button.text() == "框选范围"
        assert window.event_toggle.text() == "起跳点判断…"
        assert window.analysis_range_panel.automatic_event_time_radio.text() == "自动"
        assert window.analysis_range_panel.detect_candidates_button.text() == "检测起跳点"
        assert window.export_include_pre_event_check.text() == "采用起跳前平台"
        all_labels = {lbl.text() for lbl in window.findChildren(QLabel)}
        assert "分析下限" in all_labels
        assert "分析上限" in all_labels
        assert "显示通道" not in all_labels
        assert "色图" not in all_labels
    finally:
        window.close()
        qapp.processEvents()

"""TASK-043 GUI regressions: plain STFT default, live preprocessing, chrome."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import numpy as np
from PySide6.QtCore import QEventLoop, QSettings, QTimer
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from dps_studio.core.preprocessing import PreprocessFilterType
from dps_studio.core.workflow import load_workflow_config
from dps_studio.gui.app import translation_manager
from dps_studio.gui.data_controller import (
    ChannelImportSpec,
    DataImportController,
    SignalLoadRequest,
)
from dps_studio.gui.main_window import MainWindow
from dps_studio.gui.styles import ACCENT, APPLICATION_STYLE_SHEET


REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
CONFIG_PATH = REPOSITORY_ROOT / "configs" / "pdv_studio_defaults.toml"


def _window(qapp: QApplication, tmp_path: Path) -> MainWindow:
    """One 0.63 GHz beat riding on a DC offset (so demeaning is observable)."""
    sample_rate_hz = 40.0e9
    time_s = 5.54e-4 + np.arange(8192, dtype=np.float64) / sample_rate_hz
    relative_s = time_s - time_s[0]
    values = np.column_stack(
        (
            time_s,
            0.35 + np.sin(2.0 * np.pi * 0.63e9 * relative_s),
            -0.2 + np.sin(2.0 * np.pi * 0.68e9 * relative_s + 0.2),
        )
    )
    source = tmp_path / "task043_offset_beat.csv"
    np.savetxt(source, values, delimiter=",", fmt="%.17e")
    loaded = DataImportController().load(
        SignalLoadRequest(
            path=source,
            time_column=0,
            channels=(
                ChannelImportSpec("pdv_channel_1", 1, 1.0),
                ChannelImportSpec("pdv_channel_2", 2, 1.0),
            ),
            delimiter=",",
            has_header=False,
            encoding="utf-8",
            time_scale=1.0,
        )
    )
    window = MainWindow(
        translation_manager=translation_manager(),
        settings=QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat),
    )
    window.set_loaded_result(loaded)
    window.set_analysis_configuration(
        load_workflow_config(CONFIG_PATH, repository_root=REPOSITORY_ROOT)
    )
    window.analysis_range_panel.use_full_range()
    window.resize(1280, 780)
    window.show()
    qapp.processEvents()
    return window


def _run_and_wait(window: MainWindow, action: Callable[[], object]) -> None:
    """Run an action and block until the (possibly live-triggered) worker ends."""
    loop = QEventLoop()
    state: dict[str, object] = {"timed_out": False, "error": None}

    def timeout() -> None:
        state["timed_out"] = True
        loop.quit()

    def failed(_generation: int, error_type: str, message: str, _tb: str) -> None:
        state["error"] = f"{error_type}: {message}"
        loop.quit()

    window._analysis_adapter.finished.connect(loop.quit)
    window._analysis_adapter.failed.connect(failed)
    QTimer.singleShot(30_000, timeout)
    action()
    loop.exec()
    window._analysis_adapter.finished.disconnect(loop.quit)
    window._analysis_adapter.failed.disconnect(failed)
    assert not state["timed_out"]
    assert state["error"] is None


def _settle(window: MainWindow, qapp: QApplication, timeout_ms: int = 30_000) -> None:
    """Wait until no worker, debounce timer or coalesced rerun is pending."""
    elapsed = 0
    while elapsed < timeout_ms:
        qapp.processEvents()
        if (
            not window._analysis_adapter.busy
            and not window._live_apply_timer.isActive()
            and not window._live_refresh_pending
        ):
            QTest.qWait(20)
            if (
                not window._analysis_adapter.busy
                and not window._live_apply_timer.isActive()
            ):
                return
        QTest.qWait(20)
        elapsed += 40
    raise AssertionError("live recompute did not settle")


def test_default_stft_is_plain_and_detrend_toggle_recomputes_live(
    qapp: QApplication, tmp_path: Path
) -> None:
    window = _window(qapp, tmp_path)
    try:
        configuration = window.analysis_session.run_configuration
        assert configuration is not None and configuration.stft_detrend is False
        assert not window.stft_detrend_check.isChecked()
        assert window.stft_detrend_check.objectName() == "stftDetrendCheck"
        _run_and_wait(window, window.run_stft_analysis)
        stfts = window.analysis_session.stft_results
        assert stfts and all(result.detrend_applied is False for result in stfts.values())

        window.select_workflow_step(0)
        _run_and_wait(window, lambda: window.stft_detrend_check.setChecked(True))
        _settle(window, qapp)
        configuration = window.analysis_session.run_configuration
        assert configuration is not None and configuration.stft_detrend is True
        assert window.analysis_session.stft_valid
        stfts = window.analysis_session.stft_results
        assert stfts and all(result.detrend_applied is True for result in stfts.values())
        # A live recompute keeps the user on the page they were editing.
        assert window.workflow_navigation.currentRow() == 0
        assert window.current_parameter_config_dict()["stft_detrend"] is True
    finally:
        window.close()
        qapp.processEvents()


def test_demean_is_independent_and_preprocessing_applies_live(
    qapp: QApplication, tmp_path: Path
) -> None:
    window = _window(qapp, tmp_path)
    try:
        combo = window.preprocess_filter_combo
        values = [combo.itemData(index) for index in range(combo.count())]
        assert PreprocessFilterType.DEMEAN.value not in values
        assert [combo.itemText(index) for index in range(combo.count())] == [
            "无", "高通", "低通", "带通", "去正弦",
        ]
        assert window.apply_preprocess_button.isHidden()
        assert window.reset_preprocess_button.text() == "重置"
        assert window.preprocess_status_label.isHidden()
        assert window.preprocess_demean_check.objectName() == "preprocessDemeanCheck"
        assert not window.preprocess_demean_check.isChecked()

        raw = window.analysis_session.raw_records["pdv_channel_1"].voltage_v.copy()
        window.preprocess_demean_check.setChecked(True)
        _settle(window, qapp)
        cfg = window.analysis_session.run_configuration
        assert cfg is not None
        assert cfg.preprocessing_config.demean is True
        assert cfg.preprocessing_config.filter_type is PreprocessFilterType.NONE
        demeaned = window.analysis_session.records["pdv_channel_1"].voltage_v
        np.testing.assert_allclose(demeaned, raw - raw.mean(), atol=1e-12)
        # The waveform view shows the live-processed records.
        assert window.raw_signal_view._records is window.analysis_session.records

        window.preprocess_filter_combo.setCurrentIndex(
            combo.findData(PreprocessFilterType.HIGHPASS.value)
        )
        window.preprocess_low_freq_spin.setValue(100.0)
        window.preprocess_median_spin.setValue(3)
        _settle(window, qapp)
        cfg = window.analysis_session.run_configuration
        assert cfg is not None
        preprocessing = cfg.preprocessing_config
        assert preprocessing.filter_type is PreprocessFilterType.HIGHPASS
        assert preprocessing.demean is True
        assert preprocessing.median_kernel_samples == 3
        assert preprocessing.low_cutoff_hz == 100.0e6
        exported = window.current_parameter_config_dict()
        assert exported["preprocess_demean"] is True
        assert exported["preprocess_filter"] == "highpass"

        legacy = tmp_path / "legacy.json"
        legacy.write_text(json.dumps({"preprocess_filter": "demean"}), encoding="utf-8")
        window.import_parameter_config_from_path(legacy)
        cfg = window.analysis_session.run_configuration
        assert cfg is not None
        assert cfg.preprocessing_config.filter_type is PreprocessFilterType.NONE
        assert cfg.preprocessing_config.demean is True
        assert combo.currentData() == PreprocessFilterType.NONE.value
        assert window.preprocess_demean_check.isChecked()

        assert window._reset_preprocessing()
        np.testing.assert_array_equal(
            window.analysis_session.records["pdv_channel_1"].voltage_v, raw
        )
        assert not window.preprocess_demean_check.isChecked()
    finally:
        window.close()
        qapp.processEvents()


def test_live_preprocessing_reruns_automatic_results_and_coalesces_when_busy(
    qapp: QApplication, tmp_path: Path
) -> None:
    window = _window(qapp, tmp_path)
    try:
        _run_and_wait(window, window.run_automatic_analysis)
        assert window.analysis_session.automatic_results_available
        window.select_workflow_step(0)

        # Edit while a worker is busy: one coalesced rerun follows it.
        assert window.run_automatic_analysis()
        assert window._analysis_adapter.busy
        window.preprocess_demean_check.setChecked(True)
        _settle(window, qapp)
        cfg = window.analysis_session.run_configuration
        assert cfg is not None and cfg.preprocessing_config.demean is True
        assert window.analysis_session.automatic_results_available
        assert window.analysis_session.results_valid
        analyses = window.analysis_session.channel_analyses
        assert all(
            analysis.stft_result.detrend_applied is False for analysis in analyses.values()
        )
        assert window.workflow_navigation.currentRow() == 0
        assert not window.stale_result_banner.isVisible()
    finally:
        window.close()
        qapp.processEvents()


def test_valid_state_banners_and_status_prose_stay_hidden(
    qapp: QApplication, tmp_path: Path
) -> None:
    window = _window(qapp, tmp_path)
    try:
        assert window.analysis_status_label.isHidden()
        _run_and_wait(window, window.run_automatic_analysis)
        qapp.processEvents()
        assert window.analysis_session.any_formal_results_available
        assert window.analysis_status_label.isHidden()
        assert window.automatic_ridge_status_label.isHidden()
        assert window.guided_status_label.isHidden()
        assert window.preprocess_status_label.isHidden()
        assert window.formal_velocity_banner.isHidden()
        # Default LiF / 1550 nm / 0 deg is only an info summary.
        assert window.velocity_warning_banner.property("banner") == "info"
        assert window.velocity_warning_banner.isHidden()
        assert window.export_availability_banner.isHidden() == window.export_button.isEnabled()
        assert window.measurement_angle_spin.text() == "0.0°"
        window.measurement_angle_spin.setValue(5.0)
        qapp.processEvents()
        assert window.velocity_warning_banner.property("banner") == "warning"
        assert not window.velocity_warning_banner.isHidden()
        ridge_summary = window.ridge_view.quality_label.text()
        assert ridge_summary.startswith("可信 ") and ridge_summary.endswith("%)")
        assert "工作脊线覆盖" in window.ridge_view.quality_label.toolTip()
        # Error states still surface.
        window._set_analysis_status("boom", alert=True)
        assert not window.analysis_status_label.isHidden()
    finally:
        window.close()
        qapp.processEvents()


def test_primary_and_active_step_use_deep_navy_tactile_chrome(
    qapp: QApplication, tmp_path: Path
) -> None:
    sheet = APPLICATION_STYLE_SHEET
    assert "#18181B" not in sheet.upper()
    assert ACCENT == "#1E4E8C"
    assert "stop:0 #28528C, stop:0.55 #1E4275, stop:1 #16335E" in sheet
    assert "stop:0 #28528C, stop:1 #183763" in sheet
    assert "stop:0 #FFFFFF, stop:0.55 #F2F5F8, stop:1 #DFE5EE" in sheet
    assert "QToolBar#mainToolbar QToolButton:enabled" in sheet
    assert "background: #E6EAEF" in sheet
    window = _window(qapp, tmp_path)
    try:
        for button in (
            window.redraw_upper_boundary_button,
            window.redraw_lower_boundary_button,
            window.undo_corridor_button,
            window.clear_corridor_button,
            window.analysis_range_panel.full_range_button,
        ):
            assert button.property("variant") != "ghost"
        button = window.compute_stft_button
        assert button.isEnabled() and button.isVisible()
        image = button.grab().toImage()
        center = QColor(image.pixelColor(image.width() // 2, 3))
        # Deep navy: clearly blue, never near-black ink.
        assert center.blue() > center.red() + 40
        assert center.blue() > 70
    finally:
        window.close()
        qapp.processEvents()

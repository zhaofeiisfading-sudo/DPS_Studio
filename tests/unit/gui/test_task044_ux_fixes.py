"""Production UX regressions for real-data reload, navigation and velocity parity."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest
from PySide6.QtCore import QEventLoop, QSettings, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication, QFileDialog

from dps_studio.core.export import build_display_velocity_curve
from dps_studio.gui.app import translation_manager
from dps_studio.gui.data_controller import DataImportController
from dps_studio.gui.import_dialog import ImportSettingsDialog
from dps_studio.gui.main_window import MainWindow
from dps_studio.gui.state import WorkflowState
from dps_studio.gui.styles import ACCENT, APPLICATION_STYLE_SHEET, SURFACE_WINDOW


RAW = Path(__file__).resolve().parents[3] / "data/raw"
JUNE = RAW / "20260607.csv"
JULY = RAW / "20260701.csv"
DECEMBER = RAW / "PDV数据-质量中等/1/20201210m.dat"


def _window(tmp_path: Path) -> MainWindow:
    window = MainWindow(
        translation_manager=translation_manager(),
        settings=QSettings(str(tmp_path / "layout.ini"), QSettings.Format.IniFormat),
    )
    window.resize(1280, 780)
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

    def fail(_generation: int, error_type: str, message: str, _traceback: str) -> None:
        failures.append(f"{error_type}: {message}")
        loop.quit()

    finished = loop.quit
    window._analysis_adapter.finished.connect(finished)
    window._analysis_adapter.failed.connect(fail)
    try:
        timer.start(60_000)
        launch()
        loop.exec()
        assert not failures, failures
        assert timer.isActive() and not window._busy
    finally:
        timer.stop()
        window._analysis_adapter.finished.disconnect(finished)
        window._analysis_adapter.failed.disconnect(fail)


def _assert_view_covers_waveform(window: MainWindow, channel: str | None = None) -> None:
    records = window.analysis_session.records
    visible = list(records.values()) if channel is None else [records[channel]]
    volts_mv = np.concatenate([record.voltage_v for record in visible]) * 1e3
    low, high = np.nanmin(volts_mv), np.nanmax(volts_mv)
    start_us = max(record.start_time_s for record in visible) * 1e6
    end_us = min(record.end_time_s for record in visible) * 1e6
    (x_min, x_max), (y_min, y_max) = window.raw_signal_view.plot_widget.viewRange()
    assert x_min <= start_us < end_us <= x_max
    assert x_max - x_min < 1.10 * (end_us - start_us)
    assert y_min <= low < high <= y_max
    assert y_max - y_min < 1.15 * (high - low)


def test_replace_disjoint_raw_data_refits_both_axes(qapp: QApplication, tmp_path: Path) -> None:
    window = _window(tmp_path)
    _load(window, JUNE)
    _assert_view_covers_waveform(window)
    first_right = window.raw_signal_view.plot_widget.viewRange()[0][1]
    window.raw_signal_view.plot_widget.setYRange(-850.0, -750.0, padding=0)
    _load(window, JULY)
    qapp.processEvents()
    _assert_view_covers_waveform(window)
    assert window.raw_signal_view.plot_widget.viewRange()[0][0] > first_right

    selector = window.raw_signal_view.channel_combo
    for channel in window.analysis_session.records:
        selector.setCurrentIndex(selector.findData(channel))
        _assert_view_covers_waveform(window, channel)
    selector.setCurrentIndex(0)
    _assert_view_covers_waveform(window)


def test_toolbar_workflow_and_plot_tab_hierarchy(qapp: QApplication, tmp_path: Path) -> None:
    window = _window(tmp_path)
    qapp.processEvents()
    tool = window.main_toolbar.widgetForAction(window.action_quick_analysis)
    assert tool is not None
    assert window.main_toolbar.iconSize().width() <= 16
    navigation = window.workflow_navigation
    assert navigation.spacing() == 0
    rects = [navigation.visualItemRect(navigation.item(i)) for i in range(navigation.count())]
    assert rects[0].height() >= 34 and rects[0].height() > tool.height()
    assert all(left.right() + 1 == right.left() for left, right in zip(rects, rects[1:]))
    strip = navigation.viewport().grab().toImage()
    assert strip.pixelColor(rects[0].left(), rects[0].center().y()) == QColor("#09345B")
    assert SURFACE_WINDOW == "#F3F3F3"
    assert ACCENT == "#0F4C81"
    for selector, declarations in (
        ("QToolBar#mainToolbar QToolButton", ("background: transparent", "border: 1px solid transparent")),
        ("QListWidget#workflowNavigation::item", ("border-radius: 0px", "margin: 0px")),
        ("QTabWidget#scienceTabs > QTabBar::tab", ("border-radius: 0px", "border: 1px solid #D6D6D6")),
        ("QTabWidget#scienceTabs > QTabBar::tab:selected", ("background: #E3E7EE", "border-bottom: 2px solid #0F4C81")),
    ):
        rule = re.search(re.escape(selector) + r"\s*\{([^}]+)\}", APPLICATION_STYLE_SHEET)
        assert rule and all(declaration in rule[1] for declaration in declarations)


@pytest.mark.parametrize("source", [JUNE, DECEMBER], ids=["csv", "dat"])
def test_quick_analysis_displays_the_cli_velocity(
    qapp: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, source: Path,
) -> None:
    if not source.is_file():
        pytest.skip(f"Private real-data fixture unavailable: {source.name}")
    window = _window(tmp_path)
    if source == DECEMBER:
        _load(window, source)
    else:
        monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(source), ""))
        dialog_exec = ImportSettingsDialog.exec

        def accept_settings(dialog: ImportSettingsDialog) -> int:
            QTimer.singleShot(0, dialog, dialog.accept)
            return dialog_exec(dialog)

        monkeypatch.setattr(ImportSettingsDialog, "exec", accept_settings)
    _wait(window, window.action_quick_analysis.trigger)
    assert window.workflow_state is WorkflowState.RESULT_READY
    assert window.workflow_navigation.currentRow() == 2
    assert window.science_tabs.currentWidget() is window.velocity_view
    assert window.velocity_view.result_source == "automatic"
    session = window.analysis_session
    assert session.run_configuration is not None
    assert session.ridge_search_region is not None

    bundle = tmp_path / "cli"
    completed = subprocess.run([
        sys.executable, "-B", "-m", "dps_studio", "analyze", str(source),
        "--auto-columns", "--time-unit", "s", "--voltage-units", "V", "--wavelength-m", "1.55e-6",
        "--angle-deg", "0", "--window-material", "LiF", "--out", str(bundle),
    ], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    assert completed.returncode == 0, completed.stderr
    summary = json.loads((bundle / "run_summary.json").read_text(encoding="utf-8"))
    retry = summary["auto_band_retry"]["channels"]["pdv_channel_1"]
    if source == DECEMBER:
        assert retry["accepted"] and retry["baseline_measured_fraction"] < 0.05
        assert retry["final_measured_fraction"] >= 0.15
        assert retry["selected_min_freq_hz"] > retry["baseline_min_freq_hz"]
        assert retry["selected_min_freq_hz"] == session.ridge_search_region.frequency_min_hz

    exported = np.genfromtxt(bundle / "velocity_display.csv", delimiter=",", names=True)
    raw = np.genfromtxt(bundle / "velocity_raw.csv", delimiter=",", skip_header=1)
    gated = np.genfromtxt(bundle / "velocity_gated.csv", delimiter=",", skip_header=1)
    config = session.run_configuration
    for index, (name, analysis) in enumerate(session.channel_analyses.items(), 1):
        assert window.velocity_view.select_result_target("automatic", name)
        curve = window.velocity_view.display_curve
        assert curve is not None
        time_us, plotted = curve.getData()
        expected = build_display_velocity_curve(
            analysis,
            pre_event_display_enabled=config.enable_pre_event_display,
            pre_event_display_velocity_m_s=config.pre_event_display_velocity_m_s,
        )
        np.testing.assert_array_equal(time_us, exported["time_s"] * 1e6)
        np.testing.assert_array_equal(plotted, expected.values)
        np.testing.assert_array_equal(plotted, exported[f"ch{index}_display_velocity_m_s"])
        np.testing.assert_array_equal(raw[:, index], analysis.continuous_corrected_velocity_m_s)
        np.testing.assert_array_equal(gated[:, index], analysis.corrected_velocity_m_s)
        if index == 2 and source == JUNE:
            assert expected.pre_event_time_s is None
            assert expected.pre_event_enabled is False
            np.testing.assert_array_equal(plotted, analysis.continuous_corrected_velocity_m_s)

    if source == DECEMBER:
        channel = "pdv_channel_1"
        assert session.channel_analyses[channel].ridge_result.minimum_frequency_hz == retry["selected_min_freq_hz"]
        explicit_lower_hz = 0.10e9
        window._search_band_dragged(explicit_lower_hz, session.ridge_search_region.frequency_max_hz)
        _wait(window, window.action_quick_analysis.trigger)
        assert session.channel_analyses[channel].ridge_result.minimum_frequency_hz == explicit_lower_hz

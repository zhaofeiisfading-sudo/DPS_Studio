"""TASK-042 Stage 3 GUI regressions: tabs, boundary editing, sources and chrome."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pytest
from PySide6.QtCore import QEventLoop, QPointF, QSettings, Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication, QCheckBox, QLabel

from dps_studio.core.export import build_display_velocity_curve
from dps_studio.core.preprocessing import PreprocessFilterType
from dps_studio.core.ridge import (
    ManualFrequencyBoundary,
    ManualFrequencyRegion,
    RidgeCorridorConstraint,
)
from dps_studio.core.workflow import load_workflow_config
from dps_studio.gui.app import translation_manager
from dps_studio.gui.data_controller import (
    ChannelImportSpec,
    DataImportController,
    SignalLoadRequest,
)
from dps_studio.gui.main_window import MainWindow
from dps_studio.gui.result_views import RidgeView
from dps_studio.gui.styles import ACCENT


REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
CONFIG_PATH = REPOSITORY_ROOT / "configs" / "pdv_studio_defaults.toml"


def _window(qapp: QApplication, tmp_path: Path) -> MainWindow:
    """Two synthetic channels: a 0.63 GHz and a 0.68 GHz beat."""
    sample_rate_hz = 40.0e9
    time_s = 5.54e-4 + np.arange(8192, dtype=np.float64) / sample_rate_hz
    relative_s = time_s - time_s[0]
    values = np.column_stack(
        (
            time_s,
            np.sin(2.0 * np.pi * 0.63e9 * relative_s),
            np.sin(2.0 * np.pi * 0.68e9 * relative_s + 0.2),
        )
    )
    source = tmp_path / "task042_dual_channel.csv"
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
    window.resize(1366, 768)
    window.show()
    qapp.processEvents()
    return window


def _wait(window: MainWindow, launch: Any) -> None:
    loop = QEventLoop()
    state = {"timed_out": False, "error": None}

    def timeout() -> None:
        state["timed_out"] = True
        loop.quit()

    def failed(_generation: int, error_type: str, message: str, _traceback: str) -> None:
        state["error"] = f"{error_type}: {message}"
        loop.quit()

    window._analysis_adapter.finished.connect(loop.quit)
    window._analysis_adapter.failed.connect(failed)
    QTimer.singleShot(20_000, timeout)
    assert launch()
    loop.exec()
    assert not state["timed_out"]
    assert state["error"] is None
    assert not window._analysis_adapter.busy


def _corridor(window: MainWindow, channel: str, frequency_hz: float) -> RidgeCorridorConstraint:
    stft = window.analysis_session.stft_results[channel]
    return RidgeCorridorConstraint(
        control_times_s=np.asarray([stft.time_s[3], stft.time_s[-4]]),
        control_frequencies_hz=np.asarray([frequency_hz, frequency_hz]),
        half_width_hz=70.0e6,
    )


class _Click:
    """Minimal PyQtGraph click event for handle and segment gestures."""

    def __init__(
        self,
        button: Qt.MouseButton,
        modifiers: Qt.KeyboardModifier = Qt.KeyboardModifier.NoModifier,
        pos: QPointF | None = None,
    ) -> None:
        self._button = button
        self._modifiers = modifiers
        self._pos = pos if pos is not None else QPointF()
        self.accepted = False

    def button(self) -> Qt.MouseButton:
        return self._button

    def modifiers(self) -> Qt.KeyboardModifier:
        return self._modifiers

    def pos(self) -> QPointF:
        return self._pos

    def accept(self) -> None:
        self.accepted = True

    def ignore(self) -> None:
        self.accepted = False


def _drag_handle(qapp: QApplication, roi: Any, index: int, x_us: float, y_ghz: float) -> None:
    """Replay PyQtGraph's handle drag: clamped moves, then one finish."""
    handle = roi.getHandles()[index]
    target = roi.mapToScene(roi.mapFromParent(QPointF(x_us, y_ghz)))
    handle.movePoint(target, finish=False)
    for owner in list(handle.rois):
        owner.stateChangeFinished()
    qapp.processEvents()


def _upper(window: MainWindow, channel: str = "pdv_channel_1") -> ManualFrequencyBoundary:
    region = window.analysis_session.ridge_constraints[channel]
    assert isinstance(region, ManualFrequencyRegion)
    assert region.upper_boundary is not None
    return region.upper_boundary


def test_four_view_tab_is_gone_and_ridge_region_drag_lands_on_spectrogram(
    qapp: QApplication,
    tmp_path: Path,
) -> None:
    window = _window(qapp, tmp_path)
    try:
        assert not hasattr(window, "overview_view")
        assert window.science_tabs.count() == 6
        labels = [window.science_tabs.tabText(i) for i in range(window.science_tabs.count())]
        assert "四视图" not in labels
        _wait(window, window.run_automatic_analysis)
        qapp.processEvents()
        assert window.select_workflow_step(1)
        window.science_tabs.setCurrentWidget(window.ridge_view)
        qapp.processEvents()
        ridge_index = window.science_tabs.indexOf(window.ridge_view)
        spectrogram_index = window.science_tabs.indexOf(window.spectrogram_view)
        assert window.science_tabs.isTabEnabled(ridge_index)
        visited: list[int] = []
        window.science_tabs.currentChanged.connect(visited.append)

        lines = window.ridge_view._search_lines
        assert len(lines) == 2 and lines[1].movable
        lower, upper = lines[0].value(), lines[1].value()
        lines[1].setValue(upper - 0.25 * (upper - lower))
        lines[1].sigPositionChangeFinished.emit(lines[1])
        qapp.processEvents()

        assert not window.science_tabs.isTabEnabled(ridge_index)
        assert window.science_tabs.currentWidget() is window.spectrogram_view
        # One clean move: no detour through velocity, acceleration or comparison.
        assert visited == [spectrogram_index]
    finally:
        window.close()
        qapp.processEvents()


def test_existing_boundary_enters_vertex_adjust_mode_for_repeated_edits(
    qapp: QApplication,
    tmp_path: Path,
) -> None:
    window = _window(qapp, tmp_path)
    try:
        _wait(window, window.run_stft_analysis)
        window.guided_mode_radio.click()
        qapp.processEvents()
        stft = window.analysis_session.stft_results["pdv_channel_1"]
        times = np.asarray([stft.time_s[5], stft.time_s[len(stft.time_s) // 2], stft.time_s[-6]])
        region = ManualFrequencyRegion(
            upper_boundary=ManualFrequencyBoundary(times, np.asarray([0.78e9, 0.80e9, 0.78e9])),
            lower_boundary=ManualFrequencyBoundary(times[[0, 2]], np.asarray([0.50e9, 0.50e9])),
        )
        window._ridge_constraint_changed("pdv_channel_1", region)
        qapp.processEvents()
        controller = window.spectrogram_view.corridor_controller

        window.edit_upper_boundary_button.click()
        qapp.processEvents()
        assert controller.drawing and controller.edit_mode == "adjust"
        assert controller.active_boundary == "upper"
        assert controller.upper_point_count == 3
        assert "upper" in controller._boundary_rois  # existing vertices stay visible
        assert window.edit_upper_boundary_button.text() == "完成上边界编辑"
        assert window.undo_corridor_button.text() == "撤销上一步"
        assert window.guided_status_label.text() == (
            "调整现有控制点：直接拖动端点，点击线段可插入新点，右键控制点可删除；完成后点击按钮。"
        )
        roi = controller._boundary_rois["upper"]
        assert all(handle.isVisible() for handle in roi.getHandles())
        lower_roi = controller._boundary_rois["lower"]
        assert not any(handle.isVisible() for handle in lower_roi.getHandles())

        # Twenty consecutive drags on all three vertices without leaving the mode
        # and without tearing down the polyline under the pointer.
        for step in range(20):
            index = step % 3
            target_ghz = 0.70 + 0.01 * (step % 7)
            _drag_handle(qapp, roi, index, times[index] * 1.0e6, target_ghz)
            assert controller.drawing and controller.edit_mode == "adjust"
            assert controller._boundary_rois["upper"] is roi
            upper = _upper(window)
            assert upper.control_point_count == 3
            assert upper.control_frequencies_hz[index] == pytest.approx(target_ghz * 1.0e9)
        np.testing.assert_allclose(_upper(window).control_times_s, times)

        # A drag past the right neighbor is clamped, never reordered.
        _drag_handle(qapp, roi, 1, times[2] * 1.0e6 + 1.0, 0.79)
        clamped = _upper(window).control_times_s
        assert clamped[0] < clamped[1] < clamped[2]

        # Crossing the lower boundary is rejected and the vertex snaps back.
        before = _upper(window)
        _drag_handle(qapp, roi, 1, clamped[1] * 1.0e6, 0.40)
        assert _upper(window) is before
        assert "交叉" in window.guided_status_label.text()
        # The rejected geometry is rebuilt from the stored constraint after the event.
        roi = controller._boundary_rois["upper"]
        restored = roi.mapToParent(roi.getLocalHandlePositions()[1][1])
        assert restored.y() == pytest.approx(before.control_frequencies_hz[1] * 1.0e-9)
        assert controller.drawing and controller.edit_mode == "adjust"

        # Segment click inserts an ordered vertex; the mode stays active.
        segment = roi.segments[0]
        mid = QPointF(
            0.5 * (times[0] + clamped[1]) * 1.0e6,
            0.5 * (before.control_frequencies_hz[0] + before.control_frequencies_hz[1]) * 1.0e-9,
        )
        segment.mouseClickEvent(
            _Click(Qt.MouseButton.LeftButton, pos=segment.mapFromParent(roi.mapFromParent(mid)))
        )
        qapp.processEvents()
        inserted = _upper(window)
        assert inserted.control_point_count == 4
        assert np.all(np.diff(inserted.control_times_s) > 0.0)
        assert controller.edit_mode == "adjust" and controller.upper_point_count == 4
        assert window.upper_boundary_point_count_label.text() == "4"
        roi = controller._boundary_rois["upper"]
        assert len(roi.getHandles()) == 4
        _drag_handle(qapp, roi, 1, inserted.control_times_s[1] * 1.0e6, 0.74)
        assert _upper(window).control_frequencies_hz[1] == pytest.approx(0.74e9)

        # Right click removes a vertex; Shift+click is the keyboard-modifier fallback.
        roi.getHandles()[1].mouseClickEvent(_Click(Qt.MouseButton.RightButton))
        qapp.processEvents()
        assert _upper(window).control_point_count == 3
        roi = controller._boundary_rois["upper"]
        roi.getHandles()[1].mouseClickEvent(
            _Click(Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ShiftModifier)
        )
        qapp.processEvents()
        assert _upper(window).control_point_count == 2
        roi = controller._boundary_rois["upper"]
        roi.getHandles()[0].mouseClickEvent(_Click(Qt.MouseButton.RightButton))
        qapp.processEvents()
        assert _upper(window).control_point_count == 2
        assert "至少保留两个控制点" in window.guided_status_label.text()

        # Undo steps back through adjustments while staying in the mode.
        two_points = _upper(window)
        _drag_handle(qapp, roi, 0, two_points.control_times_s[0] * 1.0e6, 0.72)
        assert window.undo_corridor_button.isEnabled()
        window.undo_corridor_button.click()
        qapp.processEvents()
        np.testing.assert_array_equal(
            _upper(window).control_frequencies_hz, two_points.control_frequencies_hz
        )
        assert controller.edit_mode == "adjust"

        window.edit_upper_boundary_button.click()
        qapp.processEvents()
        assert not controller.drawing
        assert window.edit_upper_boundary_button.text() == "编辑上边界"
        assert _upper(window).control_point_count == 2
        assert all(handle.isVisible() for handle in controller._boundary_rois["upper"].getHandles())
    finally:
        window.close()
        qapp.processEvents()


def test_redraw_is_separate_from_adjust_and_draw_mode_finishes_on_double_click(
    qapp: QApplication,
    tmp_path: Path,
) -> None:
    window = _window(qapp, tmp_path)
    try:
        _wait(window, window.run_stft_analysis)
        window.guided_mode_radio.click()
        qapp.processEvents()
        controller = window.spectrogram_view.corridor_controller
        assert not window.redraw_upper_boundary_button.isEnabled()  # nothing to redraw yet

        # Draw mode for a missing boundary: clicks append, a double click finishes.
        window.edit_upper_boundary_button.click()
        qapp.processEvents()
        assert controller.edit_mode == "draw"
        assert window.redraw_upper_boundary_button.text() == "取消绘制"
        stft = window.analysis_session.stft_results["pdv_channel_1"]
        view_box = window.spectrogram_view.plot_widget.plotItem.vb

        class _SceneClick(_Click):
            def __init__(self, x_us: float, y_ghz: float, *, double: bool = False) -> None:
                super().__init__(Qt.MouseButton.LeftButton)
                self._scene = view_box.mapViewToScene(QPointF(x_us, y_ghz))
                self._double = double

            def scenePos(self) -> QPointF:  # noqa: N802 - PyQtGraph event API
                return self._scene

            def double(self) -> bool:
                return self._double

        first_us = float(stft.time_s[8]) * 1.0e6
        last_us = float(stft.time_s[-9]) * 1.0e6
        controller._scene_clicked(_SceneClick(first_us, 0.80))
        controller._scene_mouse_moved(view_box.mapViewToScene(QPointF(last_us, 0.82)))
        assert controller._rubber_band is not None and controller._rubber_band.isVisible()
        controller._scene_clicked(_SceneClick(last_us, 0.82))
        controller._scene_clicked(_SceneClick(last_us, 0.82, double=True))
        qapp.processEvents()
        assert not controller.drawing
        drawn = _upper(window)
        assert drawn.control_point_count == 2

        # Redraw starts from scratch; cancelling restores the confirmed boundary.
        assert window.redraw_upper_boundary_button.isEnabled()
        window.redraw_upper_boundary_button.click()
        qapp.processEvents()
        assert controller.edit_mode == "draw" and controller.upper_point_count == 0
        assert "upper" not in controller._boundary_rois
        assert controller._ghost_curve is not None
        window.redraw_upper_boundary_button.click()
        qapp.processEvents()
        assert not controller.drawing
        assert _upper(window) is drawn
        assert "upper" in controller._boundary_rois

        # Esc leaves vertex adjustment but keeps the applied vertex edits.
        window.edit_upper_boundary_button.click()
        qapp.processEvents()
        roi = controller._boundary_rois["upper"]
        _drag_handle(qapp, roi, 0, drawn.control_times_s[0] * 1.0e6, 0.75)
        window.action_cancel_corridor_drawing.trigger()
        qapp.processEvents()
        assert not controller.drawing
        assert _upper(window).control_frequencies_hz[0] == pytest.approx(0.75e9)
    finally:
        window.close()
        qapp.processEvents()


def test_dual_channel_views_keep_all_channels_and_fall_back_to_automatic(
    qapp: QApplication,
    tmp_path: Path,
) -> None:
    window = _window(qapp, tmp_path)
    try:
        _wait(window, window.run_automatic_analysis)
        window.guided_mode_radio.click()
        window._ridge_constraint_changed(
            "pdv_channel_1", _corridor(window, "pdv_channel_1", 0.63e9)
        )
        _wait(window, window.run_guided_analysis)
        qapp.processEvents()
        session = window.analysis_session
        automatic = session.channel_analyses
        assert set(session.valid_guided_channel_analyses) == {"pdv_channel_1"}

        for view in (window.ridge_view, window.velocity_view, window.acceleration_view):
            channels = [view.channel_combo.itemData(i) for i in range(view.channel_combo.count())]
            assert channels == ["pdv_channel_1", "pdv_channel_2"]
            assert view.select_result_target("guided", "pdv_channel_1")
            view.channel_combo.setCurrentIndex(view.channel_combo.findData("pdv_channel_2"))
            qapp.processEvents()
            assert view.result_source == "automatic"
            assert view.source_notice.isHidden()
            # Back on channel 1 the explicit Automatic choice is preserved.
            view.channel_combo.setCurrentIndex(view.channel_combo.findData("pdv_channel_1"))
            qapp.processEvents()
            assert view.result_source == "automatic"

        velocity = window.velocity_view
        velocity.channel_combo.setCurrentIndex(velocity.channel_combo.findData("pdv_channel_2"))
        qapp.processEvents()
        assert velocity.display_curve is not None
        np.testing.assert_array_equal(
            velocity.display_curve.getData()[1],
            build_display_velocity_curve(automatic["pdv_channel_2"]).values,
        )
        ridge = window.ridge_view
        ridge.channel_combo.setCurrentIndex(ridge.channel_combo.findData("pdv_channel_2"))
        qapp.processEvents()
        assert ridge.formal_curve is not None
        np.testing.assert_array_equal(
            ridge.formal_curve.getData()[1],
            automatic["pdv_channel_2"].signal_detection_result.refined_frequency_hz * 1e-9,
        )
        # Explicitly choosing Guided keeps Guided and shows a channel that has it.
        ridge.result_source_combo.setCurrentIndex(ridge.result_source_combo.findData("guided"))
        qapp.processEvents()
        assert ridge.result_source == "guided"
        assert ridge.channel_combo.currentData() == "pdv_channel_1"
        assert ridge.source_notice.isHidden() and ridge.formal_curve is not None

        # Export previews never substitute another source.
        assert not velocity.select_result_target("guided", "pdv_channel_2")
        assert velocity.result_source == "guided"
        assert not velocity.source_notice.isHidden()

        # A Guided run on channel 2 lands on channel 2's Guided result everywhere.
        spectrogram = window.spectrogram_view
        spectrogram.channel_combo.setCurrentIndex(spectrogram.channel_combo.findData("pdv_channel_2"))
        qapp.processEvents()
        assert window.guided_channel_label.text() == "pdv_channel_2"
        window._ridge_constraint_changed(
            "pdv_channel_2", _corridor(window, "pdv_channel_2", 0.68e9)
        )
        _wait(window, window.run_guided_analysis)
        qapp.processEvents()
        assert set(session.valid_guided_channel_analyses) == {"pdv_channel_1", "pdv_channel_2"}
        for view in (window.ridge_view, window.velocity_view, window.acceleration_view):
            assert view.result_source == "guided"
            assert view.channel_combo.currentData() == "pdv_channel_2"
            assert view.source_notice.isHidden()
    finally:
        window.close()
        qapp.processEvents()


def test_checkboxes_have_single_indicator_and_plots_drop_debug_text(
    qapp: QApplication,
    tmp_path: Path,
) -> None:
    window = _window(qapp, tmp_path)
    try:
        checks: list[QCheckBox] = [
            window.velocity_view.diagnostic_velocity_check,
            window.velocity_view.uncertainty_band_check,
            window.acceleration_view.diagnostic_velocity_check,
        ]
        assert all(check.icon().isNull() for check in checks)
        _wait(window, window.run_automatic_analysis)
        window.science_tabs.setCurrentWidget(window.velocity_view)
        qapp.processEvents()
        check = window.velocity_view.uncertainty_band_check
        assert check.isEnabled() and check.isVisible()
        accent = QColor(ACCENT)

        def accent_pixels() -> int:
            image = check.grab().toImage()
            return sum(
                1
                for x in range(image.width())
                for y in range(image.height())
                if image.pixelColor(x, y) == accent
            )

        check.setChecked(False)
        assert accent_pixels() == 0
        check.setChecked(True)
        filled = accent_pixels()
        assert filled >= 30  # one filled indicator box, no second icon box
        check.setChecked(False)

        spectrogram = window.spectrogram_view
        assert spectrogram.definition_label.isHidden()
        assert not any(
            label.isVisible() and "显示定义" in label.text()
            for label in spectrogram.findChildren(QLabel)
        )
        window.science_tabs.setCurrentWidget(window.ridge_view)
        qapp.processEvents()
        summary = window.ridge_view.quality_label.text()
        assert summary.startswith("可信 ") and "%" in summary
        assert "OUTSIDE_ANALYSIS_WINDOW=" not in summary and "MEASURED=" not in summary
        assert "MEASURED=" in window.ridge_view.quality_label.toolTip()
    finally:
        window.close()
        qapp.processEvents()


def test_preprocessing_wording_and_english_strings_are_finished(qapp: QApplication) -> None:
    manager = translation_manager()
    window = MainWindow(translation_manager=manager)
    try:
        combo = window.preprocess_filter_combo
        none_index = combo.findData(PreprocessFilterType.NONE.value)
        assert combo.itemText(none_index) == "无"
        assert combo.findData(PreprocessFilterType.DEMEAN.value) < 0
        assert window.preprocess_status_label.isHidden()
        assert window.stft_detrend_check.text() == "STFT 去均值"
    finally:
        window.close()
        qapp.processEvents()
    manager.install("en")
    english = MainWindow(translation_manager=manager)
    try:
        combo = english.preprocess_filter_combo
        assert combo.itemText(combo.findData(PreprocessFilterType.NONE.value)) == "None"
        assert english.preprocess_demean_check.text() == "Remove DC mean"
        assert english.stft_detrend_check.text() == "STFT demean"
        assert english.redraw_upper_boundary_button.text() == "Redraw"
        assert english.edit_upper_boundary_button.text() == "Edit Upper Boundary"
        ridge = RidgeView()
        line = ridge.tr(
            "正式可信帧 {measured} / {total} ({ratio:.1f}%) · 工作脊线覆盖 {coverage:.1f}%"
        )
        assert line.startswith("Trusted frames")
        assert ridge.tr("当前没有{source}。") == "No {source} is currently available."
        ridge.deleteLater()
    finally:
        english.close()
        manager.install("zh_CN")
        qapp.processEvents()

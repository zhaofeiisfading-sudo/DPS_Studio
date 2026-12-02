"""Single-page 2x2 synchronized overview displaying raw, sliced, STFT, and gapless display velocity."""

from __future__ import annotations

from collections.abc import Mapping

import numpy as np
import pyqtgraph as pg  # type: ignore[import-untyped]
from PySide6.QtCore import QRectF, QSignalBlocker, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QGridLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from dps_studio.core.export.bundle import build_display_velocity_curve
from dps_studio.core.models import SignalRecord
from dps_studio.core.quality import SignalState
from dps_studio.core.time_frequency import STFTResult
from dps_studio.core.workflow import ChannelAnalysis
from dps_studio.gui.display_preferences import DEFAULT_SPECTROGRAM_COLORMAP, spectrogram_colormap
from dps_studio.gui.icons import vector_icon
from dps_studio.gui.plot_chrome import (
    PlotActionButton,
    PlotSelector,
    add_plot_toolbar,
    style_plot_widget,
)
from dps_studio.gui.result_views import finite_velocity_view_range, relative_stft_magnitude_db


class OverviewQuadView(QWidget):
    """Single-page 2x2 synchronized summary across waveform, STFT, and velocity."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("overviewQuadView")
        self._records: Mapping[str, SignalRecord] = {}
        self._stft_results: Mapping[str, STFTResult] = {}
        self._automatic_analyses: Mapping[str, ChannelAnalysis] = {}
        self._guided_analyses: Mapping[str, ChannelAnalysis] = {}
        self._available_channels: tuple[str, ...] = ()
        self._analysis_range_s: tuple[float, float] | None = None
        self._floor_db: float = -60.0
        self._colormap_name: str = DEFAULT_SPECTROGRAM_COLORMAP

        root = QVBoxLayout(self)
        root.setContentsMargins(7, 6, 7, 5)
        toolbar = add_plot_toolbar(root, spacing=8)
        toolbar.addWidget(QLabel(self.tr("通道")))
        self.channel_combo = PlotSelector()
        self.channel_combo.setObjectName("overviewChannelSelector")
        self.channel_combo.currentIndexChanged.connect(self._render_current)
        toolbar.addWidget(self.channel_combo)

        toolbar.addWidget(QLabel(self.tr("结果来源")))
        self.result_source_combo = PlotSelector(
            {"automatic": self.tr("自动"), "guided": self.tr("人工范围")}
        )
        self.result_source_combo.setObjectName("overviewResultSourceSelector")
        self.result_source_combo.currentIndexChanged.connect(self._render_current)
        toolbar.addWidget(self.result_source_combo)

        self.link_x_check = QCheckBox(self.tr("时间轴联动"))
        self.link_x_check.setProperty("fullCaption", self.link_x_check.text())
        self.link_x_check.setObjectName("overviewLinkXCheck")
        self.link_x_check.setChecked(True)
        self.link_x_check.toggled.connect(self._update_x_links)
        toolbar.addWidget(self.link_x_check)

        toolbar.addStretch(1)
        self.fit_button = PlotActionButton(self.tr("全部视图"), "fit_view", show_icon=True)
        self.fit_button.setObjectName("overviewFitButton")
        self.fit_button.setIcon(vector_icon("fit_view"))
        self.fit_button.clicked.connect(self.fit_all_panels)
        toolbar.addWidget(self.fit_button)

        grid = QGridLayout()
        grid.setContentsMargins(0, 2, 0, 0)
        grid.setSpacing(6)
        root.addLayout(grid, 1)

        self.raw_plot = pg.PlotWidget(background="w")
        self.raw_plot.setObjectName("overviewRawPlot")
        self.slice_plot = pg.PlotWidget(background="w")
        self.slice_plot.setObjectName("overviewSlicePlot")
        self.stft_plot = pg.PlotWidget(background="w")
        self.stft_plot.setObjectName("overviewStftPlot")
        self.velocity_plot = pg.PlotWidget(background="w")
        self.velocity_plot.setObjectName("overviewVelocityPlot")

        self.plot_widgets = (
            self.raw_plot,
            self.slice_plot,
            self.stft_plot,
            self.velocity_plot,
        )
        titles_and_axes = (
            (self.raw_plot, self.tr("原始 / 预处理信号"), self.tr("电压"), "mV"),
            (self.slice_plot, self.tr("分析区截取信号"), self.tr("电压"), "mV"),
            (self.stft_plot, self.tr("时频谱图与脊线"), self.tr("频率"), "GHz"),
            (self.velocity_plot, self.tr("连续速度曲线"), self.tr("速度"), "m/s"),
        )
        for widget, title, left_label, left_unit in titles_and_axes:
            style_plot_widget(widget)
            widget.plotItem.hideButtons()
            widget.setTitle(title, color="#1e293b", size="10pt")
            widget.setLabel("bottom", self.tr("时间"), units="μs")
            widget.setLabel("left", left_label, units=left_unit)

        grid.addWidget(self.raw_plot, 0, 0)
        grid.addWidget(self.slice_plot, 0, 1)
        grid.addWidget(self.stft_plot, 1, 0)
        grid.addWidget(self.velocity_plot, 1, 1)

        self._update_x_links(True)

    def _update_x_links(self, linked: bool) -> None:
        for plot in (self.slice_plot, self.stft_plot):
            plot.setXLink(self.velocity_plot if linked else None)

    def set_colormap(self, name: str) -> None:
        self._colormap_name = name
        self._render_current()

    def set_records(
        self,
        records: Mapping[str, SignalRecord],
        analysis_range_s: tuple[float, float] | None = None,
    ) -> None:
        self._records = records
        self._analysis_range_s = analysis_range_s
        self._available_channels = tuple(records)
        self._sync_channel_selector()
        self._render_current()

    def set_analysis_range(self, analysis_range_s: tuple[float, float] | None) -> None:
        self._analysis_range_s = analysis_range_s
        self._render_current()

    def set_stft_results(
        self,
        stft_results: Mapping[str, STFTResult],
        *,
        relative_db_floor: float,
    ) -> None:
        self._stft_results = stft_results
        self._floor_db = float(relative_db_floor)
        self._render_current()

    def set_result_sets(
        self,
        automatic_analyses: Mapping[str, ChannelAnalysis],
        guided_analyses: Mapping[str, ChannelAnalysis],
        *,
        relative_db_floor: float,
        available_channel_names: tuple[str, ...] | None = None,
    ) -> None:
        self._automatic_analyses = automatic_analyses
        self._guided_analyses = guided_analyses
        self._floor_db = float(relative_db_floor)
        if available_channel_names is not None:
            self._available_channels = tuple(available_channel_names)
        previous_source = self.result_source_combo.currentData()
        blocker = QSignalBlocker(self.result_source_combo)
        self.result_source_combo.clear()
        if automatic_analyses:
            self.result_source_combo.addItem(self.tr("自动结果"), "automatic")
        if guided_analyses:
            self.result_source_combo.addItem(self.tr("人工范围结果"), "guided")
        idx = self.result_source_combo.findData(previous_source)
        self.result_source_combo.setCurrentIndex(max(idx, 0))
        self.result_source_combo.setEnabled(self.result_source_combo.count() > 0)
        del blocker
        self._sync_channel_selector()
        self._render_current()

    def clear_stft_and_results(self) -> None:
        self._stft_results = {}
        self._automatic_analyses = {}
        self._guided_analyses = {}
        blocker = QSignalBlocker(self.result_source_combo)
        self.result_source_combo.clear()
        self.result_source_combo.setEnabled(False)
        del blocker
        self._render_current()

    def clear_results(self) -> None:
        self._records = {}
        self._analysis_range_s = None
        self._available_channels = ()
        self._sync_channel_selector()
        self.clear_stft_and_results()

    def fit_all_panels(self) -> None:
        for plot in self.plot_widgets:
            plot.autoRange()

    def _sync_channel_selector(self) -> None:
        previous = self.channel_combo.currentData()
        blocker = QSignalBlocker(self.channel_combo)
        self.channel_combo.clear()
        for name in self._available_channels:
            self.channel_combo.addItem(name, name)
        idx = self.channel_combo.findData(previous)
        self.channel_combo.setCurrentIndex(max(idx, 0))
        self.channel_combo.setEnabled(bool(self._available_channels))
        del blocker

    def _active_analysis(self, channel_name: str) -> ChannelAnalysis | None:
        source = str(self.result_source_combo.currentData() or "automatic")
        if source == "guided" and channel_name in self._guided_analyses:
            return self._guided_analyses[channel_name]
        return self._automatic_analyses.get(channel_name)

    def _render_current(self, _index: int = 0) -> None:
        for plot in self.plot_widgets:
            plot.clear()
        channel_name = self.channel_combo.currentData()
        if not isinstance(channel_name, str) or channel_name not in self._records:
            return
        record = self._records[channel_name]
        t_us = record.time_s * 1.0e6
        v_mv = record.voltage_v * 1.0e3

        raw_curve = self.raw_plot.plot(
            t_us,
            v_mv,
            pen=pg.mkPen("#0072B2", width=1.0),
            connect="finite",
        )
        raw_curve.setClipToView(True)
        if self._analysis_range_s is not None:
            r_start_s, r_end_s = self._analysis_range_s
            region = pg.LinearRegionItem(
                values=(r_start_s * 1.0e6, r_end_s * 1.0e6),
                orientation=pg.LinearRegionItem.Vertical,
                brush=pg.mkBrush(11, 111, 164, 24),
                pen=pg.mkPen("#0b6fa4", width=1.0),
                movable=False,
            )
            self.raw_plot.addItem(region)
            mask = (record.time_s >= r_start_s) & (record.time_s <= r_end_s)
            slice_curve = self.slice_plot.plot(
                t_us[mask],
                v_mv[mask],
                pen=pg.mkPen("#0072B2", width=1.0),
                connect="finite",
            )
            slice_curve.setClipToView(True)
        else:
            slice_curve = self.slice_plot.plot(
                t_us,
                v_mv,
                pen=pg.mkPen("#0072B2", width=1.0),
                connect="finite",
            )
            slice_curve.setClipToView(True)
        self.raw_plot.autoRange()
        self.slice_plot.autoRange()

        analysis = self._active_analysis(channel_name)
        stft = (
            analysis.stft_result
            if analysis is not None
            else self._stft_results.get(channel_name)
        )
        if stft is not None:
            image_item = pg.ImageItem(axisOrder="row-major")
            image_item.setColorMap(spectrogram_colormap(self._colormap_name))
            display_db = relative_stft_magnitude_db(stft, floor_db=self._floor_db)
            image_item.setImage(display_db, autoLevels=False, levels=(self._floor_db, 0.0))
            stft_t_us = stft.time_s * 1.0e6
            stft_f_ghz = stft.frequency_hz * 1.0e-9
            dt_us = float(np.median(np.diff(stft_t_us))) if stft_t_us.size > 1 else 1.0
            df_ghz = float(np.median(np.diff(stft_f_ghz))) if stft_f_ghz.size > 1 else 1.0
            image_item.setRect(
                QRectF(
                    float(stft_t_us[0] - 0.5 * dt_us),
                    float(stft_f_ghz[0] - 0.5 * df_ghz),
                    float(stft_t_us[-1] - stft_t_us[0] + dt_us),
                    float(stft_f_ghz[-1] - stft_f_ghz[0] + df_ghz),
                )
            )
            self.stft_plot.addItem(image_item)
            if analysis is not None:
                working_ghz = analysis.working_frequency_hz * 1.0e-9
                self.stft_plot.plot(
                    stft_t_us,
                    working_ghz,
                    pen=pg.mkPen("#CBD5E1", width=1.2, style=Qt.PenStyle.DashLine),
                    connect="finite",
                )
                states = analysis.signal_detection_result.signal_states
                formal_ghz = np.where(
                    [s is SignalState.MEASURED for s in states],
                    analysis.signal_detection_result.refined_frequency_hz * 1.0e-9,
                    np.nan,
                )
                self.stft_plot.plot(
                    stft_t_us,
                    formal_ghz,
                    pen=pg.mkPen("#D55E00", width=2.0),
                    connect="finite",
                )
            self.stft_plot.autoRange()

        if analysis is not None:
            v_t_us = analysis.stft_result.time_s * 1.0e6
            display_curve = build_display_velocity_curve(analysis).values
            self.velocity_plot.plot(
                v_t_us,
                display_curve,
                pen=pg.mkPen("#6C5CE7", width=2.0),
                connect="finite",
                name=self.tr("连续显示速度"),
            )
            self.velocity_plot.plot(
                v_t_us,
                analysis.corrected_velocity_m_s,
                pen=pg.mkPen("#D55E00", width=1.2, style=Qt.PenStyle.DashLine),
                connect="finite",
                name=self.tr("正式门控速度"),
            )
            self.velocity_plot.setXRange(float(v_t_us[0]), float(v_t_us[-1]), padding=0.0)
            y_bounds = finite_velocity_view_range((display_curve,))
            if y_bounds is not None:
                self.velocity_plot.setYRange(*y_bounds, padding=0.0)


__all__ = ["OverviewQuadView"]

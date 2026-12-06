"""Desktop batch directory processing dialog reusing the shared headless runner."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import datetime
from pathlib import Path
from threading import Event

from PySide6.QtCore import QThread, QUrl, Signal
from PySide6.QtGui import QCloseEvent, QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from dps_studio.cli import BatchItemResult, discover_batch_inputs, run_batch_analysis
from dps_studio.cli_config import TIME_SCALES, VOLTAGE_SCALES, read_config


class _BatchWorkerThread(QThread):
    """Execute run_batch_analysis off the GUI thread."""

    item_completed = Signal(int, int, object)
    finished_summary = Signal(object)
    failed_error = Signal(str)

    def __init__(
        self,
        *,
        input_dir: Path,
        output_dir: Path,
        config: Mapping[str, object],
        pattern: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._input_dir = input_dir
        self._output_dir = output_dir
        self._config = dict(config)
        self._pattern = pattern
        self._cancel_event = Event()

    def request_cancel(self) -> None:
        self._cancel_event.set()

    def run(self) -> None:
        try:
            summary = run_batch_analysis(
                self._input_dir,
                self._output_dir,
                self._config,
                self._pattern,
                item_callback=lambda idx, total, item: self.item_completed.emit(idx, total, item),
                cancel_check=self._cancel_event.is_set,
            )
        except Exception as exc:
            self.failed_error.emit(str(exc))
            return
        self.finished_summary.emit(summary)


class BatchAnalysisDialog(QDialog):
    """Configure and execute batch waveform processing from the desktop GUI."""

    def __init__(
        self,
        current_parameters_factory: Callable[[], dict[str, object]],
        *,
        default_output_dir: Path | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._current_parameters_factory = current_parameters_factory
        self._default_output_dir = default_output_dir
        self._worker: _BatchWorkerThread | None = None
        self._last_output_dir: Path | None = None

        self.setObjectName("batchAnalysisDialog")
        self.setWindowTitle(self.tr("批量处理波形文件夹"))
        self.setMinimumSize(700, 540)

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(10)

        paths_group = QGroupBox(self.tr("输入与输出目录"))
        paths_form = QFormLayout(paths_group)

        input_row = QHBoxLayout()
        self.input_dir_edit = QLineEdit()
        self.input_dir_edit.setObjectName("batchInputDirEdit")
        self.input_dir_edit.setPlaceholderText(self.tr("选择包含 .csv / .dat / .txt 的输入文件夹…"))
        self.browse_input_button = QPushButton(self.tr("选择…"))
        self.browse_input_button.setObjectName("batchBrowseInputButton")
        input_row.addWidget(self.input_dir_edit, 1)
        input_row.addWidget(self.browse_input_button)
        paths_form.addRow(self.tr("输入文件夹"), input_row)

        pattern_row = QHBoxLayout()
        self.pattern_edit = QLineEdit("*.csv;*.dat;*.txt")
        self.pattern_edit.setObjectName("batchPatternEdit")
        self.pattern_edit.setToolTip(self.tr("支持分号或逗号分隔多个通配符，例如 *.csv;*.dat;*.txt"))
        self.matched_count_label = QLabel(self.tr("匹配 0 个文件"))
        self.matched_count_label.setObjectName("batchMatchedCountLabel")
        pattern_row.addWidget(self.pattern_edit, 1)
        pattern_row.addWidget(self.matched_count_label)
        paths_form.addRow(self.tr("文件匹配"), pattern_row)

        output_row = QHBoxLayout()
        self.output_dir_edit = QLineEdit(str(default_output_dir) if default_output_dir else "")
        self.output_dir_edit.setObjectName("batchOutputDirEdit")
        self.output_dir_edit.setPlaceholderText(self.tr("选择输出根目录（禁止 data/raw）…"))
        self.browse_output_button = QPushButton(self.tr("选择…"))
        self.browse_output_button.setObjectName("batchBrowseOutputButton")
        output_row.addWidget(self.output_dir_edit, 1)
        output_row.addWidget(self.browse_output_button)
        paths_form.addRow(self.tr("输出根目录"), output_row)
        root.addWidget(paths_group)

        params_group = QGroupBox(self.tr("批处理参数来源"))
        params_layout = QVBoxLayout(params_group)
        self.use_current_radio = QRadioButton(
            self.tr("使用当前界面参数（自动识别分隔符/表头与 1–3 列电压 --auto-columns）")
        )
        self.use_current_radio.setObjectName("batchUseCurrentRadio")
        self.use_current_radio.setChecked(True)
        self.use_config_radio = QRadioButton(
            self.tr("使用外部配置文件 (.toml / .json)")
        )
        self.use_config_radio.setObjectName("batchUseConfigRadio")
        self.param_source_group = QButtonGroup(self)
        self.param_source_group.addButton(self.use_current_radio)
        self.param_source_group.addButton(self.use_config_radio)
        params_layout.addWidget(self.use_current_radio)

        units_row = QHBoxLayout()
        units_row.setContentsMargins(22, 0, 0, 0)
        units_row.addWidget(QLabel(self.tr("时间单位")))
        self.time_unit_combo = QComboBox()
        self.time_unit_combo.setObjectName("batchTimeUnitCombo")
        for unit in TIME_SCALES:
            self.time_unit_combo.addItem(unit, unit)
        units_row.addWidget(self.time_unit_combo)
        units_row.addSpacing(12)
        units_row.addWidget(QLabel(self.tr("电压单位")))
        self.voltage_unit_combo = QComboBox()
        self.voltage_unit_combo.setObjectName("batchVoltageUnitCombo")
        for unit in VOLTAGE_SCALES:
            self.voltage_unit_combo.addItem(unit, unit)
        units_row.addWidget(self.voltage_unit_combo)
        units_row.addStretch(1)
        params_layout.addLayout(units_row)

        self.current_summary_label = QLabel()
        self.current_summary_label.setObjectName("batchCurrentSummaryLabel")
        self.current_summary_label.setWordWrap(True)
        self.current_summary_label.setContentsMargins(22, 0, 0, 0)
        params_layout.addWidget(self.current_summary_label)

        params_layout.addWidget(self.use_config_radio)
        cfg_row = QHBoxLayout()
        cfg_row.setContentsMargins(22, 0, 0, 0)
        self.config_path_edit = QLineEdit()
        self.config_path_edit.setObjectName("batchConfigPathEdit")
        self.config_path_edit.setPlaceholderText(self.tr("选择 .toml 或 .json 参数文件…"))
        self.browse_config_button = QPushButton(self.tr("浏览…"))
        self.browse_config_button.setObjectName("batchBrowseConfigButton")
        cfg_row.addWidget(self.config_path_edit, 1)
        cfg_row.addWidget(self.browse_config_button)
        params_layout.addLayout(cfg_row)
        root.addWidget(params_group)

        progress_row = QHBoxLayout()
        self.progress_bar = QProgressBar()
        self.progress_bar.setObjectName("batchProgressBar")
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setRange(0, 1)
        self.progress_bar.setValue(0)
        self.status_label = QLabel(self.tr("就绪。"))
        self.status_label.setObjectName("batchStatusLabel")
        progress_row.addWidget(self.progress_bar, 1)
        progress_row.addWidget(self.status_label, 1)
        root.addLayout(progress_row)

        self.results_table = QTableWidget(0, 4)
        self.results_table.setObjectName("batchResultsTable")
        self.results_table.setHorizontalHeaderLabels(
            [self.tr("文件"), self.tr("状态"), self.tr("结果目录"), self.tr("说明")]
        )
        self.results_table.setAlternatingRowColors(True)
        self.results_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.results_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.results_table.horizontalHeader().setStretchLastSection(True)
        root.addWidget(self.results_table, 1)

        buttons = QHBoxLayout()
        self.open_output_button = QPushButton(self.tr("打开输出目录"))
        self.open_output_button.setObjectName("batchOpenOutputButton")
        self.open_output_button.setEnabled(False)
        buttons.addWidget(self.open_output_button)
        buttons.addStretch(1)
        self.cancel_button = QPushButton(self.tr("取消"))
        self.cancel_button.setObjectName("batchCancelButton")
        self.cancel_button.setEnabled(False)
        self.start_button = QPushButton(self.tr("开始批量分析"))
        self.start_button.setObjectName("batchStartButton")
        self.start_button.setProperty("variant", "primary")
        self.close_button = QPushButton(self.tr("关闭"))
        self.close_button.setObjectName("batchCloseButton")
        buttons.addWidget(self.cancel_button)
        buttons.addWidget(self.start_button)
        buttons.addWidget(self.close_button)
        root.addLayout(buttons)

        self.browse_input_button.clicked.connect(self._choose_input_dir)
        self.browse_output_button.clicked.connect(self._choose_output_dir)
        self.browse_config_button.clicked.connect(self._choose_config_file)
        self.input_dir_edit.textChanged.connect(self._refresh_matched_count)
        self.pattern_edit.textChanged.connect(self._refresh_matched_count)
        self.use_current_radio.toggled.connect(self._update_mode_states)
        self.start_button.clicked.connect(self.start_batch)
        self.cancel_button.clicked.connect(self._cancel_batch)
        self.open_output_button.clicked.connect(self._open_output_dir)
        self.close_button.clicked.connect(self.close)

        self._refresh_current_summary()
        self._update_mode_states()
        self._refresh_matched_count()

    def _refresh_current_summary(self) -> None:
        cfg = self._current_parameters_factory()
        raw_wl = cfg.get("vacuum_wavelength_m", 1.55e-6)
        raw_ang = cfg.get("measurement_angle_deg", 0.0)
        wl_nm = (float(raw_wl) if isinstance(raw_wl, (int, float)) and not isinstance(raw_wl, bool) else 1.55e-6) * 1.0e9
        ang = float(raw_ang) if isinstance(raw_ang, (int, float)) and not isinstance(raw_ang, bool) else 0.0
        mat = str(cfg.get("window_material", "LiF"))
        prof = str(cfg.get("profile", "balanced"))
        pre = str(cfg.get("preprocess_filter", "none"))
        if cfg.get("preprocess_demean") is True:
            pre = f"{pre} + {self.tr('去直流')}"
        stft_mode = (
            self.tr("STFT 去均值") if cfg.get("stft_detrend") is True else self.tr("普通 STFT")
        )
        pre = f"{pre} · {stft_mode}"
        self.current_summary_label.setText(
            self.tr(
                "当前参数：{wl:.6g} nm · 窗口 {mat} · 角度 {ang:.6g}° · 配置 {prof} · 预处理 {pre}"
            ).format(wl=wl_nm, mat=mat, ang=ang, prof=prof, pre=pre)
        )

    def _update_mode_states(self) -> None:
        use_current = self.use_current_radio.isChecked()
        running = self._worker is not None and self._worker.isRunning()
        self.time_unit_combo.setEnabled(use_current and not running)
        self.voltage_unit_combo.setEnabled(use_current and not running)
        self.config_path_edit.setEnabled((not use_current) and not running)
        self.browse_config_button.setEnabled((not use_current) and not running)

    def _refresh_matched_count(self) -> None:
        text = self.input_dir_edit.text().strip()
        if not text:
            self.matched_count_label.setText(self.tr("匹配 0 个文件"))
            return
        try:
            files = discover_batch_inputs(Path(text), self.pattern_edit.text())
        except (OSError, ValueError):
            self.matched_count_label.setText(self.tr("目录无效"))
            return
        self.matched_count_label.setText(self.tr("匹配 {count} 个文件").format(count=len(files)))

    def _choose_input_dir(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, self.tr("选择输入波形文件夹"), self.input_dir_edit.text())
        if chosen:
            self.input_dir_edit.setText(chosen)

    def _choose_output_dir(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, self.tr("选择批处理输出根目录"), self.output_dir_edit.text())
        if chosen:
            self.output_dir_edit.setText(chosen)

    def _choose_config_file(self) -> None:
        chosen, _ = QFileDialog.getOpenFileName(
            self,
            self.tr("选择批处理配置文件"),
            "",
            self.tr("配置文件 (*.toml *.json);;所有文件 (*)"),
        )
        if chosen:
            self.config_path_edit.setText(chosen)

    def _resolve_batch_config(self) -> dict[str, object]:
        if self.use_config_radio.isChecked():
            raw_path = self.config_path_edit.text().strip()
            if not raw_path:
                raise ValueError(self.tr("请选择外部配置文件。"))
            return read_config(Path(raw_path))
        cfg = dict(self._current_parameters_factory())
        cfg["auto_columns"] = True
        cfg["time_unit"] = str(self.time_unit_combo.currentData() or "s")
        cfg["voltage_units"] = str(self.voltage_unit_combo.currentData() or "V")
        return cfg

    @staticmethod
    def _allocate_batch_output_dir(output_root: Path) -> Path:
        resolved = output_root.expanduser().resolve()
        if not resolved.is_dir() or (
            not (resolved / "batch_summary.json").exists() and not any(resolved.iterdir())
        ):
            return resolved
        stamp = datetime.now().strftime("batch_%Y%m%d_%H%M%S")
        candidate = resolved / stamp
        for suffix in range(1, 10_000):
            target = candidate if suffix == 1 else resolved / f"{stamp}_{suffix}"
            if not target.exists():
                return target
        raise OSError(f"Unable to allocate unique batch folder under {resolved}")

    def start_batch(self) -> bool:
        """Validate inputs and start background batch processing."""
        if self._worker is not None and self._worker.isRunning():
            return False
        input_text = self.input_dir_edit.text().strip()
        output_text = self.output_dir_edit.text().strip()
        if not input_text:
            QMessageBox.warning(self, self.tr("批量处理"), self.tr("请先选择输入文件夹。"))
            return False
        if not output_text:
            QMessageBox.warning(self, self.tr("批量处理"), self.tr("请先选择输出根目录。"))
            return False

        input_dir = Path(input_text).expanduser().resolve()
        output_root = Path(output_text).expanduser().resolve()
        pattern = self.pattern_edit.text().strip() or "*.csv;*.dat;*.txt"
        try:
            sources = discover_batch_inputs(input_dir, pattern)
            if not sources:
                raise ValueError(self.tr("输入目录中未找到匹配文件。"))
            config = self._resolve_batch_config()
            parts = tuple(part.casefold() for part in output_root.parts)
            if any(pair == ("data", "raw") for pair in zip(parts, parts[1:], strict=False)):
                raise ValueError(self.tr("禁止将输出目录设置在 data/raw 内。"))
            output_dir = self._allocate_batch_output_dir(output_root)
        except Exception as exc:
            QMessageBox.critical(self, self.tr("批量处理参数错误"), str(exc))
            return False

        self.results_table.setRowCount(0)
        self.progress_bar.setRange(0, len(sources))
        self.progress_bar.setValue(0)
        self.status_label.setText(self.tr("正在批量处理（0 / {total}）…").format(total=len(sources)))
        self._last_output_dir = output_dir

        worker = _BatchWorkerThread(
            input_dir=input_dir,
            output_dir=output_dir,
            config=config,
            pattern=pattern,
            parent=self,
        )
        worker.item_completed.connect(self._on_item_completed)
        worker.finished_summary.connect(self._on_finished)
        worker.failed_error.connect(self._on_failed)
        self._worker = worker
        self._set_running(True)
        worker.start()
        return True

    def _set_running(self, running: bool) -> None:
        self.start_button.setEnabled(not running)
        self.cancel_button.setEnabled(running)
        self.close_button.setEnabled(not running)
        self.input_dir_edit.setEnabled(not running)
        self.browse_input_button.setEnabled(not running)
        self.output_dir_edit.setEnabled(not running)
        self.browse_output_button.setEnabled(not running)
        self.pattern_edit.setEnabled(not running)
        self.use_current_radio.setEnabled(not running)
        self.use_config_radio.setEnabled(not running)
        self._update_mode_states()

    def _cancel_batch(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._worker.request_cancel()
            self.status_label.setText(self.tr("正在取消后续文件…"))
            self.cancel_button.setEnabled(False)

    def _on_item_completed(self, index: int, total: int, item: BatchItemResult) -> None:
        row = self.results_table.rowCount()
        self.results_table.insertRow(row)
        status = item["status"]
        out_name = Path(item["output_directory"]).name if status == "ok" else "—"
        channels = item["channels"]
        if status != "ok":
            note = item.get("error", "")
        elif any(channel["measured_frames"] == 0 for channel in channels.values()):
            note = self.tr("警告：0 有效帧")
        elif item["band_adjusted"]:
            bands = dict.fromkeys(
                f"{channels[name]['min_freq_hz'] / 1e9:g}–{channels[name]['max_freq_hz'] / 1e9:g}"
                for name in item.get("adjusted_channels", ())
            )
            note = self.tr("完成 · 自动调频 {bands} GHz").format(bands=" / ".join(bands))
        else:
            note = self.tr("完成")
        values = (Path(item["source_path"]).name, status.upper(), out_name, note)
        for col, text in enumerate(values):
            self.results_table.setItem(row, col, QTableWidgetItem(text))
        self.progress_bar.setValue(index)
        self.status_label.setText(self.tr("正在批量处理（{idx} / {total}）…").format(idx=index, total=total))

    def _on_finished(self, summary_obj: object) -> None:
        self._set_running(False)
        self._worker = None
        summary = summary_obj if isinstance(summary_obj, dict) else {}
        succeeded = int(summary.get("succeeded", 0))
        failed = int(summary.get("failed", 0))
        cancelled = bool(summary.get("cancelled", False))
        out_dir = summary.get("output_directory")
        if isinstance(out_dir, str):
            self._last_output_dir = Path(out_dir)
        self.open_output_button.setEnabled(
            self._last_output_dir is not None and self._last_output_dir.is_dir()
        )
        if cancelled:
            self.status_label.setText(
                self.tr("已取消：成功 {ok}，失败 {fail}。").format(ok=succeeded, fail=failed)
            )
        else:
            self.status_label.setText(
                self.tr("批量处理完成：成功 {ok}，失败 {fail}。").format(ok=succeeded, fail=failed)
            )

    def _on_failed(self, message: str) -> None:
        self._set_running(False)
        self._worker = None
        self.status_label.setText(self.tr("批量处理失败：{msg}").format(msg=message))
        QMessageBox.critical(self, self.tr("批量处理失败"), message)

    def _open_output_dir(self) -> None:
        if self._last_output_dir is not None and self._last_output_dir.is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._last_output_dir)))

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        if self._worker is not None and self._worker.isRunning():
            self._worker.request_cancel()
            self._worker.wait(5000)
        event.accept()


__all__ = ["BatchAnalysisDialog"]

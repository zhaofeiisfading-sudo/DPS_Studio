from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np
import pyqtgraph as pg  # type: ignore[import-untyped]
from PySide6.QtCore import QEventLoop, QSettings, QTimer
from PySide6.QtWidgets import QApplication

from dps_studio.core.preprocessing import PreprocessFilterType
from dps_studio.gui.app import translation_manager
from dps_studio.gui.batch_dialog import BatchAnalysisDialog
from dps_studio.gui.data_controller import DataImportController, SignalLoadRequest, ChannelImportSpec
from dps_studio.gui.main_window import MainWindow


def _write_mixed_waveforms(directory: Path) -> tuple[Path, Path]:
    directory.mkdir(parents=True, exist_ok=True)
    fs = 20.0e9
    time_s = np.arange(8192, dtype=np.float64) / fs
    beat = np.where(time_s >= 150.0e-9, 1.0 * np.sin(2.0 * np.pi * 1.8e9 * time_s), 0.0)
    clutter = 0.5 + 0.4 * np.sin(2.0 * np.pi * 15.0e6 * time_s)
    csv_path = directory / "shot_gui_1.csv"
    dat_path = directory / "shot_gui_2.dat"
    np.savetxt(csv_path, np.column_stack((time_s, beat + clutter)), delimiter=",")
    np.savetxt(dat_path, np.column_stack((time_s, beat + clutter)), delimiter=" ")
    return csv_path, dat_path


def _load_one_file(window: MainWindow, path: Path) -> None:
    loaded = DataImportController().load(
        SignalLoadRequest(
            path=path,
            time_column=0,
            channels=(ChannelImportSpec("pdv_channel_1", 1, 1.0),),
            delimiter=",",
            has_header=False,
            encoding="utf-8",
            time_scale=1.0,
        )
    )
    window.set_loaded_result(loaded)


def _run_auto(window: MainWindow) -> None:
    loop = QEventLoop()
    window._analysis_adapter.finished.connect(loop.quit)
    window._analysis_adapter.failed.connect(loop.quit)
    QTimer.singleShot(25_000, loop.quit)
    assert window.run_automatic_analysis()
    loop.exec()


def test_gui_preprocessing_uncertainty_config_io_and_stale_banner(
    qapp: QApplication,
    tmp_path: Path,
) -> None:
    csv_path, _ = _write_mixed_waveforms(tmp_path / "inputs")
    window = MainWindow(
        translation_manager=translation_manager(),
        settings=QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat),
    )
    window.show()
    qapp.processEvents()
    try:
        # The removed four-view tab must not come back; no plot swallows drag-and-drop.
        assert not hasattr(window, "overview_view")
        assert window.science_tabs.count() == 6
        for view in (window.spectrogram_view, window.ridge_view, window.velocity_view):
            assert not view.plot_widget.acceptDrops()
            assert not view.plot_widget.viewport().acceptDrops()

        _load_one_file(window, csv_path)
        assert not window.stale_result_banner.isVisible()

        raw_v = window.analysis_session.raw_records["pdv_channel_1"].voltage_v.copy()

        # Apply highpass preprocessing filter via GUI controls.
        hp_idx = window.preprocess_filter_combo.findData(PreprocessFilterType.HIGHPASS.value)
        assert hp_idx >= 0
        window.preprocess_filter_combo.setCurrentIndex(hp_idx)
        window.preprocess_low_freq_spin.setValue(100.0)
        assert window._apply_preprocessing()
        filtered_v = window.analysis_session.records["pdv_channel_1"].voltage_v
        assert not np.allclose(filtered_v, raw_v)
        assert window.analysis_session.run_configuration is not None
        assert window.analysis_session.run_configuration.preprocessing_config.filter_type is PreprocessFilterType.HIGHPASS

        # Export TOML + JSON configs, reset, and re-import TOML cleanly.
        toml_cfg = tmp_path / "saved.toml"
        json_cfg = tmp_path / "saved.json"
        window.export_parameter_config_to_path(toml_cfg)
        window.export_parameter_config_to_path(json_cfg)
        assert window._reset_preprocessing()
        np.testing.assert_array_equal(
            window.analysis_session.records["pdv_channel_1"].voltage_v,
            raw_v,
        )
        window.import_parameter_config_from_path(toml_cfg)
        assert window.analysis_session.run_configuration.preprocessing_config.filter_type is PreprocessFilterType.HIGHPASS

        # Run full automatic analysis -> Velocity uncertainty band + stale banner lifecycle
        _run_auto(window)
        assert window.science_tabs.isTabEnabled(window.science_tabs.indexOf(window.velocity_view))
        assert not window.stale_result_banner.isVisible()

        # Toggle Dolan +-1 sigma uncertainty band on VelocityView
        window.velocity_view.uncertainty_band_check.setChecked(True)
        qapp.processEvents()
        fill_items = [
            item
            for item in window.velocity_view.plot_widget.items()
            if isinstance(item, pg.FillBetweenItem)
        ]
        assert fill_items

        # Modify STFT parameter after compute -> stale banner must appear
        window.window_length_spin.setValue(window.window_length_spin.value() + 64)
        qapp.processEvents()
        assert window.stale_result_banner.isVisible()
    finally:
        window.close()
        qapp.processEvents()


def test_gui_batch_dialog_processes_mixed_csv_and_dat_directory(
    qapp: QApplication,
    tmp_path: Path,
) -> None:
    in_dir = tmp_path / "batch_in"
    out_dir = tmp_path / "batch_out"
    out_dir.mkdir()
    _write_mixed_waveforms(in_dir)

    window = MainWindow(
        translation_manager=translation_manager(),
        settings=QSettings(str(tmp_path / "batch_settings.ini"), QSettings.Format.IniFormat),
    )
    dialog = BatchAnalysisDialog(
        window.current_parameter_config_dict,
        default_output_dir=out_dir,
        parent=window,
    )
    try:
        assert window.action_batch_analysis in window.main_toolbar.actions()
        dialog.input_dir_edit.setText(str(in_dir))
        dialog.output_dir_edit.setText(str(out_dir))
        assert "2" in dialog.matched_count_label.text()

        loop = QEventLoop()
        assert dialog.start_batch()
        assert dialog._worker is not None
        dialog._worker.finished_summary.connect(lambda _s: loop.quit())
        dialog._worker.failed_error.connect(lambda _e: loop.quit())
        QTimer.singleShot(30_000, loop.quit)
        loop.exec()
        qapp.processEvents()

        summary_path = out_dir / "batch_summary.json"
        assert summary_path.is_file()
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
        assert summary["total"] == 2
        assert summary["succeeded"] == 2
        assert dialog.results_table.rowCount() == 2

        for stem in ("shot_gui_1", "shot_gui_2"):
            with (out_dir / stem / "velocity_display.csv").open(encoding="utf-8", newline="") as handle:
                rows = list(csv.DictReader(handle))
            assert rows
            assert all(row["ch1_display_velocity_m_s"] != "" for row in rows)
    finally:
        dialog.close()
        window.close()
        qapp.processEvents()

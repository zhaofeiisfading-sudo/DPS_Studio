from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PySide6.QtCore import QEventLoop, QSettings, QTimer
from PySide6.QtWidgets import QApplication

from dps_studio.cli_config import read_config
from dps_studio.gui.app import translation_manager
from dps_studio.gui.batch_dialog import BatchAnalysisDialog
from dps_studio.gui.data_controller import DataImportController
from dps_studio.gui.import_dialog import ImportSettingsDialog
from dps_studio.gui.main_window import MainWindow


CHANNEL = "pdv_channel_1"
PROFILE_FIELDS = {
    "window_name", "window_length_samples", "overlap_samples", "nfft",
    "minimum_frequency_hz", "maximum_frequency_hz",
}


def _load(window: MainWindow, source: Path) -> None:
    settings_dialog = ImportSettingsDialog(source, window)
    try:
        window.set_loaded_result(DataImportController().load(settings_dialog.load_request()))
    finally:
        settings_dialog.deleteLater()


def test_loaded_main_window_batch_keeps_auto_retry_and_reports_resolved_bands(
    qapp: QApplication, tmp_path: Path,
) -> None:
    in_dir = tmp_path / "input"
    in_dir.mkdir()
    out_dir = tmp_path / "output"
    time_s = np.arange(16_000, dtype=np.float64) / 40e9
    noise = np.random.default_rng(46).normal(0.0, 0.001, time_s.size)
    for name, frequency, dc_offset in (("clutter", 1.5e9, 0.12), ("plateau", 8.5e9, 0.0)):
        beat = 0.02 * np.sin(2.0 * np.pi * frequency * time_s) * (time_s > 120e-9)
        np.savetxt(in_dir / f"{name}.csv", np.column_stack((time_s, dc_offset + noise + beat)), delimiter=",")
    np.savetxt(in_dir / "silent.csv", np.column_stack((time_s, np.zeros_like(time_s))), delimiter=",")

    window = MainWindow(
        translation_manager=translation_manager(),
        settings=QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat),
    )
    _load(window, in_dir / "clutter.csv")
    assert window.analysis_session.run_configuration is not None
    assert PROFILE_FIELDS.isdisjoint(window.current_parameter_config_dict())
    for suffix in ("json", "toml"):
        config_path = tmp_path / f"gui.{suffix}"
        window.export_parameter_config_to_path(config_path)
        assert PROFILE_FIELDS.isdisjoint(read_config(config_path))

    dialog = BatchAnalysisDialog(window.current_parameter_config_dict, parent=window)
    try:
        dialog.input_dir_edit.setText(str(in_dir))
        dialog.output_dir_edit.setText(str(out_dir))
        loop = QEventLoop()
        timer = QTimer()
        timer.setSingleShot(True)
        timer.timeout.connect(loop.quit)
        assert dialog.start_batch()
        worker = dialog._worker
        assert worker is not None
        worker.finished.connect(loop.quit)
        timer.start(60_000)
        loop.exec()
        assert timer.isActive() and not worker.isRunning()
        timer.stop()
        qapp.processEvents()

        summary = json.loads((out_dir / "batch_summary.json").read_text(encoding="utf-8"))
        assert summary["succeeded"] == 3
        assert dialog.results_table.rowCount() == 3
        for row, (stem, lower, upper) in enumerate((
            ("clutter", 0.35e9, 6e9), ("plateau", 0.05e9, 10e9), ("silent", 0.05e9, 6e9),
        )):
            item = summary["results"][row]
            folder = dialog.results_table.item(row, 2)
            note = dialog.results_table.item(row, 3)
            assert folder is not None and folder.text() == stem
            assert note is not None
            assert item["status"] == "ok" and Path(item["output_directory"]) == out_dir / stem
            channel = item["channels"][CHANNEL]
            assert (channel["min_freq_hz"], channel["max_freq_hz"]) == (lower, upper)
            audit = json.loads((out_dir / stem / "run_summary.json").read_text(encoding="utf-8"))
            retry = audit["auto_band_retry"]
            assert retry["enabled"] is True
            if stem == "silent":
                assert channel["measured_frames"] == 0
                assert "0 有效帧" in note.text()
                assert item["band_adjusted"] is False
                continue
            assert retry["triggered"] is True
            assert retry["channels"][CHANNEL]["accepted"] is True
            assert item["band_adjusted"] is True
            assert f"{lower / 1e9:g}–{upper / 1e9:g} GHz" in note.text()
            display = np.genfromtxt(out_dir / stem / "velocity_display.csv", delimiter=",", skip_header=1)
            formal = np.genfromtxt(out_dir / stem / "velocity_gated.csv", delimiter=",", skip_header=1)
            assert np.all(np.isfinite(display[:, 1])) and np.max(display[:, 1]) > 0.0
            assert channel["measured_frames"] == np.count_nonzero(np.isfinite(formal[:, 1]))
            assert channel["total_frames"] == formal.shape[0]
    finally:
        dialog.close()
        dialog.deleteLater()

    _load(window, in_dir / "plateau.csv")
    loop = QEventLoop()
    timer = QTimer()
    timer.setSingleShot(True)
    timer.timeout.connect(loop.quit)
    window._analysis_adapter.finished.connect(loop.quit)
    window._analysis_adapter.failed.connect(loop.quit)
    timer.start(60_000)
    assert window.run_automatic_analysis()
    loop.exec()
    assert timer.isActive()
    timer.stop()
    session = window.analysis_session
    region = session.ridge_search_region
    assert region is not None and region.frequency_max_hz == 10e9
    assert window.maximum_frequency_spin.value() == 10.0
    window.spectrogram_view.fit_search_region()
    assert window.spectrogram_view.plot_widget.viewRange()[1][1] == 10.0
    plateau_gated = np.genfromtxt(out_dir / "plateau/velocity_gated.csv", delimiter=",", skip_header=1)
    np.testing.assert_array_equal(plateau_gated[:, 1], session.channel_analyses[CHANNEL].corrected_velocity_m_s)

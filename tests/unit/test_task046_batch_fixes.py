from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from numpy.typing import NDArray

from dps_studio.cli import main, run_batch_analysis
from dps_studio.core.models import SignalRecord
from dps_studio.core.workflow import (
    ChannelAnalysis,
    analyze_stft_results,
    compute_configuration_stfts,
    load_workflow_config,
)
from dps_studio.core.workflow.band_retry import clean_measured_frame_counts, run_auto_band_retry
from dps_studio.runtime_paths import USERDATA_ENV_VAR


ROOT = Path(__file__).resolve().parents[2]
CHANNEL = "pdv_channel_1"
SAMPLE_RATE_HZ = 40e9
DEFAULT_LOW_HZ = 0.05e9
DEFAULT_HIGH_HZ = 6e9
CLI_CONFIG = """
auto_columns = true
time_unit = "s"
voltage_units = "V"
vacuum_wavelength_m = 1.55e-6
measurement_angle_deg = 0.0
window_material = "none"
minimum_frequency_hz = 50e6
maximum_frequency_hz = 6e9
"""


def _waveform(
    beat_hz: float, *, dc_offset: float = 0.0, touch_ceiling: bool = False,
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    time_s = np.arange(16_000, dtype=np.float64) / SAMPLE_RATE_HZ
    frequency_hz = np.full(time_s.size, beat_hz)
    if touch_ceiling:
        frequency_hz[time_s < 180e-9] = 5.96e9
    phase = np.cumsum(frequency_hz) * (2.0 * np.pi / SAMPLE_RATE_HZ)
    noise = np.random.default_rng(46).normal(0.0, 0.001, time_s.size)
    return time_s, dc_offset + noise + 0.02 * np.sin(phase) * (time_s > 120e-9)


def _retry_waveform(
    beat_hz: float, *, dc_offset: float = 0.0, touch_ceiling: bool = False,
    legacy_evaluator: bool = False,
) -> tuple[ChannelAnalysis, tuple[float, float], dict[str, Any]]:
    time_s, voltage = _waveform(beat_hz, dc_offset=dc_offset, touch_ceiling=touch_ceiling)
    base = load_workflow_config(ROOT / "configs/pdv_studio_defaults.toml", repository_root=ROOT)
    profile = base.analysis.default_profile
    stfts = compute_configuration_stfts(
        {CHANNEL: SignalRecord(time_s, voltage)},
        window_length_samples=profile.window_length_samples,
        overlap_samples=profile.overlap_samples,
        nfft=profile.nfft,
        window_name=profile.window_name,
        detrend=False,
    )

    def evaluate(name: str, low_hz: float, high_hz: float) -> ChannelAnalysis:
        return analyze_stft_results(
            stfts,
            minimum_frequency_hz=low_hz,
            maximum_frequency_hz=high_hz,
            vacuum_wavelength_m=1.55e-6,
            detection_config=base.quality.signal_detection,
            automatic_ridge_selection_config=base.automatic_ridge_selection,
            background_guard_window_scale=base.quality.background_guard_window_scale,
            minimum_background_bin_count=base.quality.minimum_background_bin_count,
        )[name]

    analyses, bounds, report = run_auto_band_retry(
        analyses={CHANNEL: evaluate(CHANNEL, DEFAULT_LOW_HZ, DEFAULT_HIGH_HZ)},
        minimum_frequency_hz=DEFAULT_LOW_HZ,
        maximum_frequency_hz=DEFAULT_HIGH_HZ,
        evaluate_channel=lambda name, low_hz: evaluate(name, low_hz, DEFAULT_HIGH_HZ),
        evaluate_channel_band=None if legacy_evaluator else evaluate,
    )
    assert isinstance(report["channels"], dict)
    channel: dict[str, Any] = report["channels"][CHANNEL]
    return analyses[CHANNEL], bounds[CHANNEL], channel


def test_low_retry_ignores_dc_sidelobe_frames_with_legacy_evaluator() -> None:
    analysis, bounds, report = _retry_waveform(1.5e9, dc_offset=0.12, legacy_evaluator=True)
    assert report["attempts"][0]["min_freq_hz"] == 0.20e9
    assert report["attempts"][0]["dc_measured"] >= 5
    assert report["attempts"][0]["clean_measured_fraction"] >= 0.15
    assert bounds == (0.35e9, DEFAULT_HIGH_HZ)
    clean, total, fraction, dc_measured = clean_measured_frame_counts(analysis)
    assert clean >= total // 2
    assert fraction == report["final_clean_measured_fraction"]
    assert dc_measured == 0
    detrended = replace(analysis, stft_result=replace(analysis.stft_result, detrend_applied=True))
    assert clean_measured_frame_counts(detrended) == (clean, total, fraction, 0)


@pytest.mark.parametrize(
    ("beat_hz", "touch_ceiling", "dc_offset", "selected_low_hz", "selected_high_hz"),
    [
        (6.39e9, True, 0.0, DEFAULT_LOW_HZ, 8e9),
        (8.5e9, False, 0.0, DEFAULT_LOW_HZ, 10e9),
        (7.7e9, False, 0.0, DEFAULT_LOW_HZ, 10e9),
        (8.5e9, False, 0.12, 0.35e9, 10e9),
        (1.5e9, False, 0.0, DEFAULT_LOW_HZ, DEFAULT_HIGH_HZ),
    ],
)
def test_upper_retry_requires_new_clean_measurements_and_headroom(
    beat_hz: float, touch_ceiling: bool, dc_offset: float,
    selected_low_hz: float, selected_high_hz: float,
) -> None:
    analysis, bounds, report = _retry_waveform(
        beat_hz, touch_ceiling=touch_ceiling, dc_offset=dc_offset,
    )
    assert bounds == (selected_low_hz, selected_high_hz)
    assert report["trigger_diagnostics"]["upper_ceiling_touched"] is touch_ceiling
    assert report["upper_triggered"] is (selected_high_hz > DEFAULT_HIGH_HZ)
    assert report["upper_accepted"] is (selected_high_hz > DEFAULT_HIGH_HZ)
    assert report["final_dc_measured_frames"] == 0
    if selected_high_hz > DEFAULT_HIGH_HZ:
        assert report["final_clean_measured_fraction"] > 0.55
        refined = analysis.signal_detection_result.refined_frequency_hz
        assert np.nanmedian(refined) == pytest.approx(beat_hz, rel=0.005)
        assert selected_high_hz >= np.nanmax(refined) + max(0.5e9, 0.10 * np.nanmax(refined))
        if beat_hz == 7.7e9:
            first = report["upper_attempts"][0]
            assert first["accepted_reason"] == "new_clean_signal"
            assert first["has_headroom"] is False
        if dc_offset:
            assert report["low_triggered"] is True
            assert report["accepted_reason"] == "dc_cleared_floor_for_upper_retry"


@pytest.mark.parametrize(
    ("beat_hz", "dc_offset", "flags", "expected_bounds", "reason"),
    [
        (1.5e9, 0.12, [], (0.35e9, DEFAULT_HIGH_HZ), None),
        (1.5e9, 0.12, ["--max-freq-hz", "5e9"], (0.35e9, 5e9), None),
        (8.5e9, 0.0, ["--min-freq-hz", "1e9"], (1e9, 10e9), None),
        (8.5e9, 0.0, ["--max-freq-hz", "5e9"], (DEFAULT_LOW_HZ, 5e9), None),
        (8.5e9, 0.0, ["--no-auto-band-retry"], (DEFAULT_LOW_HZ, DEFAULT_HIGH_HZ), "disabled_by_caller"),
    ],
)
def test_legacy_toml_defaults_and_independently_locked_cli_bounds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, beat_hz: float, dc_offset: float,
    flags: list[str], expected_bounds: tuple[float, float], reason: str | None,
) -> None:
    monkeypatch.setenv(USERDATA_ENV_VAR, str(tmp_path / "userdata"))
    config_file = tmp_path / "legacy.toml"
    config_file.write_text(CLI_CONFIG, encoding="utf-8")
    source = tmp_path / "waveform.csv"
    np.savetxt(source, np.column_stack(_waveform(beat_hz, dc_offset=dc_offset)), delimiter=",")
    output = tmp_path / "output"
    assert main(["analyze", str(source), "--config", str(config_file), "--out", str(output), *flags]) == 0
    summary = json.loads((output / "run_summary.json").read_text(encoding="utf-8"))
    report = summary["auto_band_retry"]
    assert report["enabled"] is (reason is None)
    assert report.get("reason") == reason
    channel = report["channels"][CHANNEL]
    assert (channel["selected_min_freq_hz"], channel["selected_max_freq_hz"]) == expected_bounds


def test_batch_keeps_legacy_progress_path_and_reports_zero_measured(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(USERDATA_ENV_VAR, str(tmp_path / "userdata"))
    inputs = tmp_path / "input"
    inputs.mkdir()
    source = inputs / "silent.csv"
    time_s = np.arange(8192, dtype=np.float64) / SAMPLE_RATE_HZ
    np.savetxt(source, np.column_stack((time_s, np.zeros_like(time_s))), delimiter=",")
    output = tmp_path / "output"
    events: list[tuple[int, int, Path, str, str]] = []
    summary = run_batch_analysis(
        inputs, output,
        dict(auto_columns=True, time_unit="s", voltage_units="V", vacuum_wavelength_m=1.55e-6,
             measurement_angle_deg=0.0, window_material="none"),
        progress_callback=lambda index, total, path, status, detail: events.append(
            (index, total, path, status, detail),
        ),
    )
    destination = output / "silent"
    assert events == [(1, 1, source, "ok", str(destination))]
    item, = summary["results"]
    assert item["channels"][CHANNEL]["measured_frames"] == 0
    assert item["band_adjusted"] is False
    assert any("No frames passed the formal signal quality gate" in warning for warning in item["warnings"])

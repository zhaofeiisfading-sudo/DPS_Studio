from __future__ import annotations

import csv
import json
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from dps_studio import __version__
from dps_studio.core.export import (
    BUNDLE_SCHEMA_VERSION,
    ExportTimeOrigin,
    ResultAnalysisMode,
    ResultBundleOptions,
    ResultExportValidationError,
    ResultExportWriteError,
    allocate_bundle_directory,
    build_display_velocity_curve,
    channel_token,
    export_result_bundle,
)
from dps_studio.core.io import read_delimited_signals
from dps_studio.core.models import SignalRecord
from dps_studio.core.physics import VelocityCorrectionConfig, WindowMaterial, apply_velocity_corrections
from dps_studio.core.quality import SignalDetectionResult, SignalState
from dps_studio.core.workflow import (
    ChannelAnalysis,
    analyze_configuration,
    analyze_profile,
    configure_channel_event_reference,
    load_workflow_config,
)


ROOT = Path(__file__).resolve().parents[2]


def _make_dual_analyses() -> Mapping[str, ChannelAnalysis]:
    sample_rate_hz = 20.0e9
    time_s = 100.0e-9 + np.arange(4096, dtype=np.float64) / sample_rate_hz
    active = (time_s >= 140.0e-9) & (time_s <= 260.0e-9)
    records = {
        "pdv_channel_1": SignalRecord(
            time_s,
            np.where(active, np.sin(2.0 * np.pi * 1.2e9 * (time_s - time_s[0])), 0.0),
        ),
        "pdv_channel_2": SignalRecord(
            time_s,
            np.where(active, np.sin(2.0 * np.pi * 1.5e9 * (time_s - time_s[0])), 0.0),
        ),
    }
    base = load_workflow_config(ROOT / "configs/pdv_studio_defaults.toml", repository_root=ROOT)
    profile = next(p for p in base.analysis.profiles if p.profile_id.value == "balanced")
    return analyze_configuration(
        records,
        window_length_samples=128,
        overlap_samples=96,
        nfft=512,
        window_name=profile.window_name,
        minimum_frequency_hz=0.2e9,
        maximum_frequency_hz=4.0e9,
        analysis_start_time_s=float(time_s[0]),
        analysis_end_time_s=float(time_s[-1]),
        vacuum_wavelength_m=1.55e-6,
        detection_config=base.quality.signal_detection,
        event_candidate_config=base.event_candidate,
        automatic_ridge_selection_config=base.automatic_ridge_selection,
        velocity_correction_config=VelocityCorrectionConfig(
            window_material=WindowMaterial.LIF,
            measurement_angle_rad=0.0,
        ),
    )


def _with_synthetic_states(
    base_analysis: ChannelAnalysis,
    states: list[SignalState],
    corrected_vals: np.ndarray,
    *,
    measured_freq_hz: float | np.ndarray = 1.0e9,
) -> ChannelAnalysis:
    detection: SignalDetectionResult = base_analysis.signal_detection_result
    measured = np.array([s is SignalState.MEASURED for s in states], dtype=np.bool_)
    new_refined = np.where(measured, measured_freq_hz, np.nan)
    new_app = np.where(measured, corrected_vals, np.nan)
    new_detection = replace(
        detection,
        signal_states=tuple(states),
        refined_frequency_hz=new_refined,
        apparent_velocity_m_s=new_app,
    )
    new_corr = replace(
        base_analysis.velocity_correction_result,
        apparent_velocity_m_s=new_app,
        angle_corrected_apparent_velocity_m_s=new_app,
        corrected_velocity_m_s=new_app,
    )
    return replace(
        base_analysis,
        signal_detection_result=new_detection,
        refined_velocity_m_s=new_app,
        velocity_correction_result=new_corr,
    )


def _with_working_frequency(analysis: ChannelAnalysis, frequency_hz: np.ndarray) -> ChannelAnalysis:
    correction = analysis.working_velocity_correction_result
    apparent = frequency_hz * correction.vacuum_wavelength_m / 2.0
    return replace(
        analysis,
        working_frequency_hz=frequency_hz,
        working_velocity_m_s=apparent,
        working_velocity_correction_result=apply_velocity_corrections(
            apparent, config=correction.config, vacuum_wavelength_m=correction.vacuum_wavelength_m,
        ),
    )


def _without_candidate(analysis: ChannelAnalysis) -> ChannelAnalysis:
    return replace(
        analysis,
        stream_event_candidates=replace(
            analysis.stream_event_candidates,
            segment_assessments=(),
            primary_candidate_segment_id=None,
            primary_candidate_time_s=None,
        ),
    )


def test_build_display_velocity_curve_smoothing_bridging_and_platform() -> None:
    analysis = _make_dual_analyses()["pdv_channel_1"]
    time_s = analysis.stft_result.time_s
    n = time_s.size
    cand_t = analysis.stream_event_candidates.primary_candidate_time_s
    assert cand_t is not None
    cand_idx = int(np.searchsorted(time_s, cand_t))
    base = cand_idx + 5
    assert n >= base + 22

    states = [SignalState.NO_DETECTABLE_BEAT] * n
    corrected = np.full(n, np.nan, dtype=np.float64)

    # Segment 1 (len=5): base..base+4 -> smoothed interior; endpoints preserved
    seg1_vals = [100.0, 120.0, 100.0, 140.0, 100.0]
    for offset, val in enumerate(seg1_vals):
        states[base + offset] = SignalState.MEASURED
        corrected[base + offset] = val

    # Gap 1 (len=3 <= 5): base+5..base+7 -> linearly bridged between base+4 (100.0) and base+8 (180.0)
    # Segment 2 (len=2): base+8..base+9 -> len < 3 stays unsmoothed
    states[base + 8] = SignalState.MEASURED
    states[base + 9] = SignalState.MEASURED
    corrected[base + 8] = 180.0
    corrected[base + 9] = 200.0

    # Gap 2 (len=6 > 5): all working samples are distant from the anchored chord.
    for offset, val in zip((16, 17, 18), (300.0, 340.0, 300.0), strict=True):
        states[base + offset] = SignalState.MEASURED
        corrected[base + offset] = val

    working = np.full(n, 3.0e9)
    synthetic = _with_synthetic_states(_with_working_frequency(analysis, working), states, corrected)
    curve = build_display_velocity_curve(
        synthetic, pre_event_display_enabled=True, use_gated_gapless=True,
    )
    assert curve.measured_frames == 10
    assert curve.bridged_gap_count == 2
    assert curve.bridged_frame_count == 9
    assert curve.bridged_intervals == ((base + 5, base + 7), (base + 10, base + 15))
    assert curve.smoothing_applied is True
    assert curve.pre_event_source == "stream_event_candidate"
    assert curve.pre_event_time_s == pytest.approx(cand_t)

    before_cand = time_s < cand_t
    assert np.any(before_cand)
    np.testing.assert_array_equal(curve.values[before_cand], 0.0)
    assert np.all(np.isfinite(curve.values))
    assert curve.backfilled_frame_count == 0
    assert curve.held_intervals == ((cand_idx, base - 1),)
    assert curve.trailing_zeroed_intervals == ((base + 19, n - 1),)
    assert (base + 10, base + 15) in curve.suppressed_working_intervals

    # Endpoints preserved & interior [1,2,1]/4 smoothed for measured segments
    assert curve.values[base] == pytest.approx(100.0)
    assert curve.values[base + 1] == pytest.approx(0.25 * 100 + 0.5 * 120 + 0.25 * 100)
    assert curve.values[base + 2] == pytest.approx(0.25 * 120 + 0.5 * 100 + 0.25 * 140)
    assert curve.values[base + 3] == pytest.approx(0.25 * 100 + 0.5 * 140 + 0.25 * 100)
    assert curve.values[base + 4] == pytest.approx(100.0)

    # Bridged gap base+5..base+7 between 100.0 and 180.0
    np.testing.assert_allclose(curve.values[base + 5 : base + 8], [120.0, 140.0, 160.0], rtol=1e-9)
    assert curve.values[base + 8] == pytest.approx(180.0)
    assert curve.values[base + 9] == pytest.approx(200.0)

    np.testing.assert_allclose(curve.values[base + 10 : base + 16], np.linspace(200.0, 300.0, 8)[1:-1])
    assert curve.values[base + 16] == pytest.approx(300.0)
    assert curve.values[base + 17] == pytest.approx(320.0)
    assert curve.values[base + 18] == pytest.approx(300.0)
    np.testing.assert_array_equal(curve.values[base + 19 :], 0.0)


def test_zero_measured_with_only_boundary_peaks_uses_explicit_placeholder() -> None:
    analysis = _make_dual_analyses()["pdv_channel_1"]
    n = analysis.stft_result.time_s.size
    zero_states = [SignalState.PEAK_AT_BAND_BOUNDARY] * n
    synthetic = _with_synthetic_states(analysis, zero_states, np.full(n, np.nan))
    curve = build_display_velocity_curve(
        synthetic, pre_event_display_enabled=True, use_gated_gapless=True,
    )
    assert curve.measured_frames == 0
    assert curve.pre_event_source in {"stream_event_candidate", "no_measured_frames_working_fallback"}
    assert curve.bridged_gap_count == 0
    assert curve.bridged_intervals == ()
    np.testing.assert_array_equal(curve.values, 0.0)

    fallback_curve = build_display_velocity_curve(
        _without_candidate(synthetic),
        pre_event_display_enabled=True,
        use_gated_gapless=True,
    )
    assert fallback_curve.measured_frames == 0
    assert fallback_curve.pre_event_source == "no_measured_frames_working_fallback"
    assert fallback_curve.backfilled_frame_count == 0
    assert fallback_curve.no_support_intervals == ((0, n - 1),)
    assert fallback_curve.suppressed_working_intervals == ((0, n - 1),)
    np.testing.assert_array_equal(fallback_curve.values, 0.0)


def test_zero_measured_keeps_dominant_coherent_working_segment() -> None:
    analysis = _make_dual_analyses()["pdv_channel_1"]
    n = analysis.stft_result.time_s.size
    working = np.resize([0.234375e9, 3.5e9], n)
    working[20:30] = np.linspace(1.1e9, 1.2e9, 10)
    working[50:52] = [2.9e9, 2.9e9]
    synthetic = _without_candidate(_with_synthetic_states(
        _with_working_frequency(analysis, working), [SignalState.NO_DETECTABLE_BEAT] * n, np.full(n, np.nan),
    ))
    curve = build_display_velocity_curve(synthetic, use_gated_gapless=True)
    raw = synthetic.continuous_corrected_velocity_m_s
    assert curve.backfilled_intervals == ((20, 29),)
    assert curve.held_intervals == ((0, 19),)
    assert curve.trailing_zeroed_intervals == ((30, n - 1),)
    assert curve.no_support_intervals == ()
    np.testing.assert_array_equal(curve.values[:20], raw[20])
    np.testing.assert_array_equal(curve.values[20:30], raw[20:30])
    np.testing.assert_array_equal(curve.values[30:], 0.0)


def test_candidate_hides_pre_shock_measured_blip_and_preserves_fast_front(tmp_path: Path) -> None:
    analysis = _make_dual_analyses()["pdv_channel_1"]
    times = analysis.stft_result.time_s
    candidate = analysis.stream_event_candidates.primary_candidate_time_s
    assert candidate is not None
    onset = int(np.searchsorted(times, candidate))
    early = slice(onset - 10, onset - 7)
    states = [SignalState.NO_DETECTABLE_BEAT] * times.size
    states[early] = [SignalState.MEASURED] * 3
    states[onset:onset + 5] = [SignalState.MEASURED] * 5
    corrected = np.full(times.size, np.nan)
    corrected[early] = 1350.0
    corrected[onset:onset + 5] = [400.0, 1000.0, 1050.0, 1040.0, 1050.0]
    measured_freq = np.full(times.size, 1.7e9)
    measured_freq[onset] = 0.7e9
    synthetic = _with_synthetic_states(analysis, states, corrected, measured_freq_hz=measured_freq)

    report = export_result_bundle(ResultBundleOptions(
        tmp_path, ResultAnalysisMode.AUTOMATIC, {"pdv_channel_1": synthetic},
        use_gated_gapless_display=True,
    ))
    with report.velocity_display_csv_path.open(newline="", encoding="utf-8") as handle:
        display = [float(row["ch1_display_velocity_m_s"]) for row in csv.DictReader(handle)]
    with report.velocity_gated_csv_path.open(newline="", encoding="utf-8") as handle:
        gated = [row["ch1_gated_velocity_m_s"] for row in csv.DictReader(handle)]
    np.testing.assert_array_equal(display[:onset], 0.0)
    np.testing.assert_array_equal(display[onset:onset + 2], [400.0, 1000.0])
    assert gated[early] == ["1350.0"] * 3
    assert gated[onset - 1] == ""
    curve = report.display_curves["pdv_channel_1"]
    assert curve.pre_event_time_s == candidate
    assert curve.pre_event_measured_frames == 3
    assert curve.bridged_intervals == ()


def test_dominant_cluster_when_no_candidate_joins_short_internal_gaps() -> None:
    analysis = _make_dual_analyses()["pdv_channel_1"]
    times = analysis.stft_result.time_s
    states = [SignalState.NO_DETECTABLE_BEAT] * times.size
    for first, end in ((2, 5), (20, 24), (27, 31), (50, 57)):
        states[first:end] = [SignalState.MEASURED] * (end - first)
    synthetic = _without_candidate(_with_synthetic_states(analysis, states, np.full(times.size, 500.0)))
    curve = build_display_velocity_curve(synthetic, use_gated_gapless=True)
    assert curve.pre_event_time_s == times[20]
    assert curve.pre_event_source == "dominant_measured_cluster"
    np.testing.assert_array_equal(curve.values[:20], 0.0)
    assert curve.values[20] == 500.0


def test_internal_gap_keeps_coherent_ridge_and_suppresses_boundary_and_spike() -> None:
    analysis = _make_dual_analyses()["pdv_channel_1"]
    n = analysis.stft_result.time_s.size
    working = np.full(n, 1.0e9)
    first_bin = np.searchsorted(analysis.stft_result.frequency_hz, analysis.ridge_result.minimum_frequency_hz)
    working[30:36] = analysis.stft_result.frequency_hz[first_bin]
    working[36:40] = np.linspace(1.06e9, 1.12e9, 4)
    working[40] = 3.8e9
    working[50:] = np.resize([analysis.stft_result.frequency_hz[first_bin], 3.8e9], n - 50)
    states = [SignalState.NO_DETECTABLE_BEAT] * n
    states[28:30] = [SignalState.MEASURED] * 2
    states[42:50] = [SignalState.MEASURED] * 8
    states[30:33] = [SignalState.PEAK_AT_BAND_BOUNDARY] * 3
    synthetic = _with_synthetic_states(_with_working_frequency(analysis, working), states, np.full(n, 650.0))
    reference = float(synthetic.stft_result.time_s[28])
    synthetic = configure_channel_event_reference(
        synthetic, event_reference_time_s=reference, event_reference_source="manual",
        enable_pre_event_display=True, pre_event_display_velocity_m_s=0.0,
    )
    curve = build_display_velocity_curve(
        synthetic, event_reference_source="manual", use_gated_gapless=True,
    )
    raw = synthetic.continuous_corrected_velocity_m_s
    assert curve.pre_event_time_s == reference
    assert curve.pre_event_source == "manual"
    assert curve.bridged_intervals == ((30, 35), (40, 41))
    assert curve.backfilled_intervals == ((36, 39),)
    assert curve.held_intervals == ()
    assert curve.trailing_zeroed_intervals == ((50, n - 1),)
    assert curve.suppressed_working_intervals == ((30, 35), (40, 41), (50, n - 1))
    np.testing.assert_array_equal(curve.values[36:40], raw[36:40])
    np.testing.assert_array_equal(curve.values[50:], 0.0)
    assert np.all((curve.values[30:42] > 600.0) & (curve.values[30:42] < 800.0))


@pytest.mark.parametrize("beat_hz", [235e6, 1.2e9])
def test_plain_stft_display_rejects_dc_sidelobes_and_keeps_real_beats(
    tmp_path: Path, beat_hz: float,
) -> None:
    time_s = np.arange(30_000) / 40e9
    pulse = (time_s >= 200e-9) & (time_s <= 500e-9)
    voltage = 0.2 + pulse * 0.02 * np.sin(2.0 * np.pi * beat_hz * time_s)
    name = "pdv_channel_1"
    analyses = analyze_configuration(
        {name: SignalRecord(time_s, voltage)},
        window_length_samples=768, overlap_samples=640, nfft=4096, window_name="hann",
        minimum_frequency_hz=200e6, maximum_frequency_hz=6e9, vacuum_wavelength_m=1.55e-6,
    )
    analysis = analyses[name]
    report = export_result_bundle(ResultBundleOptions(
        tmp_path, ResultAnalysisMode.AUTOMATIC, analyses, use_gated_gapless_display=True,
    ))
    curve = report.display_curves[name]
    frames = analysis.stft_result.time_s
    assert analysis.stream_event_candidates.primary_candidate_time_s == frames[0]
    assert curve.pre_event_source == "dominant_measured_cluster"
    assert curve.pre_event_time_s == pytest.approx(200e-9, abs=9e-9)
    assert curve.dc_leakage_intervals[0][0] == 0
    assert curve.dc_leakage_intervals[-1][1] == frames.size - 1
    np.testing.assert_array_equal(curve.values[frames < 190e-9], 0.0)
    middle = int(np.searchsorted(frames, 350e-9))
    assert curve.values[middle] == pytest.approx(analysis.corrected_velocity_m_s[middle], rel=0.03)
    assert curve.trailing_zeroed_intervals[-1][1] == frames.size - 1
    np.testing.assert_array_equal(curve.values[frames > 520e-9], 0.0)
    assert curve.values[-1] != pytest.approx(analysis.corrected_velocity_m_s[-1], abs=2.0)
    for kind, path, expected in (
        ("raw", report.velocity_raw_csv_path, analysis.continuous_corrected_velocity_m_s),
        ("gated", report.velocity_gated_csv_path, analysis.corrected_velocity_m_s),
    ):
        with path.open(newline="", encoding="utf-8") as handle:
            cells = [row[f"ch1_{kind}_velocity_m_s"] for row in csv.DictReader(handle)]
        np.testing.assert_array_equal([float(cell) if cell else np.nan for cell in cells], expected)
    summary = json.loads(report.run_summary_json_path.read_text(encoding="utf-8"))
    assert summary["display_processing"][name]["dc_leakage_intervals"] == [
        list(interval) for interval in curve.dc_leakage_intervals
    ]


@pytest.mark.parametrize(("prominence_db", "expected_backfill"), [(5.0, True), (4.9, False)])
def test_short_gap_preserves_prominent_anchor_connected_samples(
    prominence_db: float, expected_backfill: bool,
) -> None:
    analysis = _make_dual_analyses()["pdv_channel_1"]
    n = analysis.stft_result.time_s.size
    working = np.full(n, 0.234375e9)
    working[32:37] = [1.4e9, 1.46e9, 2.5e9, 1.56e9, 1.6e9]
    states = [SignalState.NO_DETECTABLE_BEAT] * n
    states[31] = states[37] = SignalState.MEASURED
    corrected = np.full(n, np.nan)
    corrected[31], corrected[37] = 800.0, 950.0
    measured_frequencies = np.full(n, np.nan)
    measured_frequencies[31], measured_frequencies[37] = 1.3e9, 1.7e9
    analysis = _with_synthetic_states(
        _with_working_frequency(analysis, working), states, corrected,
        measured_freq_hz=measured_frequencies,
    )
    analysis = replace(analysis, signal_detection_result=replace(
        analysis.signal_detection_result, peak_to_background_db=np.full(n, prominence_db),
    ))
    curve = build_display_velocity_curve(
        analysis, pre_event_display_enabled=False, use_gated_gapless=True,
    )
    if expected_backfill:
        assert curve.backfilled_intervals == ((32, 33), (35, 36))
        assert curve.bridged_intervals == ((34, 34),)
        corrected_working = analysis.continuous_corrected_velocity_m_s
        np.testing.assert_array_equal(curve.values[32:34], corrected_working[32:34])
        np.testing.assert_array_equal(curve.values[35:37], corrected_working[35:37])
        assert curve.values[34] == pytest.approx((corrected_working[33] + corrected_working[35]) / 2)
    else:
        assert curve.backfilled_intervals == ()
        assert curve.bridged_intervals == ((32, 36),)
        np.testing.assert_allclose(curve.values[32:37], np.linspace(800.0, 950.0, 7)[1:-1])


@pytest.mark.parametrize(
    ("tail_frames", "pre_event_enabled", "zeroed"), [(5, True, False), (6, True, True), (6, False, False)],
)
def test_trailing_display_zeroes_only_long_unsupported_suffix(
    tmp_path: Path, tail_frames: int, pre_event_enabled: bool, zeroed: bool,
) -> None:
    name = "pdv_channel_1"
    analysis = _make_dual_analyses()[name]
    n = analysis.stft_result.time_s.size
    start = n - tail_frames
    states = [SignalState.MEASURED] * (start - 3) + [SignalState.NO_DETECTABLE_BEAT] * (tail_frames + 3)
    working = np.full(n, 0.234375e9)
    working[start - 3:start] = [1.05e9, 1.02e9, 1.0e9]
    analysis = _without_candidate(_with_synthetic_states(
        _with_working_frequency(analysis, working), states, np.full(n, 800.0),
    ))
    report = export_result_bundle(ResultBundleOptions(
        tmp_path, ResultAnalysisMode.AUTOMATIC, {name: analysis},
        pre_event_display_enabled=pre_event_enabled, use_gated_gapless_display=True,
    ))
    curve = report.display_curves[name]
    interval = ((start, n - 1),)
    assert curve.backfilled_intervals == ((start - 3, start - 1),)
    assert curve.trailing_zeroed_intervals == (interval if zeroed else ())
    assert curve.held_intervals == (() if zeroed else interval)
    np.testing.assert_array_equal(curve.values[start - 3:start], analysis.continuous_corrected_velocity_m_s[start - 3:start])
    np.testing.assert_array_equal(curve.values[start:], 0.0 if zeroed else curve.values[start - 1])
    with report.velocity_gated_csv_path.open(encoding="utf-8", newline="") as handle:
        gated = [row["ch1_gated_velocity_m_s"] for row in csv.DictReader(handle)]
    assert gated[start - 3:] == [""] * (tail_frames + 3)
    processing = json.loads(report.run_summary_json_path.read_text(encoding="utf-8"))[
        "display_processing"
    ][name]
    assert processing["trailing_zeroed_intervals"] == ([list(interval[0])] if zeroed else [])
    assert processing["trailing_zeroed_frame_count"] == (tail_frames if zeroed else 0)
    assert processing["trailing_zero_display_velocity_m_s"] == (0.0 if zeroed else None)


@pytest.mark.parametrize(("filename", "has_early_blip", "has_tail"), [
    ("20260607.csv", True, False),
    ("20201210m.dat", False, True),
    ("20201211m.dat", True, True),
])
def test_real_display_bundle_preserves_gated_and_raw(
    tmp_path: Path, pytestconfig: pytest.Config, filename: str, has_early_blip: bool, has_tail: bool,
) -> None:
    if pytestconfig.getoption("--portable-ci"):
        pytest.skip("Private waveform regression requires the local raw data inventory.")
    source, = (ROOT / "data/raw").rglob(filename)
    base = load_workflow_config(ROOT / "configs/pdv_studio_defaults.toml", repository_root=ROOT)
    loaded = read_delimited_signals(source, time_column=0, voltage_columns={"pdv_channel_1": 1}, delimiter=",")
    analyses = analyze_profile(
        loaded.records,
        profile=base.analysis.default_profile,
        detrend=True,
        vacuum_wavelength_m=base.analysis.vacuum_wavelength_m,
        detection_config=base.quality.signal_detection,
        event_candidate_config=base.event_candidate,
        automatic_ridge_selection_config=base.automatic_ridge_selection,
        velocity_correction_config=base.velocity_correction,
        background_guard_window_scale=base.quality.background_guard_window_scale,
        minimum_background_bin_count=base.quality.minimum_background_bin_count,
    )
    report = export_result_bundle(ResultBundleOptions(
        tmp_path, ResultAnalysisMode.AUTOMATIC, analyses, use_gated_gapless_display=True,
    ))
    name = "pdv_channel_1"
    analysis = analyses[name]
    curve = report.display_curves[name]
    measured = np.array([s is SignalState.MEASURED for s in analysis.signal_detection_result.signal_states])
    candidate = analysis.stream_event_candidates.primary_candidate_time_s
    assert candidate is not None and curve.pre_event_time_s == candidate
    before = analysis.stft_result.time_s < candidate
    assert bool(np.any(before & measured)) is has_early_blip

    def read(path: Path, kind: str) -> list[str]:
        with path.open(newline="", encoding="utf-8") as handle:
            return [row[f"ch1_{kind}_velocity_m_s"] for row in csv.DictReader(handle)]

    raw = np.array(read(report.velocity_raw_csv_path, "raw"), dtype=float)
    gated = read(report.velocity_gated_csv_path, "gated")
    display = np.array(read(report.velocity_display_csv_path, "display"), dtype=float)
    assert np.isfinite(display).all()
    np.testing.assert_array_equal(display[before], 0.0)
    np.testing.assert_array_equal(raw, analysis.continuous_corrected_velocity_m_s)
    np.testing.assert_array_equal([cell != "" for cell in gated], measured)
    np.testing.assert_array_equal([float(cell) for cell in gated if cell], analysis.corrected_velocity_m_s[measured])
    if has_tail:
        last = np.flatnonzero(measured)[-1]
        assert np.max(np.abs(np.diff(raw[last:]))) > 1000.0
        if curve.trailing_zeroed_intervals:
            (start, end), = curve.trailing_zeroed_intervals
            assert end == display.size - 1
            np.testing.assert_array_equal(display[start:], 0.0)
            assert np.all(np.abs(np.diff(display[last:start])) < 30.0)
        else:
            assert np.max(np.abs(np.diff(display[last:]))) < 30.0
            assert curve.held_intervals[-1][1] == display.size - 1
    summary = json.loads(report.run_summary_json_path.read_text(encoding="utf-8"))
    assert summary["stft_and_ridge"][name]["detrend_applied"] is True
    assert summary["display_processing"][name]["pre_event_measured_frames"] == int(np.count_nonzero(before & measured))


def test_export_result_bundle_five_files_empty_cells_and_multi_channel(tmp_path: Path) -> None:
    analyses = _make_dual_analyses()
    ref_time = float(next(iter(analyses.values())).stft_result.time_s[15])
    analyses = {
        name: configure_channel_event_reference(
            analysis,
            event_reference_time_s=ref_time,
            event_reference_source="manual",
            enable_pre_event_display=True,
            pre_event_display_velocity_m_s=0.0,
        )
        for name, analysis in analyses.items()
    }

    bundle_dir = allocate_bundle_directory(
        tmp_path,
        source_path=Path("shot_01.dat"),
        analysis_mode=ResultAnalysisMode.AUTOMATIC,
    )
    assert bundle_dir == tmp_path / "shot_01_auto"

    def render_dummy_png(dst: Path) -> None:
        dst.write_bytes(b"\x89PNG\r\n\x1a\ndummy")

    report = export_result_bundle(
        ResultBundleOptions(
            output_directory=bundle_dir,
            analysis_mode=ResultAnalysisMode.AUTOMATIC,
            channel_analyses=analyses,
            time_origin=ExportTimeOrigin.EVENT,
            source_path=Path("shot_01.dat"),
            source_sha256="abc123",
            event_reference_source="manual",
            event_time_source="manual",
            spectrogram_renderer=render_dummy_png,
        )
    )

    produced_names = {p.name for p in bundle_dir.iterdir()}
    assert produced_names == {
        "velocity_raw.csv",
        "velocity_gated.csv",
        "velocity_display.csv",
        "run_summary.json",
        "spectrogram_ridge.png",
    }
    assert report.acceleration_csv_path is None
    assert not report.detail_csv_paths
    assert channel_token("pdv_channel_1") == "ch1"

    for csv_path in (
        report.velocity_raw_csv_path,
        report.velocity_gated_csv_path,
        report.velocity_display_csv_path,
    ):
        text = csv_path.read_text(encoding="utf-8")
        assert "nan" not in text.lower()
        with csv_path.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        assert len(rows) == analyses["pdv_channel_1"].stft_result.time_s.size
        assert "time_from_event_s" in rows[0]

    with report.velocity_gated_csv_path.open(encoding="utf-8", newline="") as handle:
        gated_rows = list(csv.DictReader(handle))
    assert set(gated_rows[0]) == {
        "time_from_event_s",
        "ch1_gated_velocity_m_s",
        "ch2_gated_velocity_m_s",
    }
    assert any(row["ch1_gated_velocity_m_s"] == "" for row in gated_rows)
    assert any(row["ch1_gated_velocity_m_s"] != "" for row in gated_rows)

    with report.velocity_display_csv_path.open(encoding="utf-8", newline="") as handle:
        display_rows = list(csv.DictReader(handle))
    assert all(
        row["ch1_display_velocity_m_s"] != "" and row["ch2_display_velocity_m_s"] != ""
        for row in display_rows
    )

    summary = json.loads(report.run_summary_json_path.read_text(encoding="utf-8"))
    assert summary["schema_version"] == BUNDLE_SCHEMA_VERSION
    assert summary["software_version"] == __version__
    assert summary["channels"] == ["pdv_channel_1", "pdv_channel_2"]
    assert summary["outputs"]["acceleration_csv"] is None
    assert summary["outputs"]["detail_csvs"] == {}
    assert summary["display_processing"]["pdv_channel_1"]["pre_event_source"] == "manual"
    assert summary["display_processing"]["pdv_channel_1"]["display_mode"] == "direct_stft_ridge"
    assert summary["display_processing"]["pdv_channel_1"]["gapless_working_backfill"] is False
    assert "dolan_2010_uncertainty" in summary["quality"]["pdv_channel_1"]

    # Next allocation does not overwrite
    next_dir = allocate_bundle_directory(
        tmp_path,
        source_path=Path("shot_01.dat"),
        analysis_mode=ResultAnalysisMode.AUTOMATIC,
    )
    assert next_dir == tmp_path / "shot_01_auto_2"

    # Reject re-export collision & data/raw guard
    with pytest.raises(ResultExportWriteError):
        export_result_bundle(
            ResultBundleOptions(
                output_directory=bundle_dir,
                analysis_mode=ResultAnalysisMode.AUTOMATIC,
                channel_analyses=analyses,
            )
        )
    with pytest.raises(ResultExportValidationError):
        allocate_bundle_directory(
            tmp_path / "data" / "raw",
            source_path=Path("shot_01.dat"),
            analysis_mode=ResultAnalysisMode.AUTOMATIC,
        )


def test_direct_default_display_curve_matches_stft_ridge_and_requires_explicit_onset() -> None:
    analysis = _make_dual_analyses()["pdv_channel_1"]
    assert analysis.stream_event_candidates.primary_candidate_time_s is not None
    assert analysis.signal_detection_result.manual_event_reference_time_s is None

    # No explicit onset selected: pre_event_display_enabled=True must NOT invent a plateau.
    no_ref = build_display_velocity_curve(analysis, pre_event_display_enabled=True)
    assert no_ref.pre_event_enabled is False
    assert no_ref.pre_event_time_s is None
    assert no_ref.pre_event_source == "no_event_reference"
    assert no_ref.smoothing_applied is False
    assert no_ref.bridged_gap_count == 0
    np.testing.assert_array_equal(no_ref.values, analysis.continuous_corrected_velocity_m_s)

    # Explicit onset selected, plateau enabled: plateau ONLY before explicit onset, exact STFT after.
    ref_time = float(analysis.stft_result.time_s[20])
    with_ref = configure_channel_event_reference(
        analysis,
        event_reference_time_s=ref_time,
        event_reference_source="manual",
        enable_pre_event_display=True,
        pre_event_display_velocity_m_s=0.0,
    )
    active = build_display_velocity_curve(with_ref, pre_event_display_enabled=True)
    before = with_ref.stft_result.time_s < ref_time
    assert active.pre_event_enabled is True
    assert active.pre_event_time_s == pytest.approx(ref_time)
    np.testing.assert_array_equal(active.values[before], 0.0)
    np.testing.assert_array_equal(
        active.values[~before], with_ref.continuous_corrected_velocity_m_s[~before],
    )

    # Explicit onset selected, plateau disabled: exact STFT everywhere.
    disabled = build_display_velocity_curve(with_ref, pre_event_display_enabled=False)
    assert disabled.pre_event_enabled is False
    assert disabled.pre_event_time_s is None
    assert disabled.pre_event_source == "disabled"
    np.testing.assert_array_equal(disabled.values, with_ref.continuous_corrected_velocity_m_s)

"""Unified 5-file Origin-ready export bundle shared by the CLI and desktop GUI."""

from __future__ import annotations

import csv
import json
import math
import os
import re
import shutil
from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from dps_studio import __version__
from dps_studio.core.export.models import (
    ExportTimeOrigin,
    ResultAnalysisMode,
    ResultExportValidationError,
    ResultExportWriteError,
)
from dps_studio.core.export.time_coordinates import event_relative_time_s
from dps_studio.core.physics import velocity_correction_metadata
from dps_studio.core.physics.dechirp import DechirpResult
from dps_studio.core.quality import SignalState, estimate_dolan_velocity_uncertainty
from dps_studio.core.workflow import PRE_EVENT_DISPLAY_ORIGIN
from dps_studio.core.workflow.acceleration import acceleration_metadata, channel_acceleration
from dps_studio.core.workflow.dc_leakage import dc_leakage_mask
from dps_studio.core.workflow.models import ChannelAnalysis


BUNDLE_SCHEMA_VERSION = "pdv-studio-bundle-v1"
DEFAULT_MAX_BRIDGE_GAP_FRAMES = 5
_DISPLAY_MINIMUM_WORKING_RUN_FRAMES = 3
_DISPLAY_WINDOW_SCALE_MULTIPLIER = 2.0
_DISPLAY_GAP_CHORD_FRACTION = 0.25
_DISPLAY_SHORT_GAP_MIN_PEAK_TO_BACKGROUND_DB = 5.0

_PDV_CHANNEL_RE = re.compile(r"^pdv_channel_(\d+)$")
_INVALID_FILENAME_CHARS = frozenset('<>:"/\\|?*')
_WINDOWS_RESERVED_NAMES = frozenset(
    {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        *(f"COM{value}" for value in range(1, 10)),
        *(f"LPT{value}" for value in range(1, 10)),
    }
)
_MODE_DIRECTORY_TOKENS = {
    ResultAnalysisMode.AUTOMATIC: "auto",
    ResultAnalysisMode.GUIDED: "guided",
}
_DETAIL_CSV_FIELDS = (
    "time_s",
    "time_from_event_s",
    "coarse_peak_frequency_hz",
    "refined_frequency_hz",
    "working_frequency_hz",
    "apparent_velocity_m_s",
    "angle_corrected_apparent_velocity_m_s",
    "corrected_velocity_m_s",
    "continuous_apparent_velocity_m_s",
    "continuous_angle_corrected_apparent_velocity_m_s",
    "continuous_corrected_velocity_m_s",
    "display_velocity_m_s",
    "velocity_uncertainty_m_s",
    "ridge_quality_flag",
    "ridge_refinement_status",
    "ridge_selection_origin",
    "selected_candidate_rank",
    "signal_state",
    "working_source",
    "velocity_origin",
    "is_pre_event_display_only",
    "channel",
    "analysis_mode",
)


@dataclass(frozen=True, slots=True, eq=False)
class DisplayVelocityCurveResult:
    """Display-only values and inclusive frame intervals for each fill operation."""

    values: NDArray[np.float64]
    measured_frames: int
    total_frames: int
    bridged_gap_count: int
    bridged_frame_count: int
    bridged_intervals: tuple[tuple[int, int], ...]
    smoothing_applied: bool
    pre_event_enabled: bool
    pre_event_time_s: float | None
    pre_event_source: str
    backfilled_frame_count: int = 0
    backfilled_intervals: tuple[tuple[int, int], ...] = ()
    held_intervals: tuple[tuple[int, int], ...] = ()
    no_support_intervals: tuple[tuple[int, int], ...] = ()
    suppressed_working_intervals: tuple[tuple[int, int], ...] = ()
    pre_event_intervals: tuple[tuple[int, int], ...] = ()
    pre_event_measured_frames: int = 0
    dc_leakage_intervals: tuple[tuple[int, int], ...] = ()
    trailing_zeroed_intervals: tuple[tuple[int, int], ...] = ()


@dataclass(frozen=True, slots=True)
class ResultBundleOptions:
    """Validated caller selections for unified 5-file bundle export."""

    output_directory: Path
    analysis_mode: ResultAnalysisMode
    channel_analyses: Mapping[str, ChannelAnalysis]
    time_origin: ExportTimeOrigin = ExportTimeOrigin.ABSOLUTE
    source_path: Path | None = None
    source_sha256: str | None = None
    analysis_profile_name: str = ""
    pre_event_display_enabled: bool = True
    pre_event_display_velocity_m_s: float = 0.0
    max_bridge_gap_frames: int = DEFAULT_MAX_BRIDGE_GAP_FRAMES
    use_gated_gapless_display: bool = False
    event_reference_source: str | None = None
    event_time_source: str = "unset"
    include_acceleration: bool = False
    acceleration_fit_window_s: float | None = None
    dechirp_results: Mapping[str, DechirpResult] = field(default_factory=dict)
    include_full_diagnostics: bool = False
    dps_studio_version: str = __version__
    input_format: Mapping[str, object] = field(default_factory=dict)
    experimental_conditions: Mapping[str, object] = field(default_factory=dict)
    analysis_parameters: Mapping[str, object] = field(default_factory=dict)
    auto_band_retry: Mapping[str, object] = field(default_factory=dict)
    extra_warnings: tuple[str, ...] = ()
    protected_output_directories: tuple[Path, ...] = ()
    spectrogram_renderer: Callable[[Path], None] | None = None
    pre_publish_hook: Callable[[], None] | None = None


@dataclass(frozen=True, slots=True)
class ResultBundleReport:
    """Created file inventory and display-processing audit for one bundle export."""

    output_directory: Path
    velocity_raw_csv_path: Path
    velocity_gated_csv_path: Path
    velocity_display_csv_path: Path
    run_summary_json_path: Path
    spectrogram_ridge_png_path: Path | None
    acceleration_csv_path: Path | None
    detail_csv_paths: Mapping[str, Path]
    channel_names: tuple[str, ...]
    channel_tokens: Mapping[str, str]
    display_curves: Mapping[str, DisplayVelocityCurveResult]
    warnings: tuple[str, ...]
    channel_frequency_bounds_hz: Mapping[str, tuple[float, float]] = field(default_factory=dict)
    auto_band_retry: Mapping[str, object] = field(default_factory=dict)


def channel_token(channel_name: str) -> str:
    """Map internal channel IDs (e.g. pdv_channel_1 -> ch1) to concise CSV/file tokens."""
    match = _PDV_CHANNEL_RE.fullmatch(channel_name)
    if match is not None:
        return f"ch{match.group(1)}"
    normalized = _safe_filename_token(channel_name)
    if not normalized:
        raise ResultExportValidationError(
            f"Channel name cannot produce an export token: {channel_name!r}"
        )
    return normalized


def _dominant_measured_start(measured: NDArray[np.bool_], max_gap_frames: int) -> int:
    """Use the cluster with the most measured frames, breaking ties by onset."""
    runs = _contiguous_true_runs(measured)
    cluster_start, cluster_end = runs[0]
    best_start, best_count = cluster_start, 0
    count = cluster_end - cluster_start + 1
    for start, end in runs[1:]:
        if start - cluster_end - 1 > max_gap_frames:
            if count > best_count:
                best_start, best_count = cluster_start, count
            cluster_start, count = start, 0
        count += end - start + 1
        cluster_end = end
    return cluster_start if count > best_count else best_start


def _coherent_working_runs(
    eligible: NDArray[np.bool_],
    frequency_hz: NDArray[np.float64],
    step_hz: float,
) -> tuple[tuple[int, int], ...]:
    links = eligible[:-1] & eligible[1:] & (np.abs(np.diff(frequency_hz)) <= step_hz)
    return tuple(
        (start, end + 1)
        for start, end in _contiguous_true_runs(links)
        if end - start + 2 >= _DISPLAY_MINIMUM_WORKING_RUN_FRAMES
    )


def _gap_working_support(
    gap: NDArray[np.intp],
    anchors: list[int],
    time_s: NDArray[np.float64],
    measured_frequency_hz: NDArray[np.float64],
    working_frequency_hz: NDArray[np.float64],
    eligible: NDArray[np.bool_],
    peak_to_background_db: NDArray[np.float64],
    step_hz: float,
    max_bridge_gap_frames: int,
) -> NDArray[np.intp]:
    working = working_frequency_hz[gap]
    valid = eligible[gap]
    if anchors:
        anchor_frequency = measured_frequency_hz[anchors]
        chord = np.interp(time_s[gap], time_s[anchors], anchor_frequency)
        # Allow modest curvature across a real transition. With a single
        # anchor, use a fixed envelope so late noise cannot pull the tail away.
        tolerance_hz = max(step_hz, _DISPLAY_GAP_CHORD_FRACTION * float(np.ptp(anchor_frequency)))
        valid &= np.abs(working - chord) <= tolerance_hz
    if len(anchors) == 2 and gap.size <= max_bridge_gap_frames:
        valid &= peak_to_background_db[gap] >= _DISPLAY_SHORT_GAP_MIN_PEAK_TO_BACKGROUND_DB
        connected = np.zeros(gap.size, dtype=np.bool_)
        offsets = range(gap.size)
        for anchor, order in zip(anchors, (offsets, offsets[::-1]), strict=True):
            previous = measured_frequency_hz[anchor]
            for offset in order:
                if not valid[offset] or abs(working[offset] - previous) > step_hz:
                    break
                connected[offset] = True
                previous = working[offset]
        return gap[connected]
    runs = _coherent_working_runs(valid, working, step_hz)
    if not runs:
        return gap[:0]
    if not anchors:
        start, end = max(runs, key=lambda run: run[1] - run[0])
        return gap[start : end + 1]
    return np.concatenate([gap[start : end + 1] for start, end in runs])


def build_display_velocity_curve(
    analysis: ChannelAnalysis,
    *,
    pre_event_display_enabled: bool = True,
    pre_event_display_velocity_m_s: float = 0.0,
    max_bridge_gap_frames: int = DEFAULT_MAX_BRIDGE_GAP_FRAMES,
    event_reference_source: str | None = None,
    use_gated_gapless: bool = False,
) -> DisplayVelocityCurveResult:
    """Build the display velocity curve directly from the STFT ridge or opt-in gated gapless mode."""
    if not isinstance(pre_event_display_enabled, bool):
        raise TypeError("pre_event_display_enabled must be a boolean.")
    if not isinstance(use_gated_gapless, bool):
        raise TypeError("use_gated_gapless must be a boolean.")
    if not math.isfinite(pre_event_display_velocity_m_s):
        raise ResultExportValidationError("pre_event_display_velocity_m_s must be finite.")
    if max_bridge_gap_frames < 0:
        raise ResultExportValidationError("max_bridge_gap_frames must be non-negative.")

    stft = analysis.stft_result
    detection = analysis.signal_detection_result
    time_s = stft.time_s
    states = detection.signal_states
    corrected = analysis.corrected_velocity_m_s
    continuous = analysis.continuous_corrected_velocity_m_s
    total_frames = int(time_s.size)
    measured = np.array([state is SignalState.MEASURED for state in states]) & np.isfinite(corrected)
    in_window = np.array([state is not SignalState.OUTSIDE_ANALYSIS_WINDOW for state in states])
    measured_frames = int(np.count_nonzero(measured))

    if not use_gated_gapless:
        display_start = (
            detection.analysis_start_time_s
            if detection.analysis_start_time_s is not None
            else float(time_s[0])
        )
        display_end = (
            detection.analysis_end_time_s
            if detection.analysis_end_time_s is not None
            else float(time_s[-1])
        )
        manual_ref = detection.manual_event_reference_time_s
        reference_is_active = (
            manual_ref is not None
            and display_start <= manual_ref <= display_end
            and float(time_s[0]) <= manual_ref <= float(time_s[-1])
        )
        work = np.where(in_window, np.asarray(continuous, dtype=np.float64), np.nan)
        pre_event = np.zeros(total_frames, dtype=np.bool_)
        if pre_event_display_enabled and reference_is_active:
            assert manual_ref is not None
            pre_event = (
                in_window
                & (time_s >= display_start)
                & (time_s < manual_ref)
                & (time_s <= display_end)
            )
            work[pre_event] = pre_event_display_velocity_m_s
            resolved_t_event: float | None = float(manual_ref)
            pre_event_source = event_reference_source or "explicit_event_reference"
            pre_event_applied = True
        else:
            resolved_t_event = None
            pre_event_source = (
                "disabled" if not pre_event_display_enabled else "no_event_reference"
            )
            pre_event_applied = False
        return DisplayVelocityCurveResult(
            values=work,
            measured_frames=measured_frames,
            total_frames=total_frames,
            bridged_gap_count=0,
            bridged_frame_count=0,
            bridged_intervals=(),
            smoothing_applied=False,
            pre_event_enabled=pre_event_applied,
            pre_event_time_s=resolved_t_event,
            pre_event_source=pre_event_source,
            pre_event_intervals=_contiguous_true_runs(pre_event),
            pre_event_measured_frames=int(np.count_nonzero(measured & pre_event)),
        )

    dc_leakage = dc_leakage_mask(analysis, in_window)
    display_measured = measured & ~dc_leakage

    manual_ref = detection.manual_event_reference_time_s
    manual_valid = (
        manual_ref is not None and time_s[0] <= manual_ref <= time_s[-1]
    )
    cand = analysis.stream_event_candidates.primary_candidate_time_s
    resolved_t_event = manual_ref if manual_valid else None
    pre_event_source = "disabled"
    if pre_event_display_enabled:
        if manual_valid:
            pre_event_source = event_reference_source or "explicit_event_reference"
        elif cand is not None and time_s[0] <= cand <= time_s[-1] and not dc_leakage[np.searchsorted(time_s, cand)]:
            resolved_t_event = float(cand)
            pre_event_source = "stream_event_candidate"
        elif np.any(display_measured):
            resolved_t_event = float(time_s[_dominant_measured_start(display_measured, max_bridge_gap_frames)])
            pre_event_source = "dominant_measured_cluster"
        else:
            pre_event_source = "no_measured_frames_working_fallback"

    pre_event = np.zeros(total_frames, dtype=np.bool_)
    if pre_event_display_enabled and resolved_t_event is not None:
        pre_event = time_s < resolved_t_event
    active = in_window & ~pre_event
    display_measured &= active
    work = np.where(display_measured, corrected, np.nan)
    work[pre_event] = pre_event_display_velocity_m_s

    # The finite-window scale is independent of FFT zero padding.
    step_hz = _DISPLAY_WINDOW_SCALE_MULTIPLIER * stft.sample_rate_hz / stft.window_length_samples
    measured_step = np.abs(np.diff(detection.refined_frequency_hz))
    smooth = (
        display_measured[:-2] & display_measured[1:-1] & display_measured[2:]
        & (measured_step[:-1] <= step_hz) & (measured_step[1:] <= step_hz)
    )
    indices = np.flatnonzero(smooth) + 1
    work[indices] = 0.25 * corrected[indices - 1] + 0.5 * corrected[indices] + 0.25 * corrected[indices + 1]

    working_frequency = analysis.working_frequency_hz
    frequency = stft.frequency_hz
    first_bin = int(np.searchsorted(frequency, analysis.ridge_result.minimum_frequency_hz))
    last_bin = int(np.searchsorted(frequency, analysis.ridge_result.maximum_frequency_hz, side="right")) - 1
    eligible = np.zeros(total_frames, dtype=np.bool_)
    if first_bin < last_bin:
        eligible = (
            np.isfinite(continuous)
            & ~dc_leakage
            & (working_frequency > frequency[first_bin])
            & (working_frequency < frequency[last_bin])
            & np.array([state is not SignalState.PEAK_AT_BAND_BOUNDARY for state in states])
        )
    backfilled = np.zeros(total_frames, dtype=np.bool_)
    bridged = np.zeros(total_frames, dtype=np.bool_)
    held = np.zeros(total_frames, dtype=np.bool_)
    trailing_zeroed = np.zeros(total_frames, dtype=np.bool_)
    no_support = np.zeros(total_frames, dtype=np.bool_)
    for start, end in _contiguous_true_runs(active & ~display_measured):
        gap = np.arange(start, end + 1)
        left = [start - 1] if start > 0 and display_measured[start - 1] else []
        right = [end + 1] if end + 1 < total_frames and display_measured[end + 1] else []
        working_support = _gap_working_support(
            gap, left + right, time_s, detection.refined_frequency_hz,
            working_frequency, eligible, detection.peak_to_background_db, step_hz,
            max_bridge_gap_frames,
        )
        backfilled[working_support] = True
        work[working_support] = continuous[working_support]
        support = np.concatenate((np.asarray(left, dtype=np.intp), working_support, np.asarray(right, dtype=np.intp)))
        if not support.size:
            work[gap] = pre_event_display_velocity_m_s
            no_support[gap] = True
            continue
        work[gap] = np.interp(time_s[gap], time_s[support], work[support])
        if not right and pre_event_display_enabled:
            tail_gap = gap[gap > support[-1]]
            if tail_gap.size > max_bridge_gap_frames:
                work[tail_gap] = pre_event_display_velocity_m_s
                trailing_zeroed[tail_gap] = True
        interior = (gap > support[0]) & (gap < support[-1])
        bridged[gap] = interior & ~backfilled[gap]
        held[gap] = ~interior & ~backfilled[gap] & ~trailing_zeroed[gap]

    bridged_intervals = _contiguous_true_runs(bridged)
    return DisplayVelocityCurveResult(
        values=work,
        measured_frames=measured_frames,
        total_frames=total_frames,
        bridged_gap_count=len(bridged_intervals),
        bridged_frame_count=int(np.count_nonzero(bridged)),
        bridged_intervals=bridged_intervals,
        smoothing_applied=bool(indices.size),
        pre_event_enabled=pre_event_display_enabled,
        pre_event_time_s=resolved_t_event,
        pre_event_source=pre_event_source,
        backfilled_frame_count=int(np.count_nonzero(backfilled)),
        backfilled_intervals=_contiguous_true_runs(backfilled),
        held_intervals=_contiguous_true_runs(held),
        no_support_intervals=_contiguous_true_runs(no_support),
        suppressed_working_intervals=_contiguous_true_runs(
            active & ~display_measured & ~backfilled & np.isfinite(continuous)
        ),
        pre_event_intervals=_contiguous_true_runs(pre_event),
        pre_event_measured_frames=int(np.count_nonzero(measured & pre_event)),
        dc_leakage_intervals=_contiguous_true_runs(dc_leakage),
        trailing_zeroed_intervals=_contiguous_true_runs(trailing_zeroed),
    )


def allocate_bundle_directory(
    parent_directory: Path,
    *,
    source_path: Path | None,
    analysis_mode: ResultAnalysisMode,
    protected_output_directories: tuple[Path, ...] = (),
) -> Path:
    """Choose a non-overwriting bundle subfolder under a validated parent directory."""
    parent = _validate_output_directory(
        parent_directory,
        protected_output_directories=protected_output_directories,
    )
    parent.mkdir(parents=True, exist_ok=True)
    stem = _safe_filename_token(source_path.stem) if source_path is not None else "pdv_result"
    stem = stem or "pdv_result"
    mode_token = _MODE_DIRECTORY_TOKENS[analysis_mode]
    base_name = f"{stem}_{mode_token}"
    for suffix in range(1, 10_000):
        name = base_name if suffix == 1 else f"{base_name}_{suffix}"
        candidate = parent / name
        if not candidate.exists() and not candidate.is_symlink():
            return candidate
    raise ResultExportWriteError(
        f"Could not allocate a non-overwriting bundle directory under {parent}."
    )


def export_result_bundle(options: ResultBundleOptions) -> ResultBundleReport:
    """Atomically write the unified 5-file bundle (plus opt-in extras) into output_directory."""
    if not options.channel_analyses:
        raise ResultExportValidationError("At least one analyzed channel is required to export.")
    if not isinstance(options.time_origin, ExportTimeOrigin):
        raise TypeError("time_origin must be an ExportTimeOrigin value.")
    if not math.isfinite(options.pre_event_display_velocity_m_s):
        raise ResultExportValidationError("pre_event_display_velocity_m_s must be finite.")
    if options.acceleration_fit_window_s is not None and (
        not options.include_acceleration
        or not math.isfinite(options.acceleration_fit_window_s)
        or options.acceleration_fit_window_s <= 0.0
    ):
        raise ResultExportValidationError(
            "acceleration_fit_window_s requires include_acceleration=True and a positive finite value."
        )

    output_dir = _validate_output_directory(
        options.output_directory,
        protected_output_directories=options.protected_output_directories,
    )
    channels = dict(options.channel_analyses)
    channel_names = tuple(channels)
    tokens: dict[str, str] = {name: channel_token(name) for name in channel_names}
    if len(set(tokens.values())) != len(tokens):
        raise ResultExportValidationError(
            f"Channel export tokens must be unique: {tokens}"
        )

    time_grid, time_values, time_column = _validate_shared_axes(channels, options.time_origin)

    output_dir.mkdir(parents=True, exist_ok=True)
    planned_names = [
        "velocity_raw.csv",
        "velocity_gated.csv",
        "velocity_display.csv",
        "run_summary.json",
    ]
    if options.spectrogram_renderer is not None:
        planned_names.append("spectrogram_ridge.png")
    if options.include_acceleration:
        planned_names.append("acceleration.csv")
    if options.include_full_diagnostics:
        planned_names.extend(f"{tokens[name]}_detail.csv" for name in channel_names)

    collisions = [name for name in planned_names if (output_dir / name).exists() or (output_dir / name).is_symlink()]
    if collisions:
        raise ResultExportWriteError(
            f"Target directory already contains result file(s): {', '.join(collisions)}"
        )

    display_curves: dict[str, DisplayVelocityCurveResult] = {}
    gated_arrays: dict[str, NDArray[np.float64]] = {}
    raw_arrays: dict[str, NDArray[np.float64]] = {}
    for name, analysis in channels.items():
        states = analysis.signal_detection_result.signal_states
        corrected = np.asarray(analysis.corrected_velocity_m_s, dtype=np.float64)
        gated = np.array(
            [
                float(corrected[i]) if states[i] is SignalState.MEASURED and math.isfinite(float(corrected[i])) else np.nan
                for i in range(time_grid.size)
            ],
            dtype=np.float64,
        )
        raw = np.asarray(analysis.continuous_corrected_velocity_m_s, dtype=np.float64)
        gated_arrays[name] = gated
        raw_arrays[name] = raw
        display_curves[name] = build_display_velocity_curve(
            analysis,
            pre_event_display_enabled=options.pre_event_display_enabled,
            pre_event_display_velocity_m_s=options.pre_event_display_velocity_m_s,
            max_bridge_gap_frames=options.max_bridge_gap_frames,
            event_reference_source=options.event_reference_source,
            use_gated_gapless=options.use_gated_gapless_display,
        )

    timestamp = datetime.now(UTC)
    staging = _create_staging_directory(output_dir, timestamp)
    detail_paths: dict[str, Path] = {}
    accel_path: Path | None = None
    plot_path: Path | None = None

    try:
        _write_multi_channel_velocity_csv(
            staging / "velocity_raw.csv",
            time_column=time_column,
            time_values=time_values,
            column_headers=tuple(f"{tokens[n]}_raw_velocity_m_s" for n in channel_names),
            arrays=tuple(raw_arrays[n] for n in channel_names),
        )
        _write_multi_channel_velocity_csv(
            staging / "velocity_gated.csv",
            time_column=time_column,
            time_values=time_values,
            column_headers=tuple(f"{tokens[n]}_gated_velocity_m_s" for n in channel_names),
            arrays=tuple(gated_arrays[n] for n in channel_names),
        )
        _write_multi_channel_velocity_csv(
            staging / "velocity_display.csv",
            time_column=time_column,
            time_values=time_values,
            column_headers=tuple(f"{tokens[n]}_display_velocity_m_s" for n in channel_names),
            arrays=tuple(display_curves[n].values for n in channel_names),
        )

        if options.spectrogram_renderer is not None:
            staged_plot = staging / "spectrogram_ridge.png"
            options.spectrogram_renderer(staged_plot)
            if not staged_plot.is_file() or staged_plot.stat().st_size == 0:
                raise ResultExportWriteError("Spectrogram renderer did not produce spectrogram_ridge.png.")
            plot_path = output_dir / "spectrogram_ridge.png"

        accel_meta: dict[str, Any] = {}
        if options.include_acceleration:
            staged_accel = staging / "acceleration.csv"
            accel_meta = _write_bundle_acceleration_csv(
                staged_accel,
                channels=channels,
                tokens=tokens,
                time_column=time_column,
                time_values=time_values,
                time_origin=options.time_origin,
                fit_window_s=options.acceleration_fit_window_s,
                dechirp_results=options.dechirp_results,
            )
            accel_path = output_dir / "acceleration.csv"

        if options.include_full_diagnostics:
            for name in channel_names:
                detail_name = f"{tokens[name]}_detail.csv"
                _write_bundle_detail_csv(
                    staging / detail_name,
                    channel_name=name,
                    analysis=channels[name],
                    analysis_mode=options.analysis_mode,
                )
                detail_paths[name] = output_dir / detail_name

        outputs_manifest: dict[str, object] = {
            "velocity_raw_csv": "velocity_raw.csv",
            "velocity_gated_csv": "velocity_gated.csv",
            "velocity_display_csv": "velocity_display.csv",
            "run_summary_json": "run_summary.json",
            "spectrogram_ridge_png": "spectrogram_ridge.png" if plot_path is not None else None,
            "acceleration_csv": "acceleration.csv" if accel_path is not None else None,
            "detail_csvs": {name: f"{tokens[name]}_detail.csv" for name in detail_paths},
        }
        quality_map, warnings_list = _build_quality_and_warnings(
            channels,
            extra_warnings=options.extra_warnings,
        )
        summary = _build_run_summary(
            options=options,
            timestamp=timestamp,
            time_column=time_column,
            channels=channels,
            tokens=tokens,
            display_curves=display_curves,
            quality_map=quality_map,
            warnings=warnings_list,
            accel_meta=accel_meta,
            outputs=outputs_manifest,
        )
        _write_json(staging / "run_summary.json", summary)

        if options.pre_publish_hook is not None:
            options.pre_publish_hook()

        _publish_staging(staging, output_dir)
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise

    return ResultBundleReport(
        output_directory=output_dir,
        velocity_raw_csv_path=output_dir / "velocity_raw.csv",
        velocity_gated_csv_path=output_dir / "velocity_gated.csv",
        velocity_display_csv_path=output_dir / "velocity_display.csv",
        run_summary_json_path=output_dir / "run_summary.json",
        spectrogram_ridge_png_path=plot_path,
        acceleration_csv_path=accel_path,
        detail_csv_paths=detail_paths,
        channel_names=channel_names,
        channel_tokens=tokens,
        display_curves=display_curves,
        warnings=tuple(warnings_list),
        channel_frequency_bounds_hz={
            name: (analysis.ridge_result.minimum_frequency_hz, analysis.ridge_result.maximum_frequency_hz)
            for name, analysis in channels.items()
        },
        auto_band_retry=options.auto_band_retry,
    )


def _contiguous_true_runs(mask: NDArray[np.bool_]) -> tuple[tuple[int, int], ...]:
    if not mask.size or not np.any(mask):
        return ()
    edges = np.flatnonzero(np.diff(mask.astype(np.int8), prepend=0, append=0))
    return tuple((int(start), int(stop) - 1) for start, stop in zip(edges[::2], edges[1::2], strict=True))


def _csv_cell(value: float) -> str:
    return "" if not math.isfinite(value) else repr(value)


def _safe_filename_token(value: str) -> str:
    normalized = value.strip()
    normalized = "".join(
        "-" if ch in _INVALID_FILENAME_CHARS or ord(ch) < 32 else ch
        for ch in normalized
    )
    normalized = re.sub(r"\s+", "_", normalized).strip(". _-")
    if normalized.split(".", 1)[0].upper() in _WINDOWS_RESERVED_NAMES:
        normalized = f"pdv_{normalized}"
    return normalized[:100]


def _validate_output_directory(
    directory: Path,
    *,
    protected_output_directories: tuple[Path, ...],
) -> Path:
    if not isinstance(directory, Path):
        raise TypeError("output_directory must be a pathlib.Path instance.")
    expanded = directory.expanduser()
    resolved = expanded.resolve()
    for candidate in (expanded, resolved):
        parts = tuple(part.casefold() for part in candidate.parts)
        if any(pair == ("data", "raw") for pair in zip(parts, parts[1:], strict=False)):
            raise ResultExportValidationError(f"Cannot export inside data/raw: {directory}")
    for protected in protected_output_directories:
        if resolved.is_relative_to(protected.expanduser().resolve()):
            raise ResultExportValidationError(
                f"Cannot export into protected directory {protected}: {directory}"
            )
    if resolved.exists() and not resolved.is_dir():
        raise ResultExportValidationError(f"Output destination is not a directory: {directory}")
    return resolved


def _validate_shared_axes(
    channels: Mapping[str, ChannelAnalysis],
    time_origin: ExportTimeOrigin,
) -> tuple[NDArray[np.float64], NDArray[np.float64], str]:
    first_name = next(iter(channels))
    first_analysis = channels[first_name]
    time_grid = np.asarray(first_analysis.stft_result.time_s, dtype=np.float64)
    if time_grid.ndim != 1 or time_grid.size == 0 or not np.all(np.isfinite(time_grid)):
        raise ResultExportValidationError(f"Channel {first_name!r} has an invalid STFT time axis.")
    for name, analysis in channels.items():
        other_time = np.asarray(analysis.stft_result.time_s, dtype=np.float64)
        if not np.array_equal(other_time, time_grid):
            raise ResultExportValidationError(
                f"Channel {name!r} time axis does not match {first_name!r} for combined export."
            )
        if len(analysis.signal_detection_result.signal_states) != time_grid.size:
            raise ResultExportValidationError(f"Channel {name!r} signal states length mismatch.")
        if np.asarray(analysis.continuous_corrected_velocity_m_s).shape != time_grid.shape:
            raise ResultExportValidationError(f"Channel {name!r} raw velocity length mismatch.")
        if np.asarray(analysis.corrected_velocity_m_s).shape != time_grid.shape:
            raise ResultExportValidationError(f"Channel {name!r} corrected velocity length mismatch.")

    if time_origin is ExportTimeOrigin.EVENT:
        refs = [analysis.signal_detection_result.manual_event_reference_time_s for analysis in channels.values()]
        if any(ref is None or not math.isfinite(ref) for ref in refs):
            raise ResultExportValidationError(
                "Event time origin requires an explicit event reference time for all exported channels."
            )
        ref0 = float(refs[0])  # type: ignore[arg-type]
        if any(not math.isclose(float(r), ref0, rel_tol=0.0, abs_tol=1e-12) for r in refs if r is not None):
            raise ResultExportValidationError(
                "All exported channels must share one event reference time for combined time_from_event_s export."
            )
        return time_grid, event_relative_time_s(time_grid, ref0), "time_from_event_s"
    return time_grid, time_grid, "time_s"


def _create_staging_directory(output_directory: Path, timestamp: datetime) -> Path:
    base_name = timestamp.strftime(".pdv_bundle_%Y%m%dT%H%M%SZ")
    for suffix in range(1, 10_000):
        name = base_name if suffix == 1 else f"{base_name}_{suffix}"
        candidate = output_directory / name
        try:
            candidate.mkdir()
            return candidate
        except FileExistsError:
            continue
        except OSError as exc:
            raise ResultExportWriteError(
                f"Export output directory is not writable: {output_directory}"
            ) from exc
    raise ResultExportWriteError("Could not create temporary staging directory for export.")


def _publish_staging(staging: Path, output_directory: Path) -> None:
    paths = sorted(staging.iterdir(), key=lambda p: (p.name == "run_summary.json", p.name))
    published: list[Path] = []
    try:
        for src in paths:
            dst = output_directory / src.name
            os.link(src, dst)
            published.append(dst)
    except OSError as exc:
        for dst in reversed(published):
            dst.unlink(missing_ok=True)
        raise ResultExportWriteError(f"Could not commit bundle files into {output_directory}: {exc}") from exc
    for src in paths:
        src.unlink(missing_ok=True)
    staging.rmdir()


def _write_multi_channel_velocity_csv(
    path: Path,
    *,
    time_column: str,
    time_values: NDArray[np.float64],
    column_headers: tuple[str, ...],
    arrays: tuple[NDArray[np.float64], ...],
) -> None:
    try:
        with path.open("x", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow((time_column, *column_headers))
            for idx in range(time_values.size):
                row = [_csv_cell(float(time_values[idx]))]
                row.extend(_csv_cell(float(arr[idx])) for arr in arrays)
                writer.writerow(row)
    except OSError as exc:
        raise ResultExportWriteError(f"Could not write {path.name}: {exc}") from exc


def _write_bundle_acceleration_csv(
    path: Path,
    *,
    channels: Mapping[str, ChannelAnalysis],
    tokens: Mapping[str, str],
    time_column: str,
    time_values: NDArray[np.float64],
    time_origin: ExportTimeOrigin,
    fit_window_s: float | None,
    dechirp_results: Mapping[str, DechirpResult],
) -> dict[str, Any]:
    fields: list[str] = [time_column]
    series: list[NDArray[np.float64] | tuple[str, ...]] = []
    per_channel: dict[str, Any] = {}
    for name, analysis in channels.items():
        tok = tokens[name]
        deriv = channel_acceleration(analysis)
        fitted = channel_acceleration(analysis, window_s=fit_window_s) if fit_window_s is not None else None
        dechirp = dechirp_results.get(name)
        fields.extend([f"{tok}_velocity_m_s", f"{tok}_acceleration_m_s2"])
        series.extend([np.asarray(analysis.plot_velocity_m_s, dtype=np.float64), np.asarray(deriv.acceleration_m_s2, dtype=np.float64)])
        ch_meta: dict[str, Any] = {
            **acceleration_metadata(analysis),
            "csv_file": "acceleration.csv",
            "velocity_column": f"{tok}_velocity_m_s",
            "acceleration_column": f"{tok}_acceleration_m_s2",
            "time_origin": time_origin.value,
            "row_count": int(time_values.size),
        }
        if fitted is not None:
            fields.append(f"{tok}_local_linear_acceleration_m_s2")
            series.append(np.asarray(fitted.acceleration_m_s2, dtype=np.float64))
            ch_meta["local_fit"] = {
                "method": "local_linear_least_squares",
                "window_s": fit_window_s,
                "column": f"{tok}_local_linear_acceleration_m_s2",
            }
        if dechirp is not None:
            fields.extend([f"{tok}_dechirp_apparent_acceleration_m_s2", f"{tok}_dechirp_flag"])
            series.extend([np.asarray(dechirp.apparent_acceleration_m_s2, dtype=np.float64), dechirp.flags])
            ch_meta["dechirp"] = {
                "method": "local_real_voltage_linear_chirp",
                "window_samples": dechirp.settings.window_samples,
                "acceleration_column": f"{tok}_dechirp_apparent_acceleration_m_s2",
                "flag_column": f"{tok}_dechirp_flag",
            }
        per_channel[name] = ch_meta

    try:
        with path.open("x", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow(fields)
            for idx in range(time_values.size):
                row = [_csv_cell(float(time_values[idx]))]
                for item in series:
                    if isinstance(item, tuple):
                        row.append(item[idx])
                    else:
                        row.append(_csv_cell(float(item[idx])))
                writer.writerow(row)
    except OSError as exc:
        raise ResultExportWriteError(f"Could not write {path.name}: {exc}") from exc
    return per_channel


def _write_bundle_detail_csv(
    path: Path,
    *,
    channel_name: str,
    analysis: ChannelAnalysis,
    analysis_mode: ResultAnalysisMode,
) -> None:
    detection = analysis.signal_detection_result
    relative = event_relative_time_s(detection.time_s, detection.manual_event_reference_time_s)
    uncertainty = estimate_dolan_velocity_uncertainty(analysis).working_corrected_uncertainty_m_s
    try:
        with path.open("x", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=_DETAIL_CSV_FIELDS, lineterminator="\n")
            writer.writeheader()
            for idx in range(detection.time_s.size):
                origin = analysis.velocity_origins[idx]
                writer.writerow(
                    {
                        "time_s": _csv_cell(float(detection.time_s[idx])),
                        "time_from_event_s": _csv_cell(float(relative[idx])),
                        "coarse_peak_frequency_hz": _csv_cell(float(detection.coarse_peak_frequency_hz[idx])),
                        "refined_frequency_hz": _csv_cell(float(detection.refined_frequency_hz[idx])),
                        "working_frequency_hz": _csv_cell(float(analysis.continuous_frequency_hz[idx])),
                        "apparent_velocity_m_s": _csv_cell(float(detection.apparent_velocity_m_s[idx])),
                        "angle_corrected_apparent_velocity_m_s": _csv_cell(
                            float(analysis.angle_corrected_apparent_velocity_m_s[idx])
                        ),
                        "corrected_velocity_m_s": _csv_cell(float(analysis.corrected_velocity_m_s[idx])),
                        "continuous_apparent_velocity_m_s": _csv_cell(
                            float(analysis.continuous_apparent_velocity_m_s[idx])
                        ),
                        "continuous_angle_corrected_apparent_velocity_m_s": _csv_cell(
                            float(analysis.continuous_angle_corrected_apparent_velocity_m_s[idx])
                        ),
                        "continuous_corrected_velocity_m_s": _csv_cell(
                            float(analysis.continuous_corrected_velocity_m_s[idx])
                        ),
                        "display_velocity_m_s": _csv_cell(float(analysis.plot_velocity_m_s[idx])),
                        "velocity_uncertainty_m_s": _csv_cell(float(uncertainty[idx])),
                        "ridge_quality_flag": analysis.ridge_result.quality_flags[idx].value,
                        "ridge_refinement_status": detection.refinement_statuses[idx].value,
                        "ridge_selection_origin": analysis.automatic_ridge_selection_result.origins[idx],
                        "selected_candidate_rank": str(
                            analysis.automatic_ridge_selection_result.selected_candidate_rank[idx]
                        ),
                        "signal_state": detection.signal_states[idx].value,
                        "working_source": analysis.working_source[idx].value,
                        "velocity_origin": origin,
                        "is_pre_event_display_only": str(origin == PRE_EVENT_DISPLAY_ORIGIN).lower(),
                        "channel": channel_name,
                        "analysis_mode": analysis_mode.value,
                    }
                )
    except OSError as exc:
        raise ResultExportWriteError(f"Could not write {path.name}: {exc}") from exc


def _build_quality_and_warnings(
    channels: Mapping[str, ChannelAnalysis],
    *,
    extra_warnings: tuple[str, ...],
) -> tuple[dict[str, dict[str, object]], list[str]]:
    quality_map: dict[str, dict[str, object]] = {}
    warnings_list: list[str] = list(extra_warnings)
    for name, analysis in channels.items():
        detection = analysis.signal_detection_result
        states = detection.signal_states
        counts = Counter(states)
        measured = counts[SignalState.MEASURED]
        total = len(states)
        db = detection.peak_to_background_db[[state is SignalState.MEASURED for state in states]]
        finite_db = db[np.isfinite(db)]
        ch_warnings: list[str] = []
        if measured == 0:
            ch_warnings.append("No frames passed the formal signal quality gate.")
        for state in SignalState:
            if state not in {SignalState.MEASURED, SignalState.OUTSIDE_ANALYSIS_WINDOW} and counts[state]:
                ch_warnings.append(f"{counts[state]} frame(s) flagged {state.value}.")
        wavelength_warning = analysis.velocity_correction_result.wavelength_validation_message
        if wavelength_warning is not None:
            ch_warnings.append(wavelength_warning)
        for warning in ch_warnings:
            prefixed = f"{name}: {warning}"
            if prefixed not in warnings_list:
                warnings_list.append(prefixed)
        uncertainty = estimate_dolan_velocity_uncertainty(analysis)
        quality_map[name] = {
            "total_frames": total,
            "measured": measured,
            "measured_fraction": measured / total if total else 0.0,
            **{state.value: counts[state] for state in SignalState if state is not SignalState.MEASURED},
            "continuity_reselection_count": len(
                analysis.automatic_ridge_selection_result.reselected_frame_indices
            ),
            "primary_event_candidate_time_s": analysis.stream_event_candidates.primary_candidate_time_s,
            "median_peak_to_background_db": float(np.median(finite_db)) if finite_db.size else None,
            "max_peak_to_background_db": float(finite_db.max()) if finite_db.size else None,
            "dolan_2010_uncertainty": {
                "model": "Dolan (2010), Rev. Sci. Instrum. 81, 053905",
                "window_scale_factor": uncertainty.window_scale_factor,
                "effective_window_duration_s": uncertainty.effective_window_duration_s,
                "median_measured_uncertainty_m_s": uncertainty.median_formal_uncertainty_m_s,
                "p95_measured_uncertainty_m_s": uncertainty.p95_formal_uncertainty_m_s,
            },
            "warnings": ch_warnings,
        }
    return quality_map, warnings_list


def _build_run_summary(
    *,
    options: ResultBundleOptions,
    timestamp: datetime,
    time_column: str,
    channels: Mapping[str, ChannelAnalysis],
    tokens: Mapping[str, str],
    display_curves: Mapping[str, DisplayVelocityCurveResult],
    quality_map: Mapping[str, Mapping[str, object]],
    warnings: list[str],
    accel_meta: Mapping[str, Any],
    outputs: Mapping[str, object],
) -> dict[str, Any]:
    first_analysis = next(iter(channels.values()))
    source_path = options.source_path or first_analysis.stft_result.source_path
    correction_meta = velocity_correction_metadata(first_analysis.velocity_correction_result)
    stft_meta = {
        name: {
            "window_name": analysis.stft_result.window_name,
            "window_length_samples": analysis.stft_result.window_length_samples,
            "overlap_samples": analysis.stft_result.overlap_samples,
            "hop_samples": analysis.stft_result.hop_samples,
            "nfft": analysis.stft_result.nfft,
            "sample_rate_hz": analysis.stft_result.sample_rate_hz,
            "detrend_applied": analysis.stft_result.detrend_applied,
            "search_minimum_frequency_hz": analysis.ridge_result.minimum_frequency_hz,
            "search_maximum_frequency_hz": analysis.ridge_result.maximum_frequency_hz,
        }
        for name, analysis in channels.items()
    }
    display_processing = {
        name: {
            "measured_frames": curve.measured_frames,
            "total_frames": curve.total_frames,
            "smoothing": "3-frame [1,2,1]/4 within continuous measured runs"
            if curve.smoothing_applied else "none",
            "smoothing_applied": curve.smoothing_applied,
            "max_bridge_gap_frames": options.max_bridge_gap_frames,
            "bridged_gap_count": curve.bridged_gap_count,
            "bridged_frame_count": curve.bridged_frame_count,
            "bridged_intervals": [[s, e] for s, e in curve.bridged_intervals],
            "backfilled_gap_count": len(curve.backfilled_intervals),
            "backfilled_frame_count": curve.backfilled_frame_count,
            "backfilled_intervals": [[s, e] for s, e in curve.backfilled_intervals],
            "held_intervals": [[s, e] for s, e in curve.held_intervals],
            "trailing_zeroed_intervals": [[s, e] for s, e in curve.trailing_zeroed_intervals],
            "trailing_zeroed_frame_count": sum(e - s + 1 for s, e in curve.trailing_zeroed_intervals),
            "trailing_zero_display_velocity_m_s": (
                options.pre_event_display_velocity_m_s if curve.trailing_zeroed_intervals else None
            ),
            "no_support_intervals": [[s, e] for s, e in curve.no_support_intervals],
            "no_support_display_velocity_m_s": options.pre_event_display_velocity_m_s,
            "suppressed_working_intervals": [[s, e] for s, e in curve.suppressed_working_intervals],
            "dc_leakage_intervals": [[s, e] for s, e in curve.dc_leakage_intervals],
            "display_mode": (
                "gated_gapless" if options.use_gated_gapless_display else "direct_stft_ridge"
            ),
            "gapless_working_backfill": options.use_gated_gapless_display,
            "minimum_coherent_working_run_frames": _DISPLAY_MINIMUM_WORKING_RUN_FRAMES,
            "working_frequency_step_limit_hz": (
                _DISPLAY_WINDOW_SCALE_MULTIPLIER * channels[name].stft_result.sample_rate_hz
                / channels[name].stft_result.window_length_samples
            ),
            "gap_chord_span_tolerance_fraction": _DISPLAY_GAP_CHORD_FRACTION,
            "pre_event_enabled": curve.pre_event_enabled,
            "pre_event_time_s": curve.pre_event_time_s,
            "pre_event_source": curve.pre_event_source,
            "pre_event_intervals": [[s, e] for s, e in curve.pre_event_intervals],
            "pre_event_measured_frames": curve.pre_event_measured_frames,
            "pre_event_display_velocity_m_s": options.pre_event_display_velocity_m_s
            if curve.pre_event_enabled else None,
        }
        for name, curve in display_curves.items()
    }
    document: dict[str, Any] = {
        "schema_version": BUNDLE_SCHEMA_VERSION,
        "software_version": options.dps_studio_version,
        "dps_studio_version": options.dps_studio_version,
        "generated_at": timestamp.isoformat().replace("+00:00", "Z"),
        "analysis_mode": options.analysis_mode.value,
        "analysis_profile_name": options.analysis_profile_name,
        "time_origin": options.time_origin.value,
        "time_column": time_column,
        "source_path": str(source_path) if source_path is not None else None,
        "source_sha256": options.source_sha256,
        "input_unchanged": True if options.source_sha256 is not None else None,
        "channels": list(channels),
        "channel_tokens": dict(tokens),
        "input_format": dict(options.input_format),
        "experimental_conditions": dict(options.experimental_conditions),
        "analysis_parameters": dict(options.analysis_parameters),
        "stft_and_ridge": stft_meta,
        "velocity_correction": correction_meta,
        "event_reference": {
            "event_reference_time_s": first_analysis.signal_detection_result.manual_event_reference_time_s,
            "event_reference_source": options.event_reference_source,
            "event_time_source": options.event_time_source,
        },
        "auto_band_retry": dict(options.auto_band_retry),
        "display_processing": display_processing,
        "quality": dict(quality_map),
        "warnings": warnings,
        "outputs": dict(outputs),
    }
    if accel_meta:
        document["acceleration_export"] = dict(accel_meta)
    return document


def _write_json(path: Path, document: dict[str, Any]) -> None:
    try:
        with path.open("x", encoding="utf-8", newline="") as handle:
            json.dump(document, handle, ensure_ascii=False, indent=2, allow_nan=False)
            handle.write("\n")
    except (OSError, TypeError, ValueError) as exc:
        raise ResultExportWriteError(f"Could not write {path.name}: {exc}") from exc

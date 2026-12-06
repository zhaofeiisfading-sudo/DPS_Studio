"""Automatic search-band retries on the existing Production STFT."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from dps_studio.core.quality import SignalState
from dps_studio.core.workflow.dc_leakage import dc_leakage_mask
from dps_studio.core.workflow.models import ChannelAnalysis


_LOW_FREQ_RETRY_STEPS_HZ = (0.20e9, 0.35e9, 0.50e9)
_HIGH_FREQ_RETRY_STEPS_HZ = (8.0e9, 10.0e9, 12.0e9, 16.0e9, 20.0e9)
_DC_CLEARED_FLOOR_HZ = 0.35e9
_BAND_TOLERANCE_HZ = 1e-6


def measured_frame_counts(analysis: ChannelAnalysis) -> tuple[int, int, float]:
    states = analysis.signal_detection_result.signal_states
    total = len(states)
    measured = sum(state is SignalState.MEASURED for state in states)
    return measured, total, (measured / total if total else 0.0)


def _clean_measurements(
    analysis: ChannelAnalysis, in_window: NDArray[np.bool_],
) -> tuple[NDArray[np.bool_], int]:
    measured = np.array([
        state is SignalState.MEASURED for state in analysis.signal_detection_result.signal_states
    ], dtype=np.bool_)
    dc = dc_leakage_mask(analysis, in_window)
    return measured & ~dc, int(np.count_nonzero(measured & dc))


def clean_measured_frame_counts(analysis: ChannelAnalysis) -> tuple[int, int, float, int]:
    """Count clean measured frames, retaining the full STFT frame denominator."""
    clean, dc_measured = _clean_measurements(analysis, _in_window(analysis))
    count = int(np.count_nonzero(clean))
    return count, clean.size, count / clean.size if clean.size else 0.0, dc_measured


def _in_window(analysis: ChannelAnalysis) -> NDArray[np.bool_]:
    return np.array([
        state is not SignalState.OUTSIDE_ANALYSIS_WINDOW
        for state in analysis.signal_detection_result.signal_states
    ], dtype=np.bool_)


@dataclass(frozen=True, slots=True)
class _BandEvidence:
    analysis: ChannelAnalysis
    low_hz: float
    high_hz: float
    in_window_frames: int
    clean_frequencies: NDArray[np.float64]
    clean_measured: int
    dc_measured: int
    lower_boundary_frames: int
    upper_boundary_frames: int

    @property
    def total(self) -> int:
        return self.analysis.stft_result.time_s.size

    @property
    def clean_fraction(self) -> float:
        return self.clean_measured / self.total if self.total else 0.0

    @property
    def measured_fraction(self) -> float:
        return (self.clean_measured + self.dc_measured) / self.total if self.total else 0.0

    @property
    def max_clean_hz(self) -> float:
        return float(self.clean_frequencies.max(initial=0.0))

    @property
    def bin_width_hz(self) -> float:
        freqs = self.analysis.stft_result.frequency_hz
        return float(freqs[1] - freqs[0]) if freqs.size > 1 else 0.0

    def attempt(self, baseline: _BandEvidence) -> dict[str, object]:
        return {
            "min_freq_hz": self.low_hz,
            "max_freq_hz": self.high_hz,
            "measured": self.clean_measured + self.dc_measured,
            "total_frames": self.total,
            "measured_fraction": self.measured_fraction,
            "improvement": self.measured_fraction - baseline.measured_fraction,
            "clean_measured": self.clean_measured,
            "dc_measured": self.dc_measured,
            "clean_measured_fraction": self.clean_fraction,
            "clean_improvement": self.clean_fraction - baseline.clean_fraction,
        }


def _band_evidence(analysis: ChannelAnalysis, low_hz: float, high_hz: float) -> _BandEvidence:
    in_window = _in_window(analysis)
    clean, dc_measured = _clean_measurements(analysis, in_window)
    detection = analysis.signal_detection_result
    boundary = np.array([
        state is SignalState.PEAK_AT_BAND_BOUNDARY for state in detection.signal_states
    ], dtype=np.bool_)
    freqs = analysis.stft_result.frequency_hz
    df_hz = float(freqs[1] - freqs[0]) if freqs.size > 1 else 0.0
    working = analysis.working_frequency_hz
    clean_frequencies = detection.refined_frequency_hz[clean]
    return _BandEvidence(
        analysis, low_hz, high_hz, int(np.count_nonzero(in_window)),
        clean_frequencies[np.isfinite(clean_frequencies)], int(np.count_nonzero(clean)), dc_measured,
        int(np.count_nonzero(boundary & (working <= low_hz + 3.0 * df_hz + _BAND_TOLERANCE_HZ))),
        int(np.count_nonzero(boundary & (working >= high_hz - 3.0 * df_hz))),
    )


def _strong_lower_candidate(candidate: _BandEvidence, baseline: _BandEvidence) -> bool:
    return (
        candidate.clean_fraction >= 0.15
        and candidate.clean_fraction - baseline.clean_fraction >= 0.10
    )


def _prefer_lower_candidate(
    candidate: _BandEvidence, best: _BandEvidence, baseline: _BandEvidence,
) -> bool:
    if _strong_lower_candidate(candidate, baseline) and _strong_lower_candidate(best, baseline):
        if candidate.dc_measured != best.dc_measured:
            return candidate.dc_measured < best.dc_measured
    if candidate.dc_measured == 0 < best.dc_measured:
        return candidate.clean_fraction >= 0.95 * best.clean_fraction
    if best.dc_measured == 0 < candidate.dc_measured:
        return best.clean_fraction < 0.95 * candidate.clean_fraction
    return candidate.clean_fraction > best.clean_fraction


def _retry_lower(
    baseline: _BandEvidence, evaluate: Callable[[float, float], ChannelAnalysis],
) -> tuple[_BandEvidence, list[dict[str, object]], str]:
    attempts: list[dict[str, object]] = []
    best: _BandEvidence | None = None
    freqs = baseline.analysis.stft_result.frequency_hz
    for low_hz in _LOW_FREQ_RETRY_STEPS_HZ:
        if low_hz <= baseline.low_hz + _BAND_TOLERANCE_HZ:
            continue
        if np.count_nonzero((freqs >= low_hz) & (freqs <= baseline.high_hz)) < 2:
            continue
        candidate = _band_evidence(evaluate(low_hz, baseline.high_hz), low_hz, baseline.high_hz)
        attempts.append(candidate.attempt(baseline))
        if best is None or _prefer_lower_candidate(candidate, best, baseline):
            best = candidate
        # A strong DC-free result needs no further increase in the low cutoff.
        if best is candidate and candidate.dc_measured == 0:
            if _strong_lower_candidate(candidate, baseline):
                return candidate, attempts, "first_ge_0.15_and_delta_ge_0.10"
    if best is not None and best.clean_fraction - baseline.clean_fraction >= 0.05:
        return best, attempts, "best_delta_ge_0.05"
    return baseline, attempts, "insufficient_improvement"


def _has_upper_candidate_energy(baseline: _BandEvidence) -> bool:
    """Screen for peaks above the ceiling in enough frames to justify a band retry."""
    stft = baseline.analysis.stft_result
    freqs = stft.frequency_hz
    split = int(np.searchsorted(freqs, baseline.high_hz, side="right"))
    if split >= freqs.size:
        return False
    active = _in_window(baseline.analysis)
    upper = np.abs(stft.spectrum[split:, active])
    peak = np.max(upper, axis=0)
    background = np.median(upper, axis=0)
    # Require 10 dB of spectral contrast above the ceiling before probing.
    peaks = (peak > 0.0) & (peak >= 10.0**0.5 * background)
    return int(np.count_nonzero(peaks)) >= 8


def _retry_upper(
    baseline: _BandEvidence,
    ceilings: tuple[float, ...],
    probe_floor_hz: float,
    nyquist_hz: float,
    evaluate: Callable[[float, float], ChannelAnalysis],
) -> tuple[_BandEvidence, list[dict[str, object]], str]:
    attempts: list[dict[str, object]] = []
    pending: tuple[_BandEvidence, str] | None = None
    floors = (baseline.low_hz, probe_floor_hz) if probe_floor_hz > baseline.low_hz else (
        baseline.low_hz,
    )
    freqs = baseline.analysis.stft_result.frequency_hz
    for high_hz in ceilings:
        best_at_ceiling: tuple[_BandEvidence, str] | None = None
        best_fraction = 0.0
        for low_hz in floors:
            if np.count_nonzero((freqs >= low_hz) & (freqs <= high_hz)) < 2:
                continue
            candidate = _band_evidence(evaluate(low_hz, high_hz), low_hz, high_hz)
            best_fraction = max(best_fraction, candidate.clean_fraction)
            delta_frames = candidate.clean_measured - baseline.clean_measured
            near_old_max = int(np.count_nonzero(
                candidate.clean_frequencies > baseline.high_hz - 0.15e9
            ))
            reason = ""
            if (
                delta_frames >= 10 and candidate.clean_fraction - baseline.clean_fraction >= 0.05
                and near_old_max >= 8
            ):
                reason = "new_clean_signal"
            elif (
                baseline.upper_boundary_frames >= 3 and candidate.upper_boundary_frames < 3
                and delta_frames >= 5
            ):
                reason = "resolved_upper_boundary_clipping"
            peak_hz = candidate.max_clean_hz
            headroom_hz = min(nyquist_hz, peak_hz + max(0.5e9, 0.10 * peak_hz))
            has_headroom = high_hz >= headroom_hz - _BAND_TOLERANCE_HZ
            attempts.append({
                **candidate.attempt(baseline),
                "delta_clean_frames": delta_frames,
                "frames_near_or_above_old_max": near_old_max,
                "upper_boundary_peaked_frames": candidate.upper_boundary_frames,
                "max_clean_frequency_hz": peak_hz,
                "has_headroom": has_headroom,
                "accepted_reason": reason or None,
            })
            if reason and has_headroom and (
                best_at_ceiling is None or (candidate.clean_fraction, -candidate.dc_measured) > (
                    best_at_ceiling[0].clean_fraction, -best_at_ceiling[0].dc_measured
                )
            ):
                best_at_ceiling = candidate, reason
        if pending is not None and best_fraction - pending[0].clean_fraction < 0.05:
            return pending[0], attempts, pending[1]
        pending = best_at_ceiling
    if pending is not None:
        return pending[0], attempts, pending[1]
    return baseline, attempts, "insufficient_improvement_or_headroom"


def run_auto_band_retry(
    *,
    analyses: dict[str, ChannelAnalysis],
    minimum_frequency_hz: float,
    maximum_frequency_hz: float,
    evaluate_channel: Callable[[str, float], ChannelAnalysis] | None = None,
    disabled_reason: str | None = None,
    evaluate_channel_band: Callable[[str, float, float], ChannelAnalysis] | None = None,
    allow_low_retry: bool = True,
    allow_upper_expand: bool = True,
) -> tuple[dict[str, ChannelAnalysis], dict[str, tuple[float, float]], dict[str, object]]:
    """Retry each channel independently, retaining any caller-locked bound."""
    allow_low_retry = allow_low_retry and disabled_reason is None
    allow_upper_expand = allow_upper_expand and disabled_reason is None and evaluate_channel_band is not None
    if allow_low_retry and evaluate_channel is None and evaluate_channel_band is None:
        raise TypeError("Lower-band retry requires a channel evaluator.")
    updated = dict(analyses)
    channel_bounds: dict[str, tuple[float, float]] = {}
    channel_reports: dict[str, object] = {}
    adjusted_channels: list[str] = []
    any_triggered = False
    any_upper_triggered = False

    for name, analysis in analyses.items():
        def evaluate(low_hz: float, high_hz: float) -> ChannelAnalysis:
            if evaluate_channel_band is not None:
                return evaluate_channel_band(name, low_hz, high_hz)
            assert evaluate_channel is not None
            return evaluate_channel(name, low_hz)

        baseline = _band_evidence(analysis, minimum_frequency_hz, maximum_frequency_hz)
        chosen = baseline
        count = baseline.in_window_frames
        lower_boundary = baseline.lower_boundary_frames
        dc_clutter_fraction = (lower_boundary + baseline.dc_measured) / count if count else 0.0
        low_triggered = allow_low_retry and baseline.clean_fraction < 0.05 and dc_clutter_fraction >= 0.50
        lower_attempts: list[dict[str, object]] = []
        lower_reason = "kept_baseline"
        if low_triggered:
            chosen, lower_attempts, lower_reason = _retry_lower(baseline, evaluate)

        low_accepted = chosen.low_hz != minimum_frequency_hz
        post_lower = chosen
        df_hz = chosen.bin_width_hz
        upper_touch = chosen.upper_boundary_frames >= 3 or (
            chosen.clean_measured > 0
            and chosen.max_clean_hz >= maximum_frequency_hz - max(3.0 * df_hz, 0.25e9)
        )
        probe_floor_hz = chosen.low_hz
        if low_triggered and not low_accepted:
            probe_floor_hz = max(probe_floor_hz, _DC_CLEARED_FLOOR_HZ)
        stft = chosen.analysis.stft_result
        nyquist_hz = float(stft.frequency_hz[-1])
        upper_triggered = False
        upper_attempts: list[dict[str, object]] = []
        upper_reason = "kept_baseline"
        if (
            allow_upper_expand and count and nyquist_hz > maximum_frequency_hz + _BAND_TOLERANCE_HZ
        ):
            upper_triggered = upper_touch or (
                chosen.clean_fraction < 0.25 and _has_upper_candidate_energy(chosen)
            )
            if upper_triggered:
                ceilings = tuple(
                    step for step in _HIGH_FREQ_RETRY_STEPS_HZ
                    if maximum_frequency_hz < step < nyquist_hz
                ) + (nyquist_hz,)
                chosen, upper_attempts, upper_reason = _retry_upper(
                    chosen, ceilings, probe_floor_hz, nyquist_hz, evaluate,
                )

        upper_accepted = chosen.high_hz != maximum_frequency_hz
        lower_adjusted = chosen.low_hz != minimum_frequency_hz
        if lower_adjusted or upper_accepted:
            adjusted_channels.append(name)
        if lower_adjusted and not low_accepted:
            lower_reason = "dc_cleared_floor_for_upper_retry"
        updated[name] = chosen.analysis
        channel_bounds[name] = (chosen.low_hz, chosen.high_hz)
        any_triggered |= low_triggered or upper_triggered
        any_upper_triggered |= upper_triggered
        channel_reports[name] = {
            "triggered": low_triggered or upper_triggered,
            "low_triggered": low_triggered,
            "baseline_min_freq_hz": minimum_frequency_hz,
            "selected_min_freq_hz": chosen.low_hz,
            "baseline_max_freq_hz": maximum_frequency_hz,
            "selected_max_freq_hz": chosen.high_hz,
            "baseline_measured_frames": baseline.clean_measured + baseline.dc_measured,
            "baseline_measured_fraction": baseline.measured_fraction,
            "baseline_clean_measured_fraction": baseline.clean_fraction,
            "baseline_dc_measured_frames": baseline.dc_measured,
            "final_measured_frames": chosen.clean_measured + chosen.dc_measured,
            "final_measured_fraction": chosen.measured_fraction,
            "final_clean_measured_frames": chosen.clean_measured,
            "final_clean_measured_fraction": chosen.clean_fraction,
            "final_dc_measured_frames": chosen.dc_measured,
            "total_frames": baseline.total,
            "trigger_diagnostics": {
                "in_window_frames": count,
                "boundary_peaked_frames": lower_boundary,
                "boundary_peaked_fraction": lower_boundary / count if count else 0.0,
                "measured_frames": baseline.clean_measured + baseline.dc_measured,
                "total_frames": baseline.total,
                "measured_fraction": baseline.measured_fraction,
                "lower_clutter_fraction": dc_clutter_fraction,
                "upper_boundary_peaked_frames": post_lower.upper_boundary_frames,
                "upper_ceiling_touched": upper_touch,
            },
            "attempts": lower_attempts,
            "accepted": lower_adjusted or upper_accepted,
            "accepted_reason": lower_reason if lower_adjusted or not upper_accepted else upper_reason,
            "upper_triggered": upper_triggered,
            "upper_accepted": upper_accepted,
            "upper_attempts": upper_attempts,
            "upper_accepted_reason": upper_reason,
        }

    report: dict[str, object] = {
        "enabled": allow_low_retry or allow_upper_expand,
        "candidate_steps_hz": list(_LOW_FREQ_RETRY_STEPS_HZ),
        "upper_candidate_steps_hz": list(_HIGH_FREQ_RETRY_STEPS_HZ),
        "triggered": any_triggered,
        "upper_triggered": any_upper_triggered,
        "adjusted_channels": adjusted_channels,
        "channels": channel_reports,
    }
    if disabled_reason is not None:
        report["reason"] = disabled_reason
    return updated, channel_bounds, report

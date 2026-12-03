"""Shared automatic low-frequency band retry for Production entry points."""

from __future__ import annotations

import math
from collections.abc import Callable

import numpy as np

from dps_studio.core.quality import SignalState
from dps_studio.core.workflow.models import ChannelAnalysis


_LOW_FREQ_RETRY_STEPS_HZ = (0.20e9, 0.35e9, 0.50e9)


def measured_frame_counts(analysis: ChannelAnalysis) -> tuple[int, int, float]:
    states = analysis.signal_detection_result.signal_states
    total = len(states)
    measured = sum(state is SignalState.MEASURED for state in states)
    return measured, total, (measured / total if total else 0.0)


def _should_retry_low_freq_band(
    analysis: ChannelAnalysis,
    bound_min_hz: float,
) -> tuple[bool, dict[str, object]]:
    states = analysis.signal_detection_result.signal_states
    in_window = [
        idx for idx, state in enumerate(states) if state is not SignalState.OUTSIDE_ANALYSIS_WINDOW
    ]
    measured, total, measured_fraction = measured_frame_counts(analysis)
    if not in_window or measured_fraction >= 0.05:
        return False, {
            "in_window_frames": len(in_window),
            "boundary_peaked_frames": 0,
            "boundary_peaked_fraction": 0.0,
            "measured_fraction": measured_fraction,
        }
    freqs = analysis.stft_result.frequency_hz
    df_hz = float(freqs[1] - freqs[0]) if freqs.size > 1 else 0.0
    threshold_hz = bound_min_hz + 3.0 * df_hz + 1e-6
    boundary_count = 0
    working = analysis.working_frequency_hz
    for idx in in_window:
        val = float(working[idx])
        if (
            states[idx] is SignalState.PEAK_AT_BAND_BOUNDARY
            and math.isfinite(val)
            and val <= threshold_hz
        ):
            boundary_count += 1
    boundary_fraction = boundary_count / len(in_window)
    return boundary_fraction >= 0.50, {
        "in_window_frames": len(in_window),
        "boundary_peaked_frames": boundary_count,
        "boundary_peaked_fraction": boundary_fraction,
        "measured_frames": measured,
        "total_frames": total,
        "measured_fraction": measured_fraction,
    }


def run_auto_band_retry(
    *,
    analyses: dict[str, ChannelAnalysis],
    minimum_frequency_hz: float,
    maximum_frequency_hz: float,
    evaluate_channel: Callable[[str, float], ChannelAnalysis],
    disabled_reason: str | None = None,
) -> tuple[dict[str, ChannelAnalysis], dict[str, tuple[float, float]], dict[str, object]]:
    """Retry boundary-dominated channels on the same STFT at higher low cutoffs."""
    channel_bounds: dict[str, tuple[float, float]] = {
        name: (minimum_frequency_hz, maximum_frequency_hz) for name in analyses
    }
    if disabled_reason is not None:
        return analyses, channel_bounds, {
            "enabled": False,
            "reason": disabled_reason,
            "triggered": False,
            "channels": {
                name: {
                    "triggered": False,
                    "baseline_min_freq_hz": minimum_frequency_hz,
                    "selected_min_freq_hz": minimum_frequency_hz,
                    "baseline_measured_fraction": measured_frame_counts(analysis)[2],
                    "final_measured_fraction": measured_frame_counts(analysis)[2],
                    "attempts": [],
                    "accepted": False,
                }
                for name, analysis in analyses.items()
            },
        }

    updated = dict(analyses)
    channel_reports: dict[str, object] = {}
    any_triggered = False

    for name, baseline in analyses.items():
        base_measured, base_total, base_fraction = measured_frame_counts(baseline)
        trigger_ok, trigger_diag = _should_retry_low_freq_band(baseline, minimum_frequency_hz)
        if not trigger_ok:
            channel_reports[name] = {
                "triggered": False,
                "baseline_min_freq_hz": minimum_frequency_hz,
                "selected_min_freq_hz": minimum_frequency_hz,
                "baseline_measured_fraction": base_fraction,
                "final_measured_fraction": base_fraction,
                "trigger_diagnostics": trigger_diag,
                "attempts": [],
                "accepted": False,
            }
            continue

        any_triggered = True
        stft = baseline.stft_result
        attempts: list[dict[str, object]] = []
        chosen_analysis = baseline
        chosen_min_hz = minimum_frequency_hz
        accepted_reason = "kept_baseline"

        best_cand: tuple[float, float, ChannelAnalysis] | None = None
        for cand_min in _LOW_FREQ_RETRY_STEPS_HZ:
            if cand_min <= minimum_frequency_hz + 1e-6 or cand_min >= maximum_frequency_hz:
                continue
            bins_in_band = int(
                np.count_nonzero(
                    (stft.frequency_hz >= cand_min) & (stft.frequency_hz <= maximum_frequency_hz)
                )
            )
            if bins_in_band < 2:
                continue
            cand_analysis = evaluate_channel(name, cand_min)
            cand_measured, cand_total, cand_fraction = measured_frame_counts(cand_analysis)
            improvement = cand_fraction - base_fraction
            attempts.append(
                {
                    "min_freq_hz": cand_min,
                    "measured": cand_measured,
                    "total_frames": cand_total,
                    "measured_fraction": cand_fraction,
                    "improvement": improvement,
                }
            )
            if best_cand is None or cand_fraction > best_cand[0]:
                best_cand = (cand_fraction, cand_min, cand_analysis)
            if cand_fraction >= 0.15 and improvement >= 0.10:
                chosen_analysis = cand_analysis
                chosen_min_hz = cand_min
                accepted_reason = "first_ge_0.15_and_delta_ge_0.10"
                break
        else:
            if best_cand is not None and (best_cand[0] - base_fraction) >= 0.05:
                chosen_analysis = best_cand[2]
                chosen_min_hz = best_cand[1]
                accepted_reason = "best_delta_ge_0.05"
            else:
                accepted_reason = "insufficient_improvement"

        updated[name] = chosen_analysis
        channel_bounds[name] = (chosen_min_hz, maximum_frequency_hz)
        final_measured, _, final_fraction = measured_frame_counts(chosen_analysis)
        channel_reports[name] = {
            "triggered": True,
            "baseline_min_freq_hz": minimum_frequency_hz,
            "selected_min_freq_hz": chosen_min_hz,
            "baseline_measured_frames": base_measured,
            "baseline_measured_fraction": base_fraction,
            "final_measured_frames": final_measured,
            "final_measured_fraction": final_fraction,
            "trigger_diagnostics": trigger_diag,
            "attempts": attempts,
            "accepted": accepted_reason in {"first_ge_0.15_and_delta_ge_0.10", "best_delta_ge_0.05"},
            "accepted_reason": accepted_reason,
            "total_frames": base_total,
        }

    return updated, channel_bounds, {
        "enabled": True,
        "candidate_steps_hz": list(_LOW_FREQ_RETRY_STEPS_HZ),
        "triggered": any_triggered,
        "channels": channel_reports,
    }

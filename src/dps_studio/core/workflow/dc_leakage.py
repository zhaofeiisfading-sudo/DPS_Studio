"""Identify sustained ridge peaks explained by the windowed DC spectrum."""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray
from scipy.signal import get_window  # type: ignore[import-untyped]

from dps_studio.core.workflow.models import ChannelAnalysis


def dc_leakage_mask(
    analysis: ChannelAnalysis, in_window: NDArray[np.bool_],
) -> NDArray[np.bool_]:
    """Compare the observed and predicted complex coefficients around the ridge."""
    stft = analysis.stft_result
    leakage = np.zeros(stft.time_s.size, dtype=np.bool_)
    if stft.detrend_applied:
        return leakage

    bins = analysis.signal_detection_result.peak_bin_index
    frames = np.flatnonzero(in_window & (bins >= 0) & (bins < stft.frequency_hz.size))
    window = get_window(stft.window_name, stft.window_length_samples)
    response = np.fft.rfft(window, n=stft.nfft) / window.sum()
    neighbors = np.clip(bins[frames, None] + np.arange(-1, 2), 0, response.size - 1)
    observed = stft.spectrum[neighbors, frames[:, None]]
    predicted = stft.spectrum[0, frames, None] * response[neighbors]
    predicted_power = np.sum(np.abs(predicted) ** 2, axis=1)
    residual_power = np.sum(np.abs(observed - predicted) ** 2, axis=1)
    matching = leakage.copy()
    matching[frames] = (predicted_power > 0.0) & (residual_power <= predicted_power)

    # Mark every member of a matching run of at least three consecutive frames.
    sustained = matching[:-2] & matching[1:-1] & matching[2:]
    leakage[:-2] |= sustained
    leakage[1:-1] |= sustained
    leakage[2:] |= sustained
    return leakage

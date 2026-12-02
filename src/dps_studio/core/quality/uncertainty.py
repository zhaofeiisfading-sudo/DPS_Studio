"""Dolan (2010) dynamic PDV velocity uncertainty estimation with zero GUI dependency."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np
from numpy.typing import NDArray

from dps_studio.core.physics.models import VelocityCorrectionConfig, WindowMaterial
from dps_studio.core.quality.models import SignalState

if TYPE_CHECKING:
    from dps_studio.core.workflow.models import ChannelAnalysis


FloatArray = NDArray[np.float64]

_WINDOW_DURATION_SCALES: dict[str, float] = {
    "boxcar": 1.0,
    "rect": 1.0,
    "rectangular": 1.0,
    "hann": 0.34 / 0.58,
    "hanning": 0.34 / 0.58,
    "hamming": 0.37 / 0.58,
    "blackman": 0.30 / 0.58,
    "blackman_harris": 0.26 / 0.58,
    "blackmanharris": 0.26 / 0.58,
    "blackman-harris": 0.26 / 0.58,
}
_DEFAULT_WINDOW_SCALE = 0.34 / 0.58
_MIN_LIF_ANGLE_VELOCITY_M_S = 1.0


@dataclass(frozen=True, slots=True, eq=False)
class DolanUncertaintyResult:
    """Per-frame 1-sigma dynamic PDV velocity uncertainty estimates in m/s."""

    formal_apparent_uncertainty_m_s: FloatArray
    formal_corrected_uncertainty_m_s: FloatArray
    working_corrected_uncertainty_m_s: FloatArray
    effective_window_duration_s: float
    window_scale_factor: float
    median_formal_uncertainty_m_s: float | None
    p95_formal_uncertainty_m_s: float | None


def window_effective_duration_scale(window_name: str) -> float:
    """Return Dolan (2010) effective window duration ratio r_win."""
    normalized = window_name.strip().lower().replace(" ", "_")
    return _WINDOW_DURATION_SCALES.get(normalized, _DEFAULT_WINDOW_SCALE)


def estimate_dolan_velocity_uncertainty(analysis: ChannelAnalysis) -> DolanUncertaintyResult:
    """Estimate pointwise 1-sigma velocity uncertainty per Dolan (2010), RSI 81, 053905.

    Propagates Cramér–Rao-type spectral beat-frequency uncertainty through line-of-sight
    cosine projection and Rigg et al. (2014) LiF Eq. (16) sensitivity where active.
    """
    stft = analysis.stft_result
    window_duration_s = float(stft.window_length_samples) / float(stft.sample_rate_hz)
    scale = window_effective_duration_scale(stft.window_name)
    tau_eff = max(scale * window_duration_s, 1.0e-15)

    detection = analysis.signal_detection_result
    db = np.asarray(detection.peak_to_background_db, dtype=np.float64)
    wavelength_m = float(analysis.velocity_correction_result.vacuum_wavelength_m)
    correction_cfg = analysis.velocity_correction_result.config

    finite_db = np.isfinite(db)
    sigma_f_hz = np.full(db.shape, np.nan, dtype=np.float64)
    if np.any(finite_db):
        clipped_db = np.clip(db[finite_db], -60.0, 120.0)
        snr_spec = np.maximum(np.power(10.0, clipped_db / 10.0), 1.0)
        sigma_f_hz[finite_db] = math.sqrt(3.0) / (
            math.pi * tau_eff * np.sqrt(2.0 * snr_spec)
        )

    sigma_v_app = 0.5 * wavelength_m * sigma_f_hz

    states = detection.signal_states
    formal_mask = np.fromiter(
        (state is SignalState.MEASURED for state in states),
        dtype=np.bool_,
        count=len(states),
    ) & np.isfinite(analysis.corrected_velocity_m_s) & finite_db

    formal_apparent = np.where(formal_mask, sigma_v_app, np.nan).astype(np.float64)
    formal_corrected = _propagate_velocity_uncertainty(
        formal_apparent,
        angle_corrected_velocity_m_s=analysis.angle_corrected_apparent_velocity_m_s,
        config=correction_cfg,
    )

    working_mask = np.isfinite(analysis.continuous_corrected_velocity_m_s) & finite_db
    working_apparent = np.where(working_mask, sigma_v_app, np.nan).astype(np.float64)
    working_corrected = _propagate_velocity_uncertainty(
        working_apparent,
        angle_corrected_velocity_m_s=analysis.continuous_angle_corrected_apparent_velocity_m_s,
        config=correction_cfg,
    )

    valid_formal = formal_corrected[np.isfinite(formal_corrected)]
    median_unc = float(np.median(valid_formal)) if valid_formal.size else None
    p95_unc = float(np.percentile(valid_formal, 95.0)) if valid_formal.size else None

    for arr in (formal_apparent, formal_corrected, working_corrected):
        arr.setflags(write=False)

    return DolanUncertaintyResult(
        formal_apparent_uncertainty_m_s=formal_apparent,
        formal_corrected_uncertainty_m_s=formal_corrected,
        working_corrected_uncertainty_m_s=working_corrected,
        effective_window_duration_s=tau_eff,
        window_scale_factor=scale,
        median_formal_uncertainty_m_s=median_unc,
        p95_formal_uncertainty_m_s=p95_unc,
    )


def _propagate_velocity_uncertainty(
    apparent_sigma_m_s: FloatArray,
    *,
    angle_corrected_velocity_m_s: FloatArray,
    config: VelocityCorrectionConfig,
) -> FloatArray:
    cos_theta = math.cos(float(config.measurement_angle_rad))
    sigma_angle = apparent_sigma_m_s / cos_theta
    if config.window_material is WindowMaterial.NONE:
        return np.asarray(sigma_angle, dtype=np.float64)

    model = config.lif_model
    out = np.full(sigma_angle.shape, np.nan, dtype=np.float64)
    finite = np.isfinite(sigma_angle) & np.isfinite(angle_corrected_velocity_m_s)
    if np.any(finite):
        v_km_s = np.maximum(angle_corrected_velocity_m_s[finite], _MIN_LIF_ANGLE_VELOCITY_M_S) / 1000.0
        deriv = abs(model.b1 * model.b2) * np.power(v_km_s, model.b2 - 1.0)
        out[finite] = sigma_angle[finite] * deriv
    return out

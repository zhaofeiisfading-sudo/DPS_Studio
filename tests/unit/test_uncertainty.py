from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import numpy as np

from dps_studio.core.models import SignalRecord
from dps_studio.core.physics import LIF_RIGG_2014_1550NM, VelocityCorrectionConfig, WindowMaterial
from dps_studio.core.quality import SignalState, estimate_dolan_velocity_uncertainty
from dps_studio.core.workflow import WorkflowConfiguration, analyze_profile, load_workflow_config

ROOT = Path(__file__).resolve().parents[2]


def _default_cfg() -> WorkflowConfiguration:
    return load_workflow_config(
        ROOT / "configs/pdv_studio_defaults.toml",
        repository_root=ROOT,
    )


def _run_synthetic(
    *,
    amplitude: float = 1.0,
    noise_std: float = 0.05,
    window_length_samples: int = 256,
    window_name: str = "hann",
    angle_rad: float = 0.0,
    window_material: WindowMaterial = WindowMaterial.NONE,
):
    rng = np.random.default_rng(12345)
    fs = 20.0e9
    n = 4096
    time_s = np.arange(n, dtype=np.float64) / fs
    freq = 2.0e9
    voltage = amplitude * np.sin(2.0 * np.pi * freq * time_s) + rng.normal(0.0, noise_std, size=n)
    record = SignalRecord(time_s, voltage)
    cfg = _default_cfg()
    profile = replace(
        cfg.analysis.default_profile,
        window_name=window_name,
        window_length_samples=window_length_samples,
        overlap_samples=window_length_samples // 2,
        hop_samples=window_length_samples - (window_length_samples // 2),
        nfft=max(1024, window_length_samples * 2),
    )
    corr = VelocityCorrectionConfig(
        window_material=window_material,
        measurement_angle_rad=angle_rad,
        lif_model=LIF_RIGG_2014_1550NM,
    )
    return analyze_profile(
        {"pdv_channel_1": record},
        profile=profile,
        analysis_start_time_s=float(time_s[0]),
        analysis_end_time_s=float(time_s[-1]),
        vacuum_wavelength_m=cfg.analysis.vacuum_wavelength_m,
        detection_config=cfg.quality.signal_detection,
        event_candidate_config=cfg.event_candidate,
        automatic_ridge_selection_config=cfg.automatic_ridge_selection,
        velocity_correction_config=corr,
        background_guard_window_scale=cfg.quality.background_guard_window_scale,
        minimum_background_bin_count=cfg.quality.minimum_background_bin_count,
    )["pdv_channel_1"]


def test_dolan_uncertainty_scales_with_snr_window_and_angle() -> None:
    low_noise = _run_synthetic(amplitude=2.0, noise_std=0.02, window_length_samples=256)
    high_noise = _run_synthetic(amplitude=0.5, noise_std=0.10, window_length_samples=256)
    unc_low = estimate_dolan_velocity_uncertainty(low_noise)
    unc_high = estimate_dolan_velocity_uncertainty(high_noise)
    assert unc_low.median_formal_uncertainty_m_s is not None
    assert unc_high.median_formal_uncertainty_m_s is not None
    assert unc_high.median_formal_uncertainty_m_s > unc_low.median_formal_uncertainty_m_s

    longer = _run_synthetic(amplitude=2.0, noise_std=0.02, window_length_samples=512)
    unc_longer = estimate_dolan_velocity_uncertainty(longer)
    assert unc_longer.effective_window_duration_s > unc_low.effective_window_duration_s
    assert unc_longer.median_formal_uncertainty_m_s is not None
    assert unc_longer.median_formal_uncertainty_m_s < unc_low.median_formal_uncertainty_m_s

    box = _run_synthetic(amplitude=2.0, noise_std=0.02, window_name="boxcar")
    unc_box = estimate_dolan_velocity_uncertainty(box)
    assert unc_box.window_scale_factor == 1.0
    assert unc_low.window_scale_factor < 1.0

    tilted = _run_synthetic(amplitude=2.0, noise_std=0.02, angle_rad=0.5)
    unc_tilted = estimate_dolan_velocity_uncertainty(tilted)
    assert unc_tilted.median_formal_uncertainty_m_s is not None
    assert unc_tilted.median_formal_uncertainty_m_s > unc_low.median_formal_uncertainty_m_s


def test_dolan_uncertainty_propagates_lif_and_preserves_measured_mask() -> None:
    lif_analysis = _run_synthetic(
        amplitude=2.0,
        noise_std=0.02,
        window_material=WindowMaterial.LIF,
    )
    unc = estimate_dolan_velocity_uncertainty(lif_analysis)
    states = lif_analysis.signal_detection_result.signal_states
    measured_mask = np.asarray([s is SignalState.MEASURED for s in states], dtype=bool)
    assert np.array_equal(np.isfinite(unc.formal_corrected_uncertainty_m_s), measured_mask)
    assert np.all(np.isfinite(unc.working_corrected_uncertainty_m_s))
    assert unc.p95_formal_uncertainty_m_s is not None
    assert unc.median_formal_uncertainty_m_s is not None
    assert unc.p95_formal_uncertainty_m_s >= unc.median_formal_uncertainty_m_s

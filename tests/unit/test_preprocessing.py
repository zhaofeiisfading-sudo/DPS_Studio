from __future__ import annotations

import numpy as np
import pytest
from scipy.signal import medfilt

from dps_studio.core.models import SignalRecord
from dps_studio.core.preprocessing import (
    PreprocessFilterType,
    SignalPreprocessingConfig,
    preprocess_records,
    preprocess_signal_record,
    preprocessing_metadata,
)


def _synthetic_record(*, fs: float = 20.0e9, n: int = 8192) -> SignalRecord:
    time_s = np.arange(n, dtype=np.float64) / fs
    dc = 0.75
    low_drift = 1.2 * np.sin(2.0 * np.pi * 20.0e6 * time_s)
    carrier = 0.9 * np.sin(2.0 * np.pi * 1.5e9 * time_s + 0.4)
    high_noise = 0.8 * np.sin(2.0 * np.pi * 8.0e9 * time_s)
    return SignalRecord(time_s, dc + low_drift + carrier + high_noise)


def test_inactive_preprocessing_returns_exact_record_identity() -> None:
    record = _synthetic_record()
    cfg = SignalPreprocessingConfig()
    assert not cfg.is_active
    assert preprocess_signal_record(record, cfg) is record
    assert preprocess_records({"pdv_channel_1": record}, cfg)["pdv_channel_1"] is record


def test_demean_and_median_spike_removal() -> None:
    fs = 10.0e9
    n = 2048
    time_s = np.arange(n, dtype=np.float64) / fs
    clean = np.sin(2.0 * np.pi * 0.2e9 * time_s)
    spiked = clean.copy() + 2.5
    spiked[500] = 500.0
    record = SignalRecord(time_s, spiked)

    filtered = preprocess_signal_record(
        record,
        SignalPreprocessingConfig(
            filter_type=PreprocessFilterType.DEMEAN,
            median_kernel_samples=3,
        ),
    )
    assert filtered is not record
    np.testing.assert_array_equal(filtered.voltage_v, medfilt(spiked - np.mean(spiked), 3))
    assert float(filtered.voltage_v[500]) < 2.0
    meta = filtered.metadata["preprocessing"]
    assert isinstance(meta, dict) and meta["active"] is True
    assert meta["demean"] is False and meta["demean_applied"] is True


@pytest.mark.parametrize(("filter_type", "cutoffs"), [
    (PreprocessFilterType.NONE, {}),
    (PreprocessFilterType.HIGHPASS, {"low_cutoff_hz": 200e6}),
    (PreprocessFilterType.LOWPASS, {"high_cutoff_hz": 4e9}),
    (PreprocessFilterType.BANDPASS, {"low_cutoff_hz": 200e6, "high_cutoff_hz": 4e9}),
    (PreprocessFilterType.REMOVE_SINUSOID, {}),
])
def test_demean_precedes_median_and_combines_with_each_filter(filter_type, cutoffs) -> None:
    record = _synthetic_record()
    original = record.voltage_v.copy()
    demeaned = SignalRecord(record.time_s, original - np.mean(original))
    filter_options = {"filter_type": filter_type, **cutoffs}
    if filter_type is not PreprocessFilterType.NONE:
        filter_options["median_kernel_samples"] = 3
    config = SignalPreprocessingConfig(demean=True, **filter_options)
    filtered = preprocess_signal_record(record, config)
    expected = preprocess_signal_record(demeaned, SignalPreprocessingConfig(**filter_options))
    np.testing.assert_array_equal(filtered.voltage_v, expected.voltage_v)
    np.testing.assert_array_equal(record.voltage_v, original)
    assert config.is_active
    assert filtered.metadata["preprocessing"] == preprocessing_metadata(config)
    assert preprocessing_metadata(config)["demean"] is True
    assert preprocessing_metadata(config)["demean_applied"] is True


def test_butterworth_highpass_lowpass_bandpass_zero_phase() -> None:
    fs = 20.0e9
    n = 8192
    time_s = np.arange(n, dtype=np.float64) / fs
    low = np.sin(2.0 * np.pi * 20.0e6 * time_s)
    mid = np.sin(2.0 * np.pi * 1.5e9 * time_s)
    high = np.sin(2.0 * np.pi * 7.5e9 * time_s)
    record = SignalRecord(time_s, low + mid + high)

    interior = slice(1000, n - 1000)

    hp = preprocess_signal_record(
        record,
        SignalPreprocessingConfig(PreprocessFilterType.HIGHPASS, 4, low_cutoff_hz=200.0e6),
    )
    assert np.std(hp.voltage_v[interior] - (mid[interior] + high[interior])) < 0.05

    lp = preprocess_signal_record(
        record,
        SignalPreprocessingConfig(PreprocessFilterType.LOWPASS, 4, high_cutoff_hz=4.0e9),
    )
    assert np.std(lp.voltage_v[interior] - (low[interior] + mid[interior])) < 0.05

    bp = preprocess_signal_record(
        record,
        SignalPreprocessingConfig(
            PreprocessFilterType.BANDPASS,
            4,
            low_cutoff_hz=300.0e6,
            high_cutoff_hz=4.0e9,
        ),
    )
    # Zero-phase correlation with mid-band carrier remains near +1
    corr = float(np.corrcoef(bp.voltage_v[interior], mid[interior])[0, 1])
    assert corr > 0.998


def test_remove_sinusoid_subtracts_static_carrier_preserves_chirp() -> None:
    fs = 20.0e9
    n = 8192
    time_s = np.arange(n, dtype=np.float64) / fs
    static_tone = 1.5 * np.sin(2.0 * np.pi * 0.2503e9 * time_s + 0.8) + 0.4
    chirp = np.where(time_s > 200e-9, 0.6 * np.sin(2.0 * np.pi * 2.2e9 * time_s), 0.0)
    record = SignalRecord(time_s, static_tone + chirp)

    cleaned = preprocess_signal_record(
        record,
        SignalPreprocessingConfig(PreprocessFilterType.REMOVE_SINUSOID),
    )
    # Pre-event residual after static sinusoid removal should collapse near zero
    pre_rms = float(np.sqrt(np.mean(cleaned.voltage_v[:3500] ** 2)))
    assert pre_rms < 0.02
    # Post-event chirp remains strong
    assert float(np.std(cleaned.voltage_v[4500:])) > 0.35


def test_preprocessing_config_validation_and_nyquist_guard() -> None:
    with pytest.raises(ValueError):
        SignalPreprocessingConfig(PreprocessFilterType.HIGHPASS, low_cutoff_hz=None)
    with pytest.raises(ValueError):
        SignalPreprocessingConfig(PreprocessFilterType.BANDPASS, low_cutoff_hz=5e8, high_cutoff_hz=1e8)
    with pytest.raises(ValueError):
        SignalPreprocessingConfig(median_kernel_samples=4)
    with pytest.raises(TypeError, match="demean must be a bool"):
        SignalPreprocessingConfig(demean=1)

    record = _synthetic_record(fs=10.0e9, n=2048)  # Nyquist = 5 GHz
    with pytest.raises(ValueError, match="Nyquist"):
        preprocess_signal_record(
            record,
            SignalPreprocessingConfig(PreprocessFilterType.LOWPASS, high_cutoff_hz=6.0e9),
        )
    meta = preprocessing_metadata(SignalPreprocessingConfig())
    assert meta["active"] is False
    assert meta["demean"] is False and meta["demean_applied"] is False

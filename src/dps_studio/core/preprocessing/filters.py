"""Opt-in time-domain signal preprocessing filters with zero GUI dependency."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum

import numpy as np
from numpy.typing import NDArray
from scipy import signal as scipy_signal  # type: ignore[import-untyped]

from dps_studio.core.models import SignalRecord


FloatArray = NDArray[np.float64]


class PreprocessFilterType(str, Enum):
    """Supported opt-in time-domain waveform preprocessing operations."""

    NONE = "none"
    DEMEAN = "demean"
    HIGHPASS = "highpass"
    LOWPASS = "lowpass"
    BANDPASS = "bandpass"
    REMOVE_SINUSOID = "remove_sinusoid"


@dataclass(frozen=True, slots=True)
class SignalPreprocessingConfig:
    """Validated settings for time-domain waveform preprocessing."""

    filter_type: PreprocessFilterType = PreprocessFilterType.NONE
    filter_order: int = 4
    low_cutoff_hz: float | None = None
    high_cutoff_hz: float | None = None
    median_kernel_samples: int = 1
    demean: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.filter_type, PreprocessFilterType):
            raise TypeError("filter_type must be a PreprocessFilterType value.")
        if not isinstance(self.demean, bool):
            raise TypeError("demean must be a bool.")
        order = _require_int(self.filter_order, field_name="filter_order")
        if not (1 <= order <= 12):
            raise ValueError("filter_order must be between 1 and 12.")
        object.__setattr__(self, "filter_order", order)

        median_kernel = _require_int(
            self.median_kernel_samples,
            field_name="median_kernel_samples",
        )
        if median_kernel < 1 or median_kernel > 51 or (median_kernel > 1 and median_kernel % 2 == 0):
            raise ValueError(
                "median_kernel_samples must be 1 (disabled) or an odd integer in [3, 51]."
            )
        object.__setattr__(self, "median_kernel_samples", median_kernel)

        low = _optional_positive_finite(self.low_cutoff_hz, field_name="low_cutoff_hz")
        high = _optional_positive_finite(self.high_cutoff_hz, field_name="high_cutoff_hz")
        object.__setattr__(self, "low_cutoff_hz", low)
        object.__setattr__(self, "high_cutoff_hz", high)

        if self.filter_type is PreprocessFilterType.HIGHPASS and low is None:
            raise ValueError("High-pass preprocessing requires a positive low_cutoff_hz.")
        if self.filter_type is PreprocessFilterType.LOWPASS and high is None:
            raise ValueError("Low-pass preprocessing requires a positive high_cutoff_hz.")
        if self.filter_type is PreprocessFilterType.BANDPASS:
            if low is None or high is None or low >= high:
                raise ValueError(
                    "Band-pass preprocessing requires 0 < low_cutoff_hz < high_cutoff_hz."
                )
        if (
            self.filter_type is PreprocessFilterType.REMOVE_SINUSOID
            and low is not None
            and high is not None
            and low >= high
        ):
            raise ValueError(
                "remove_sinusoid frequency bounds must satisfy low_cutoff_hz < high_cutoff_hz."
            )

    @property
    def demean_applied(self) -> bool:
        """Resolve independent demeaning and the legacy filter selection."""
        return self.demean or self.filter_type is PreprocessFilterType.DEMEAN

    @property
    def is_active(self) -> bool:
        """Return whether any modification would be applied to raw waveforms."""
        return (
            self.demean or self.filter_type is not PreprocessFilterType.NONE
            or self.median_kernel_samples > 1
        )


def preprocessing_metadata(config: SignalPreprocessingConfig) -> dict[str, object]:
    """Return JSON-serializable audit metadata describing preprocessing."""
    if not isinstance(config, SignalPreprocessingConfig):
        raise TypeError("config must be a SignalPreprocessingConfig.")
    return {
        "active": config.is_active,
        "filter_type": config.filter_type.value,
        "filter_order": config.filter_order,
        "low_cutoff_hz": config.low_cutoff_hz,
        "high_cutoff_hz": config.high_cutoff_hz,
        "median_kernel_samples": config.median_kernel_samples,
        "demean": config.demean,
        "demean_applied": config.demean_applied,
    }


def preprocess_signal_record(
    record: SignalRecord,
    config: SignalPreprocessingConfig,
) -> SignalRecord:
    """Apply validated opt-in time-domain preprocessing to one signal record."""
    if not isinstance(record, SignalRecord):
        raise TypeError("record must be a SignalRecord.")
    if not isinstance(config, SignalPreprocessingConfig):
        raise TypeError("config must be a SignalPreprocessingConfig.")
    if not config.is_active:
        return record

    voltage = np.array(record.voltage_v, dtype=np.float64, copy=True)
    if config.demean_applied:
        voltage -= float(np.mean(voltage))
    if config.median_kernel_samples > 1:
        if voltage.size < config.median_kernel_samples:
            raise ValueError(
                f"Signal length ({voltage.size}) is shorter than median_kernel_samples "
                f"({config.median_kernel_samples})."
            )
        voltage = np.asarray(
            scipy_signal.medfilt(voltage, kernel_size=config.median_kernel_samples),
            dtype=np.float64,
        )

    if config.filter_type in {
        PreprocessFilterType.HIGHPASS,
        PreprocessFilterType.LOWPASS,
        PreprocessFilterType.BANDPASS,
    }:
        voltage = _apply_butterworth_zero_phase(
            voltage,
            sample_rate_hz=record.sample_rate_hz,
            nyquist_hz=record.nyquist_frequency_hz,
            config=config,
        )
    elif config.filter_type is PreprocessFilterType.REMOVE_SINUSOID:
        voltage = _remove_dominant_sinusoid(
            record.time_s,
            voltage,
            sample_interval_s=record.representative_sample_interval_s,
            low_hz=config.low_cutoff_hz,
            high_hz=config.high_cutoff_hz,
        )

    metadata = dict(record.metadata)
    metadata["preprocessing"] = preprocessing_metadata(config)
    return SignalRecord(
        record.time_s,
        voltage,
        source_path=record.source_path,
        metadata=metadata,
        uniformity_relative_tolerance=record.uniformity_relative_tolerance,
    )


def preprocess_records(
    records: Mapping[str, SignalRecord],
    config: SignalPreprocessingConfig,
) -> dict[str, SignalRecord]:
    """Apply preprocessing uniformly across a channel mapping."""
    if not isinstance(config, SignalPreprocessingConfig):
        raise TypeError("config must be a SignalPreprocessingConfig.")
    if not config.is_active:
        return dict(records)
    return {
        name: preprocess_signal_record(record, config)
        for name, record in records.items()
    }


def _apply_butterworth_zero_phase(
    voltage: FloatArray,
    *,
    sample_rate_hz: float,
    nyquist_hz: float,
    config: SignalPreprocessingConfig,
) -> FloatArray:
    low = config.low_cutoff_hz
    high = config.high_cutoff_hz
    if config.filter_type is PreprocessFilterType.HIGHPASS:
        assert low is not None
        if low >= nyquist_hz:
            raise ValueError(
                f"low_cutoff_hz ({low:.6g} Hz) must be below Nyquist ({nyquist_hz:.6g} Hz)."
            )
        wn: float | tuple[float, float] = low
        btype = "highpass"
    elif config.filter_type is PreprocessFilterType.LOWPASS:
        assert high is not None
        if high >= nyquist_hz:
            raise ValueError(
                f"high_cutoff_hz ({high:.6g} Hz) must be below Nyquist ({nyquist_hz:.6g} Hz)."
            )
        wn = high
        btype = "lowpass"
    else:
        assert low is not None and high is not None
        if high >= nyquist_hz:
            raise ValueError(
                f"high_cutoff_hz ({high:.6g} Hz) must be below Nyquist ({nyquist_hz:.6g} Hz)."
            )
        wn = (low, high)
        btype = "bandpass"

    sos = np.asarray(
        scipy_signal.butter(
            config.filter_order,
            wn,
            btype=btype,
            fs=sample_rate_hz,
            output="sos",
        ),
        dtype=np.float64,
    )
    min_samples = 3 * (2 * int(sos.shape[0]) + 1)
    if voltage.size <= min_samples:
        raise ValueError(
            f"Signal has {voltage.size} samples; zero-phase order-{config.filter_order} "
            f"{btype} filtering requires more than {min_samples} samples."
        )
    return np.asarray(scipy_signal.sosfiltfilt(sos, voltage), dtype=np.float64)


def _remove_dominant_sinusoid(
    time_s: FloatArray,
    voltage: FloatArray,
    *,
    sample_interval_s: float,
    low_hz: float | None,
    high_hz: float | None,
) -> FloatArray:
    n = int(voltage.size)
    if n < 8:
        raise ValueError("remove_sinusoid requires at least 8 signal samples.")

    centered = voltage - float(np.mean(voltage))
    freqs = np.fft.rfftfreq(n, d=sample_interval_s)
    spectrum = np.abs(np.fft.rfft(centered))

    mask = np.ones(freqs.shape, dtype=np.bool_)
    mask[0] = False  # Exclude DC bin from tonal search; DC is fit explicitly below.
    if low_hz is not None:
        mask &= freqs >= low_hz
    if high_hz is not None:
        mask &= freqs <= high_hz
    candidate_indices = np.flatnonzero(mask)
    if candidate_indices.size == 0:
        raise ValueError("No FFT bins fall inside the specified remove_sinusoid band.")

    peak_local = int(np.argmax(spectrum[candidate_indices]))
    peak_idx = int(candidate_indices[peak_local])
    df_hz = float(freqs[1] - freqs[0]) if freqs.size > 1 else 0.0
    f0 = float(freqs[peak_idx])
    if 1 <= peak_idx - 1 and peak_idx + 1 < freqs.size and df_hz > 0.0:
        left = float(spectrum[peak_idx - 1])
        mid = float(spectrum[peak_idx])
        right = float(spectrum[peak_idx + 1])
        denom = left - 2.0 * mid + right
        if denom < 0.0 and min(left, mid, right) > 0.0:
            log_l, log_m, log_r = math.log(left), math.log(mid), math.log(right)
            log_denom = log_l - 2.0 * log_m + log_r
            if log_denom < 0.0:
                offset = max(-0.5, min(0.5, 0.5 * (log_l - log_r) / log_denom))
                f0 = f0 + offset * df_hz

    search_low = max(float(freqs[1]), low_hz if low_hz is not None else float(freqs[1]))
    search_high = min(float(freqs[-1]), high_hz if high_hz is not None else float(freqs[-1]))
    span_low = max(search_low, f0 - 1.5 * df_hz)
    span_high = min(search_high, f0 + 1.5 * df_hz)
    t_rel = np.asarray(time_s - time_s[0], dtype=np.float64)

    def _fit_residual_norm2(freq_hz: float) -> tuple[float, FloatArray]:
        omega_t = 2.0 * math.pi * freq_hz * t_rel
        design = np.column_stack((np.cos(omega_t), np.sin(omega_t), np.ones_like(t_rel)))
        beta, _, _, _ = np.linalg.lstsq(design, voltage, rcond=None)
        model = design @ beta
        diff = voltage - model
        return float(np.dot(diff, diff)), model

    if span_high > span_low:
        phi = (math.sqrt(5.0) - 1.0) / 2.0
        a, b = span_low, span_high
        c = b - phi * (b - a)
        d = a + phi * (b - a)
        fc, _ = _fit_residual_norm2(c)
        fd, _ = _fit_residual_norm2(d)
        for _ in range(24):
            if fc < fd:
                b, d, fd = d, c, fc
                c = b - phi * (b - a)
                fc, _ = _fit_residual_norm2(c)
            else:
                a, c, fc = c, d, fd
                d = a + phi * (b - a)
                fd, _ = _fit_residual_norm2(d)
        f_opt = 0.5 * (a + b)
    else:
        f_opt = max(search_low, min(search_high, f0))

    _, baseline = _fit_residual_norm2(f_opt)
    return np.asarray(voltage - baseline, dtype=np.float64)


def _require_int(value: object, *, field_name: str) -> int:
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
        raise TypeError(f"{field_name} must be an integer.")
    return int(value)


def _optional_positive_finite(value: float | None, *, field_name: str) -> float | None:
    if value is None:
        return None
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, float, np.integer, np.floating)):
        raise TypeError(f"{field_name} must be a finite positive number or None.")
    converted = float(value)
    if not math.isfinite(converted) or converted <= 0.0:
        raise ValueError(f"{field_name} must be finite and strictly positive.")
    return converted

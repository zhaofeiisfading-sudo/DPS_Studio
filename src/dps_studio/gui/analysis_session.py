"""In-memory GUI session state for formal automatic analysis."""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from enum import Enum
from pathlib import Path
from types import MappingProxyType

import numpy as np

from dps_studio.core.analysis_profiles import (
    AnalysisParameterOverrides,
    AnalysisProfile,
    AnalysisRunParameters,
    build_analysis_run_parameters,
)
from dps_studio.core.event_candidates import EventCandidateConfig
from dps_studio.core.export import ExportTimeOrigin
from dps_studio.core.models import SignalRecord
from dps_studio.core.physics import VelocityCorrectionConfig
from dps_studio.core.preprocessing import (
    SignalPreprocessingConfig,
    preprocess_records,
)
from dps_studio.core.quality import SignalDetectionConfig
from dps_studio.core.ridge import (
    AutomaticRidgeExtractionMode,
    AutomaticRidgeSelectionConfig,
    ManualFrequencyRegion,
    RidgeCorridorConstraint,
    RidgeSearchConstraint,
)
from dps_studio.core.time_frequency import STFTResult
from dps_studio.core.workflow import (
    ChannelAnalysis,
    WorkflowConfiguration,
    configure_channel_display_velocity,
    configure_channel_event_reference,
    configure_channel_velocity_correction,
)


@dataclass(frozen=True, slots=True)
class AnalysisRange:
    """A confirmed non-destructive time range in SI seconds."""

    start_time_s: float
    end_time_s: float

    def __post_init__(self) -> None:
        if not math.isfinite(self.start_time_s) or not math.isfinite(self.end_time_s):
            raise ValueError("Analysis range endpoints must be finite seconds.")
        if self.start_time_s >= self.end_time_s:
            raise ValueError("start_time_s must be smaller than end_time_s.")


@dataclass(frozen=True, slots=True)
class RidgeSearchRegion:
    """One global rectangular ridge constraint stored in physical SI units."""

    time_start_s: float
    time_end_s: float
    frequency_min_hz: float
    frequency_max_hz: float

    def __post_init__(self) -> None:
        values = (
            self.time_start_s,
            self.time_end_s,
            self.frequency_min_hz,
            self.frequency_max_hz,
        )
        if not all(math.isfinite(value) for value in values):
            raise ValueError("Ridge search region coordinates must be finite SI values.")
        if self.time_start_s >= self.time_end_s:
            raise ValueError("time_start_s must be smaller than time_end_s.")
        if self.frequency_min_hz < 0.0:
            raise ValueError("frequency_min_hz must be non-negative.")
        if self.frequency_min_hz >= self.frequency_max_hz:
            raise ValueError("frequency_min_hz must be smaller than frequency_max_hz.")


class RidgeExtractionMode(str, Enum):
    """The explicit GUI-selected source for the ridge workspace."""

    AUTOMATIC = "automatic"
    GUIDED = "guided"


class EventTimeSource(str, Enum):
    """User-selected source for the resolved event-time workflow."""

    UNSET = "unset"
    AUTOMATIC = "automatic"
    MANUAL = "manual"


@dataclass(frozen=True, slots=True)
class AnalysisRunConfiguration:
    """Exact public-workflow arguments selected for the next GUI run."""

    parameters: AnalysisRunParameters
    detection_config: SignalDetectionConfig
    event_candidate_config: EventCandidateConfig
    automatic_ridge_selection_config: AutomaticRidgeSelectionConfig
    velocity_correction_config: VelocityCorrectionConfig
    background_guard_window_scale: float
    minimum_background_bin_count: int
    event_reference_time_s: float | None
    enable_pre_event_display: bool
    pre_event_display_velocity_m_s: float
    relative_db_floor: float
    source_path: Path
    preprocessing_config: SignalPreprocessingConfig = field(
        default_factory=SignalPreprocessingConfig
    )
    stft_detrend: bool = False

    @property
    def base_profile(self) -> AnalysisProfile:
        """Return the immutable preset on which this run is based."""
        return self.parameters.base_profile

    @property
    def profile(self) -> AnalysisProfile | None:
        """Return the exact preset only when no custom overrides are active."""
        return None if self.parameters.is_custom else self.parameters.base_profile

    @property
    def preset_name(self) -> str:
        """Return the immutable base preset name for provenance."""
        return self.parameters.preset_name

    @property
    def custom_status(self) -> bool:
        """Return whether the current run has explicit per-session overrides."""
        return self.parameters.is_custom

    @property
    def custom_overrides(self) -> Mapping[str, int | float | str]:
        """Return immutable explicit override values."""
        return self.parameters.custom_overrides

    @property
    def final_run_configuration(self) -> AnalysisRunParameters:
        """Return the validated values captured by the next request."""
        return self.parameters

    @property
    def vacuum_wavelength_m(self) -> float:
        """Return the validated per-run wavelength in SI metres."""
        return self.parameters.vacuum_wavelength_m

    @property
    def manual_event_reference_time_s(self) -> float | None:
        """Compatibility alias used only when calling the current core API."""
        return self.event_reference_time_s


def _empty_records() -> Mapping[str, SignalRecord]:
    return MappingProxyType({})


def _empty_analyses() -> Mapping[str, ChannelAnalysis]:
    return MappingProxyType({})


def _empty_constraints() -> Mapping[str, RidgeSearchConstraint]:
    return MappingProxyType({})


def _empty_stft_results() -> Mapping[str, STFTResult]:
    return MappingProxyType({})


@dataclass(slots=True)
class AnalysisSession:
    """Own the current source, configuration, results, and generation id."""

    source_path: Path | None = None
    raw_records: Mapping[str, SignalRecord] = field(default_factory=_empty_records)
    records: Mapping[str, SignalRecord] = field(default_factory=_empty_records)
    analysis_range: AnalysisRange | None = None
    workflow_configuration: WorkflowConfiguration | None = None
    run_configuration: AnalysisRunConfiguration | None = None
    stft_results: Mapping[str, STFTResult] = field(
        default_factory=_empty_stft_results
    )
    ridge_search_region: RidgeSearchRegion | None = None
    channel_analyses: Mapping[str, ChannelAnalysis] = field(
        default_factory=_empty_analyses
    )
    guided_channel_analyses: Mapping[str, ChannelAnalysis] = field(
        default_factory=_empty_analyses
    )
    ridge_constraints: Mapping[str, RidgeSearchConstraint] = field(
        default_factory=_empty_constraints
    )
    stft_valid: bool = False
    results_valid: bool = False
    guided_results_valid: bool = False
    guided_results_stale: bool = False
    guided_result_valid_channels: frozenset[str] = field(default_factory=frozenset)
    guided_result_stale_channels: frozenset[str] = field(default_factory=frozenset)
    ridge_extraction_mode: RidgeExtractionMode = RidgeExtractionMode.AUTOMATIC
    event_time_source: EventTimeSource = EventTimeSource.UNSET
    automatic_event_reference_times_s: Mapping[str, float | None] = field(
        default_factory=dict
    )
    automatic_event_reference_sources: Mapping[str, str | None] = field(
        default_factory=dict
    )
    generation_id: int = 0
    guided_generation_id: int = 0
    event_reference_source: str | None = None
    rejected_event_reference_time_s: float | None = None
    export_time_origin: ExportTimeOrigin = ExportTimeOrigin.ABSOLUTE

    def load_records(
        self,
        *,
        source_path: Path,
        records: Mapping[str, SignalRecord],
    ) -> None:
        """Replace source records while retaining their immutable core objects."""
        if not records or not all(
            isinstance(name, str) and isinstance(record, SignalRecord)
            for name, record in records.items()
        ):
            raise TypeError("records must contain named SignalRecord values.")
        self.source_path = Path(source_path)
        self.raw_records = MappingProxyType(dict(records))
        preproc_cfg = (
            self.run_configuration.preprocessing_config
            if self.run_configuration is not None
            else SignalPreprocessingConfig()
        )
        if preproc_cfg.is_active:
            try:
                processed = preprocess_records(self.raw_records, preproc_cfg)
            except (TypeError, ValueError):
                processed = dict(self.raw_records)
                if self.run_configuration is not None:
                    self.run_configuration = replace(
                        self.run_configuration,
                        preprocessing_config=SignalPreprocessingConfig(),
                    )
        else:
            processed = dict(self.raw_records)
        self.records = MappingProxyType(processed)
        self.analysis_range = None
        self.ridge_search_region = None
        self.ridge_constraints = _empty_constraints()
        self.event_time_source = EventTimeSource.UNSET
        self.automatic_event_reference_times_s = MappingProxyType({})
        self.automatic_event_reference_sources = MappingProxyType({})
        self.export_time_origin = ExportTimeOrigin.ABSOLUTE
        self._reset_event_reference_for_current_records()
        self._invalidate()

    def set_analysis_range(self, value: AnalysisRange) -> None:
        """Confirm one range without slicing or replacing the raw records."""
        if not isinstance(value, AnalysisRange):
            raise TypeError("value must be an AnalysisRange.")
        start_bound, end_bound = self.data_bounds_s()
        tolerance = max(abs(end_bound - start_bound), 1.0) * 1e-12
        if (
            value.start_time_s < start_bound - tolerance
            or value.end_time_s > end_bound + tolerance
        ):
            raise ValueError("Analysis range must stay inside every channel.")
        normalized = AnalysisRange(
            max(value.start_time_s, start_bound),
            min(value.end_time_s, end_bound),
        )
        if normalized == self.analysis_range:
            return
        self.analysis_range = normalized
        self._clear_reference_outside_current_domain()
        self._invalidate()

    def set_workflow_configuration(
        self,
        configuration: WorkflowConfiguration,
        *,
        profile: AnalysisProfile,
    ) -> None:
        """Select explicit formal configuration while ignoring its input path."""
        if not isinstance(configuration, WorkflowConfiguration):
            raise TypeError("configuration must be a WorkflowConfiguration.")
        if profile not in configuration.analysis.profiles:
            raise ValueError("profile must be present in the workflow configuration.")
        self.workflow_configuration = configuration
        self.run_configuration = AnalysisRunConfiguration(
            parameters=build_analysis_run_parameters(
                base_profile=profile,
                base_vacuum_wavelength_m=(
                    configuration.analysis.vacuum_wavelength_m
                ),
            ),
            detection_config=configuration.quality.signal_detection,
            event_candidate_config=configuration.event_candidate,
            automatic_ridge_selection_config=(
                configuration.automatic_ridge_selection
            ),
            velocity_correction_config=configuration.velocity_correction,
            background_guard_window_scale=(
                configuration.quality.background_guard_window_scale
            ),
            minimum_background_bin_count=(
                configuration.quality.minimum_background_bin_count
            ),
            event_reference_time_s=(
                configuration.analysis.event_reference_time_s
            ),
            enable_pre_event_display=(
                configuration.plot.assume_pre_event_zero_for_display
            ),
            pre_event_display_velocity_m_s=(
                configuration.plot.pre_event_display_velocity_m_s
            ),
            relative_db_floor=configuration.plot.relative_db_floor,
            source_path=configuration.config_path,
        )
        self.event_reference_source = (
            "configuration"
            if configuration.analysis.event_reference_time_s is not None
            else None
        )
        self.event_time_source = (
            EventTimeSource.MANUAL
            if configuration.analysis.event_reference_time_s is not None
            else EventTimeSource.UNSET
        )
        self.rejected_event_reference_time_s = None
        if self.raw_records:
            self.records = self.raw_records
        self._reset_event_reference_for_current_records()
        self._invalidate()

    def set_preprocessing_config(
        self,
        config: SignalPreprocessingConfig,
    ) -> bool:
        """Apply or clear time-domain preprocessing without mutating raw_records."""
        if not isinstance(config, SignalPreprocessingConfig):
            raise TypeError("config must be a SignalPreprocessingConfig.")
        if self.run_configuration is None:
            return False
        if config == self.run_configuration.preprocessing_config:
            return False
        if self.raw_records:
            processed = preprocess_records(self.raw_records, config)
            self.records = MappingProxyType(processed)
        self.run_configuration = replace(
            self.run_configuration,
            preprocessing_config=config,
        )
        self._invalidate()
        return True

    def set_stft_detrend(self, value: bool) -> bool:
        """Select plain (False) or per-window demeaned (True) STFT frames."""
        if self.run_configuration is None:
            return False
        selected = bool(value)
        if selected == self.run_configuration.stft_detrend:
            return False
        self.run_configuration = replace(
            self.run_configuration,
            stft_detrend=selected,
        )
        self._invalidate()
        return True

    def set_profile(self, profile: AnalysisProfile) -> None:
        """Restore one immutable profile and clear all per-run overrides."""
        if self.workflow_configuration is None or self.run_configuration is None:
            return
        if profile not in self.workflow_configuration.analysis.profiles:
            raise ValueError("profile must be present in the workflow configuration.")
        parameters = build_analysis_run_parameters(
            base_profile=profile,
            base_vacuum_wavelength_m=(
                self.workflow_configuration.analysis.vacuum_wavelength_m
            ),
        )
        if parameters == self.run_configuration.parameters:
            return
        self.run_configuration = replace(
            self.run_configuration,
            parameters=parameters,
        )
        self._invalidate()

    def set_analysis_overrides(
        self,
        overrides: AnalysisParameterOverrides,
    ) -> bool:
        """Resolve explicit session overrides without mutating their base preset."""
        if self.run_configuration is None:
            return False
        if not isinstance(overrides, AnalysisParameterOverrides):
            raise TypeError("overrides must be an AnalysisParameterOverrides.")
        current = self.run_configuration.parameters
        parameters = build_analysis_run_parameters(
            base_profile=current.base_profile,
            base_vacuum_wavelength_m=current.base_vacuum_wavelength_m,
            overrides=overrides,
        )
        if parameters == current:
            return False
        self.run_configuration = replace(
            self.run_configuration,
            parameters=parameters,
        )
        stft_fields = (
            "window_length_samples",
            "overlap_samples",
            "nfft",
            "window_name",
        )
        if any(getattr(parameters, name) != getattr(current, name) for name in stft_fields):
            self._invalidate()
        else:
            self._invalidate_downstream()
        return True

    def set_automatic_ridge_extraction_mode(
        self,
        mode: AutomaticRidgeExtractionMode,
    ) -> bool:
        """Change Automatic selection mode and invalidate downstream products."""
        if self.run_configuration is None:
            return False
        if not isinstance(mode, AutomaticRidgeExtractionMode):
            raise TypeError("mode must be an AutomaticRidgeExtractionMode.")
        current = self.run_configuration.automatic_ridge_selection_config
        if mode is current.mode:
            return False
        self.run_configuration = replace(
            self.run_configuration,
            automatic_ridge_selection_config=replace(current, mode=mode),
        )
        self._invalidate_downstream()
        return True

    def set_vacuum_wavelength_m(self, value: float) -> None:
        """Compatibility helper for one explicit wavelength override."""
        if self.run_configuration is None:
            return
        if not math.isfinite(value) or value <= 0.0:
            raise ValueError("vacuum wavelength must be finite and positive.")
        current = self.run_configuration.parameters.overrides
        self.set_analysis_overrides(
            replace(current, vacuum_wavelength_m=float(value)),
        )

    def set_velocity_correction_config(
        self,
        config: VelocityCorrectionConfig,
    ) -> bool:
        """Rebuild correction/display arrays without rerunning upstream analysis."""
        if self.run_configuration is None:
            return False
        if not isinstance(config, VelocityCorrectionConfig):
            raise TypeError("config must be a VelocityCorrectionConfig.")
        if config == self.run_configuration.velocity_correction_config:
            return False
        old_configuration = self.run_configuration
        old_automatic = self.channel_analyses
        old_guided = self.guided_channel_analyses
        self.run_configuration = replace(
            self.run_configuration,
            velocity_correction_config=config,
        )
        try:
            self._refresh_velocity_correction_results()
        except Exception:
            self.run_configuration = old_configuration
            self.channel_analyses = old_automatic
            self.guided_channel_analyses = old_guided
            raise
        return True

    def set_export_time_origin(self, time_origin: ExportTimeOrigin) -> bool:
        """Store the session's explicit export/display time-coordinate choice."""
        if not isinstance(time_origin, ExportTimeOrigin):
            raise TypeError("time_origin must be an ExportTimeOrigin.")
        if time_origin is self.export_time_origin:
            return False
        self.export_time_origin = time_origin
        return True

    def set_display_velocity_configuration(
        self,
        *,
        enabled: bool,
        pre_event_display_velocity_m_s: float,
    ) -> bool:
        """Refresh only display arrays without invalidating formal results."""
        if self.run_configuration is None:
            return False
        if not isinstance(enabled, bool):
            raise TypeError("enabled must be a boolean.")
        if (
            isinstance(pre_event_display_velocity_m_s, bool)
            or not math.isfinite(pre_event_display_velocity_m_s)
        ):
            raise ValueError(
                "pre-event display velocity must be a finite value in m/s."
            )
        value = float(pre_event_display_velocity_m_s)
        changed = (
            enabled != self.run_configuration.enable_pre_event_display
            or value
            != self.run_configuration.pre_event_display_velocity_m_s
        )
        if not changed:
            return False
        self.run_configuration = replace(
            self.run_configuration,
            enable_pre_event_display=enabled,
            pre_event_display_velocity_m_s=value,
        )
        self._refresh_display_velocity_only()
        return True

    @property
    def event_reference_time_s(self) -> float | None:
        """Return only an explicitly selected optional Event Reference."""
        if self.run_configuration is None:
            return None
        return self.run_configuration.event_reference_time_s

    def resolved_event_time_s(self, channel_name: str) -> float | None:
        """Return the explicitly selected optional reference for one channel."""
        if self.run_configuration is None:
            return None
        if channel_name not in self.records:
            return None
        return self.run_configuration.event_reference_time_s

    def resolved_event_source(self, channel_name: str) -> str | None:
        """Return provenance only for an explicitly selected reference."""
        if channel_name not in self.records or self.event_reference_time_s is None:
            return None
        return self.event_reference_source

    @property
    def manual_event_override_enabled(self) -> bool:
        return self.event_time_source is EventTimeSource.MANUAL

    def set_event_reference_time_s(
        self,
        value: float,
        *,
        source: str = "manual",
    ) -> bool:
        """Set a validated display/review reference without rerunning STFT."""
        if self.run_configuration is None:
            raise RuntimeError("Analysis configuration is not loaded.")
        if isinstance(value, bool) or not math.isfinite(value):
            raise ValueError("Event reference time must be finite seconds.")
        if not isinstance(source, str) or not source.strip():
            raise ValueError("Event reference source must be a non-empty string.")
        reference = float(value)
        if not self._reference_is_valid_for_current_records(reference):
            raise ValueError(
                "Event reference time must stay inside the current data and "
                "confirmed analysis ranges."
            )
        normalized_source = source.strip()
        target_mode = (
            EventTimeSource.AUTOMATIC
            if normalized_source.startswith("user_adopted:automatic_")
            else EventTimeSource.MANUAL
        )
        reference_changed = (
            reference != self.run_configuration.event_reference_time_s
        )
        mode_changed = self.event_time_source is not target_mode
        source_changed = normalized_source != self.event_reference_source
        self.run_configuration = replace(
            self.run_configuration,
            event_reference_time_s=reference,
        )
        self.event_time_source = target_mode
        self.event_reference_source = normalized_source
        self.rejected_event_reference_time_s = None
        if reference_changed or source_changed or mode_changed:
            self._refresh_display_results()
        return reference_changed or source_changed or mode_changed

    def clear_event_reference(self) -> bool:
        """Unset the display/review reference without changing formal results."""
        if self.run_configuration is None:
            return False
        previous = self.run_configuration.event_reference_time_s
        was_selected = self.event_time_source is not EventTimeSource.UNSET
        if previous is None and not was_selected:
            return False
        self.run_configuration = replace(
            self.run_configuration,
            event_reference_time_s=None,
        )
        self.event_reference_source = None
        self.event_time_source = EventTimeSource.UNSET
        self.export_time_origin = ExportTimeOrigin.ABSOLUTE
        self.rejected_event_reference_time_s = None
        self._refresh_display_results()
        return previous is not None or was_selected

    def accept_results(
        self,
        *,
        generation_id: int,
        analyses: Mapping[str, ChannelAnalysis],
        ridge_search_region: RidgeSearchRegion | None = None,
    ) -> bool:
        """Accept only complete results from the current generation."""
        if generation_id != self.generation_id:
            return False
        if set(analyses) != set(self.records) or not all(
            isinstance(value, ChannelAnalysis) for value in analyses.values()
        ):
            raise ValueError("Analysis results must match every loaded channel.")
        self.channel_analyses = MappingProxyType(dict(analyses))
        self.stft_results = MappingProxyType(
            {name: analysis.stft_result for name, analysis in analyses.items()}
        )
        self.stft_valid = True
        self.results_valid = True
        if ridge_search_region is not None:
            self._validate_ridge_search_region(ridge_search_region)
            self.ridge_search_region = ridge_search_region
        elif self.ridge_search_region is None:
            self.ensure_default_ridge_search_region()
        reference_channel = (
            "pdv_channel_1" if "pdv_channel_1" in analyses else next(iter(analyses))
        )
        shared_reference, shared_source = _automatic_event_resolution(
            analyses[reference_channel],
            reference_channel=reference_channel,
        )
        self.automatic_event_reference_times_s = MappingProxyType(
            {channel_name: shared_reference for channel_name in analyses}
        )
        self.automatic_event_reference_sources = MappingProxyType(
            {channel_name: shared_source for channel_name in analyses}
        )
        self._refresh_display_results()
        return True

    def accept_stft_results(
        self,
        *,
        generation_id: int,
        stft_results: Mapping[str, STFTResult],
    ) -> bool:
        """Accept only complete STFT results from the current generation."""
        if generation_id != self.generation_id:
            return False
        if set(stft_results) != set(self.records) or not all(
            isinstance(value, STFTResult) for value in stft_results.values()
        ):
            raise ValueError("STFT results must match every loaded channel.")
        self.stft_results = MappingProxyType(dict(stft_results))
        self.stft_valid = True
        self.ensure_default_ridge_search_region()
        return True

    def ensure_default_ridge_search_region(self) -> RidgeSearchRegion:
        """Create the Production default from the confirmed analysis range and band."""
        if self.ridge_search_region is not None:
            return self.ridge_search_region
        if not self.stft_results or self.run_configuration is None:
            raise RuntimeError("A valid STFT and run configuration are required.")
        stft_start = max(
            float(result.time_s[0]) for result in self.stft_results.values()
        )
        stft_end = min(
            float(result.time_s[-1]) for result in self.stft_results.values()
        )
        time_start, time_end = stft_start, stft_end
        if self.analysis_range is not None:
            time_tolerance = max(stft_end - stft_start, 1.0) * 1.0e-12
            clamped_start = max(self.analysis_range.start_time_s, stft_start)
            clamped_end = min(self.analysis_range.end_time_s, stft_end)
            if clamped_start < clamped_end and all(
                np.any(
                    (result.time_s >= clamped_start - time_tolerance)
                    & (result.time_s <= clamped_end + time_tolerance)
                )
                for result in self.stft_results.values()
            ):
                time_start, time_end = clamped_start, clamped_end
        frequency_axis_min = max(
            float(result.frequency_hz[0]) for result in self.stft_results.values()
        )
        frequency_axis_max = min(
            float(result.frequency_hz[-1]) for result in self.stft_results.values()
        )
        parameters = self.run_configuration.parameters
        frequency_min = max(parameters.minimum_frequency_hz, frequency_axis_min)
        frequency_max = min(parameters.maximum_frequency_hz, frequency_axis_max)
        if frequency_min >= frequency_max or any(
            int(
                np.count_nonzero(
                    (result.frequency_hz >= frequency_min)
                    & (result.frequency_hz <= frequency_max)
                )
            )
            < 2
            for result in self.stft_results.values()
        ):
            frequency_min = frequency_axis_min
            frequency_max = frequency_axis_max
        region = RidgeSearchRegion(
            time_start_s=time_start,
            time_end_s=time_end,
            frequency_min_hz=frequency_min,
            frequency_max_hz=frequency_max,
        )
        self._validate_ridge_search_region(region)
        self.ridge_search_region = region
        return region

    def set_ridge_search_region(self, value: RidgeSearchRegion) -> bool:
        """Set the global t-f constraint and stale only post-STFT products."""
        if not isinstance(value, RidgeSearchRegion):
            raise TypeError("value must be a RidgeSearchRegion.")
        self._validate_ridge_search_region(value)
        if value == self.ridge_search_region:
            return False
        self.ridge_search_region = value
        self.generation_id += 1
        self.guided_generation_id += 1
        self.channel_analyses = _empty_analyses()
        self.automatic_event_reference_times_s = MappingProxyType({})
        self.automatic_event_reference_sources = MappingProxyType({})
        self.results_valid = False
        self._set_guided_result_state((), self.guided_channel_analyses)
        return True

    def _validate_ridge_search_region(self, value: RidgeSearchRegion) -> None:
        if not self.stft_results:
            raise RuntimeError("Ridge search region requires a computed STFT.")
        for channel_name, result in self.stft_results.items():
            time_tolerance = (
                max(float(result.time_s[-1] - result.time_s[0]), 1.0) * 1e-12
            )
            frequency_tolerance = max(float(result.frequency_hz[-1]), 1.0) * 1e-12
            if (
                value.time_start_s < float(result.time_s[0]) - time_tolerance
                or value.time_end_s > float(result.time_s[-1]) + time_tolerance
            ):
                raise ValueError(
                    f"Ridge time region must stay inside channel {channel_name!r} STFT."
                )
            if (
                value.frequency_min_hz
                < float(result.frequency_hz[0]) - frequency_tolerance
                or value.frequency_max_hz
                > float(result.frequency_hz[-1]) + frequency_tolerance
            ):
                raise ValueError(
                    f"Ridge frequency region must stay inside channel {channel_name!r} STFT."
                )
            bin_count = int(
                np.count_nonzero(
                    (result.frequency_hz >= value.frequency_min_hz)
                    & (result.frequency_hz <= value.frequency_max_hz)
                )
            )
            if bin_count < 2:
                raise ValueError("Ridge frequency region must contain at least two bins.")

    @property
    def automatic_channel_analyses(self) -> Mapping[str, ChannelAnalysis]:
        """Return formal automatic results under an explicit source name."""
        return self.channel_analyses

    @property
    def valid_guided_channel_analyses(self) -> Mapping[str, ChannelAnalysis]:
        """Return only channels whose current Guided result is still valid."""
        return MappingProxyType(
            {
                channel_name: analysis
                for channel_name, analysis in self.guided_channel_analyses.items()
                if channel_name in self.guided_result_valid_channels
            }
        )

    @property
    def automatic_results_available(self) -> bool:
        """Return whether a complete current automatic result set exists."""
        return self.results_valid and bool(self.channel_analyses)

    @property
    def guided_results_available(self) -> bool:
        """Return whether any channel has a current Guided result."""
        return bool(self.guided_result_valid_channels)

    @property
    def any_formal_results_available(self) -> bool:
        """Return whether either independent result source is currently usable."""
        return self.automatic_results_available or self.guided_results_available

    def guided_result_is_valid(self, channel_name: str) -> bool:
        """Return whether one channel has a current Guided result."""
        return channel_name in self.guided_result_valid_channels

    def guided_result_is_stale(self, channel_name: str) -> bool:
        """Return whether one channel's prior Guided result needs rerunning."""
        return channel_name in self.guided_result_stale_channels

    def set_ridge_extraction_mode(self, value: RidgeExtractionMode) -> bool:
        """Store the mode selected by the Ridge UI without changing science data."""
        if not isinstance(value, RidgeExtractionMode):
            raise TypeError("value must be a RidgeExtractionMode.")
        if value is self.ridge_extraction_mode:
            return False
        self.ridge_extraction_mode = value
        return True

    def accept_guided_results(
        self,
        *,
        generation_id: int,
        analyses: Mapping[str, ChannelAnalysis],
    ) -> bool:
        """Accept guided results without replacing the automatic result set."""
        if generation_id != self.guided_generation_id:
            return False
        if not analyses or not set(analyses).issubset(self.records) or not all(
            isinstance(value, ChannelAnalysis) for value in analyses.values()
        ):
            raise ValueError("Guided results must match constrained loaded channels.")
        merged = dict(self.guided_channel_analyses)
        merged.update(analyses)
        self.guided_channel_analyses = MappingProxyType(merged)
        references = dict(self.automatic_event_reference_times_s)
        sources = dict(self.automatic_event_reference_sources)
        for channel_name, analysis in analyses.items():
            candidate, source = _automatic_event_resolution(
                analysis,
                reference_channel=channel_name,
            )
            references.setdefault(channel_name, candidate)
            sources.setdefault(channel_name, source)
        self.automatic_event_reference_times_s = MappingProxyType(references)
        self.automatic_event_reference_sources = MappingProxyType(sources)
        valid_channels = set(self.guided_result_valid_channels)
        valid_channels.update(analyses)
        stale_channels = set(self.guided_result_stale_channels)
        stale_channels.difference_update(analyses)
        self._set_guided_result_state(valid_channels, stale_channels)
        return True

    def set_ridge_constraint(
        self,
        channel_name: str,
        constraint: RidgeSearchConstraint,
    ) -> bool:
        """Set one channel-local search constraint and stale only its result."""
        if channel_name not in self.records:
            raise ValueError(f"Unknown channel {channel_name!r}.")
        if not isinstance(
            constraint,
            (RidgeCorridorConstraint, ManualFrequencyRegion),
        ):
            raise TypeError(
                "constraint must be a RidgeCorridorConstraint or "
                "ManualFrequencyRegion."
            )
        previous = self.ridge_constraints.get(channel_name)
        if previous is constraint:
            return False
        constraints = dict(self.ridge_constraints)
        constraints[channel_name] = constraint
        self.ridge_constraints = MappingProxyType(constraints)
        self._stale_guided_result(channel_name)
        return True

    def clear_ridge_constraint(self, channel_name: str) -> bool:
        """Remove one channel-local corridor and stale only guided results."""
        if channel_name not in self.records:
            raise ValueError(f"Unknown channel {channel_name!r}.")
        if channel_name not in self.ridge_constraints:
            return False
        constraints = dict(self.ridge_constraints)
        del constraints[channel_name]
        self.ridge_constraints = MappingProxyType(constraints)
        self._stale_guided_result(channel_name)
        return True

    def invalidate_results(self) -> None:
        """Publicly invalidate results after an upstream parameter change."""
        self._invalidate()

    def data_bounds_s(self) -> tuple[float, float]:
        """Return the common time-domain intersection for all channels."""
        if not self.records:
            raise RuntimeError("No records are loaded.")
        start = max(record.start_time_s for record in self.records.values())
        end = min(record.end_time_s for record in self.records.values())
        if start >= end:
            raise ValueError("Loaded channels do not share a non-empty time range.")
        return float(start), float(end)

    def _invalidate(self) -> None:
        self.generation_id += 1
        self.guided_generation_id += 1
        self.stft_results = _empty_stft_results()
        self.ridge_search_region = None
        self.channel_analyses = _empty_analyses()
        self.guided_channel_analyses = _empty_analyses()
        self.automatic_event_reference_times_s = MappingProxyType({})
        self.automatic_event_reference_sources = MappingProxyType({})
        self.stft_valid = False
        self.results_valid = False
        self._set_guided_result_state((), ())

    def _invalidate_downstream(self) -> None:
        """Invalidate ridge/velocity products while preserving reusable STFT."""
        self.generation_id += 1
        self.guided_generation_id += 1
        self.channel_analyses = _empty_analyses()
        self.guided_channel_analyses = _empty_analyses()
        self.automatic_event_reference_times_s = MappingProxyType({})
        self.automatic_event_reference_sources = MappingProxyType({})
        self.results_valid = False
        self._set_guided_result_state((), ())

    def _stale_guided_results(self) -> None:
        """Mark every extant Guided result stale after a shared dependency change."""
        self.guided_generation_id += 1
        self._set_guided_result_state(
            (),
            self.guided_channel_analyses,
        )

    def _stale_guided_result(self, channel_name: str) -> None:
        """Invalidate one channel without hiding independent Guided channels."""
        self.guided_generation_id += 1
        valid_channels = set(self.guided_result_valid_channels)
        valid_channels.discard(channel_name)
        stale_channels = set(self.guided_result_stale_channels)
        if channel_name in self.guided_channel_analyses:
            stale_channels.add(channel_name)
        self._set_guided_result_state(valid_channels, stale_channels)

    def _set_guided_result_state(
        self,
        valid_channels: Iterable[str],
        stale_channels: Iterable[str],
    ) -> None:
        """Synchronize legacy aggregate flags with channel-local status sets."""
        valid = frozenset(valid_channels)
        stale = frozenset(stale_channels)
        self.guided_result_valid_channels = valid
        self.guided_result_stale_channels = stale
        self.guided_results_valid = bool(valid)
        self.guided_results_stale = bool(stale)

    def _refresh_display_results(self) -> None:
        configuration = self.run_configuration
        if configuration is None:
            return

        def resolved_reference(
            _channel_name: str,
            _analysis: ChannelAnalysis,
        ) -> float | None:
            return configuration.event_reference_time_s

        if self.channel_analyses:
            self.channel_analyses = MappingProxyType(
                {
                    channel_name: configure_channel_event_reference(
                        analysis,
                        event_reference_time_s=resolved_reference(
                            channel_name, analysis
                        ),
                        event_reference_source=(
                            self.event_reference_source
                        ),
                        enable_pre_event_display=(
                            configuration.enable_pre_event_display
                        ),
                        pre_event_display_velocity_m_s=(
                            configuration.pre_event_display_velocity_m_s
                        ),
                    )
                    for channel_name, analysis in self.channel_analyses.items()
                }
            )
        if self.guided_channel_analyses:
            self.guided_channel_analyses = MappingProxyType(
                {
                    channel_name: configure_channel_event_reference(
                        analysis,
                        event_reference_time_s=resolved_reference(
                            channel_name, analysis
                        ),
                        event_reference_source=(
                            self.event_reference_source
                        ),
                        enable_pre_event_display=(
                            configuration.enable_pre_event_display
                        ),
                        pre_event_display_velocity_m_s=(
                            configuration.pre_event_display_velocity_m_s
                        ),
                    )
                    for channel_name, analysis in self.guided_channel_analyses.items()
                }
            )

    def _refresh_display_velocity_only(self) -> None:
        """Rebuild display arrays while preserving every upstream object."""
        configuration = self.run_configuration
        if configuration is None:
            return

        def refreshed(analysis: ChannelAnalysis) -> ChannelAnalysis:
            return configure_channel_display_velocity(
                analysis,
                enable_pre_event_display=configuration.enable_pre_event_display,
                pre_event_display_velocity_m_s=(
                    configuration.pre_event_display_velocity_m_s
                ),
            )

        if self.channel_analyses:
            self.channel_analyses = MappingProxyType(
                {
                    channel_name: refreshed(analysis)
                    for channel_name, analysis in self.channel_analyses.items()
                }
            )
        if self.guided_channel_analyses:
            self.guided_channel_analyses = MappingProxyType(
                {
                    channel_name: refreshed(analysis)
                    for channel_name, analysis in self.guided_channel_analyses.items()
                }
            )

    def _refresh_velocity_correction_results(self) -> None:
        configuration = self.run_configuration
        if configuration is None:
            return

        def refreshed(analysis: ChannelAnalysis) -> ChannelAnalysis:
            return configure_channel_velocity_correction(
                analysis,
                velocity_correction_config=(
                    configuration.velocity_correction_config
                ),
                vacuum_wavelength_m=configuration.vacuum_wavelength_m,
                enable_pre_event_display=configuration.enable_pre_event_display,
                pre_event_display_velocity_m_s=(
                    configuration.pre_event_display_velocity_m_s
                ),
            )

        if self.channel_analyses:
            self.channel_analyses = MappingProxyType(
                {
                    channel_name: refreshed(analysis)
                    for channel_name, analysis in self.channel_analyses.items()
                }
            )
        if self.guided_channel_analyses:
            self.guided_channel_analyses = MappingProxyType(
                {
                    channel_name: refreshed(analysis)
                    for channel_name, analysis in self.guided_channel_analyses.items()
                }
            )

    def _reset_event_reference_for_current_records(self) -> None:
        configuration = self.workflow_configuration
        run_configuration = self.run_configuration
        if configuration is None or run_configuration is None:
            self.event_reference_source = None
            self.rejected_event_reference_time_s = None
            return
        configured = configuration.analysis.event_reference_time_s
        if configured is None:
            self.run_configuration = replace(
                run_configuration,
                event_reference_time_s=None,
            )
            self.event_reference_source = None
            self.event_time_source = EventTimeSource.UNSET
            self.rejected_event_reference_time_s = None
            return
        if self.records and not self._reference_is_valid_for_current_records(
            configured
        ):
            self.run_configuration = replace(
                run_configuration,
                event_reference_time_s=None,
            )
            self.event_reference_source = None
            self.event_time_source = EventTimeSource.UNSET
            self.rejected_event_reference_time_s = configured
            return
        self.run_configuration = replace(
            run_configuration,
            event_reference_time_s=configured,
        )
        self.event_reference_source = "configuration"
        self.event_time_source = EventTimeSource.MANUAL
        self.rejected_event_reference_time_s = None

    def _clear_reference_outside_current_domain(self) -> None:
        run_configuration = self.run_configuration
        if run_configuration is None:
            return
        reference = run_configuration.event_reference_time_s
        if reference is None or self._reference_is_valid_for_current_records(
            reference
        ):
            return
        self.run_configuration = replace(
            run_configuration,
            event_reference_time_s=None,
        )
        self.event_reference_source = None
        self.event_time_source = EventTimeSource.UNSET
        self.rejected_event_reference_time_s = reference

    def _reference_is_valid_for_current_records(self, value: float) -> bool:
        if not self.records:
            return True
        start, end = self.data_bounds_s()
        tolerance = max(abs(end - start), 1.0) * 1e-12
        if value < start - tolerance or value > end + tolerance:
            return False
        if self.analysis_range is None:
            return True
        return (
            self.analysis_range.start_time_s - tolerance
            <= value
            <= self.analysis_range.end_time_s + tolerance
        )


def _automatic_event_resolution(
    analysis: ChannelAnalysis,
    *,
    reference_channel: str,
) -> tuple[float | None, str | None]:
    """Resolve an existing formal event or detector candidate without invention."""
    formal = analysis.stream_event_candidates.primary_candidate_time_s
    if formal is not None:
        return formal, f"automatic_event_candidate:{reference_channel}"
    fallback = analysis.signal_detection_result.detected_event_candidate_time_s
    if fallback is not None:
        return fallback, f"automatic_low_confidence_event_candidate:{reference_channel}"
    return None, None


__all__ = [
    "AnalysisRange",
    "AnalysisRunConfiguration",
    "AnalysisSession",
    "EventTimeSource",
    "RidgeExtractionMode",
    "RidgeSearchRegion",
]

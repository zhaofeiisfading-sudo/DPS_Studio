"""Formal signal-existence quality gates with no GUI dependency."""

from dps_studio.core.quality.detection import detect_beat_signal
from dps_studio.core.quality.models import (
    SignalDetectionConfig,
    SignalDetectionResult,
    SignalState,
)
from dps_studio.core.quality.uncertainty import (
    DolanUncertaintyResult,
    estimate_dolan_velocity_uncertainty,
)

__all__ = [
    "DolanUncertaintyResult",
    "SignalDetectionConfig",
    "SignalDetectionResult",
    "SignalState",
    "detect_beat_signal",
    "estimate_dolan_velocity_uncertainty",
]

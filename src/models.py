"""Typed domain models shared across detection, control, hardware, and telemetry."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import time
from typing import Tuple


class RoverState(str, Enum):
    """Finite state machine states matching Phase 2 runtime control flow."""

    DRIVING = "DRIVING"
    STOPPING = "STOPPING"
    SPRAYING = "SPRAYING"
    COOLDOWN = "COOLDOWN"
    IDLE = "IDLE"


@dataclass(frozen=True)
class Detection:
    """Single post-processed bounding box in normalized [0, 1] image coordinates."""

    class_id: int
    label: str
    confidence: float
    x1: float
    y1: float
    x2: float
    y2: float

    @property
    def width(self) -> float:
        return max(0.0, self.x2 - self.x1)

    @property
    def height(self) -> float:
        return max(0.0, self.y2 - self.y1)

    @property
    def area(self) -> float:
        return self.width * self.height

    @property
    def aspect_ratio(self) -> float:
        return self.width / self.height if self.height > 1e-9 else 0.0

    @property
    def box_xyxy(self) -> Tuple[float, float, float, float]:
        return (self.x1, self.y1, self.x2, self.y2)


@dataclass(frozen=True)
class FrameResult:
    """Snapshot produced by one YOLOv8 inference cycle."""

    sequence_id: int
    timestamp: float
    inference_ms: float
    detections: Tuple[Detection, ...] = field(default_factory=tuple)

    @property
    def healthy_count(self) -> int:
        return sum(1 for d in self.detections if d.label.upper() == "HEALTHY")

    @property
    def unhealthy_count(self) -> int:
        return sum(1 for d in self.detections if d.label.upper() == "UNHEALTHY")

    @property
    def riped_count(self) -> int:
        return sum(1 for d in self.detections if d.label.upper() == "RIPED")

    @property
    def unriped_count(self) -> int:
        return sum(1 for d in self.detections if d.label.upper() == "UNRIPED")


@dataclass(frozen=True)
class SprayDecision:
    """Result of evaluating the 3-of-5 sliding window trigger gate."""

    should_spray: bool
    infection_ratio_pct: float
    spray_duration_sec: float
    unhealthy_hits: int
    window_samples: int
    total_healthy: int
    total_unhealthy: int
    reason: str
    action_label: str


@dataclass(frozen=True)
class SensorReading:
    """Single environmental sensor sample collected every 2 s."""

    timestamp: float = field(default_factory=time.time)
    temperature_c: float | None = None
    humidity_pct: float | None = None
    soil_is_wet: bool | None = None
    soil_moisture_pct: float | None = None


@dataclass(frozen=True)
class TelemetryRecord:
    """Row-wise telemetry packet uploaded to Google Sheets & local CSV."""

    timestamp: str
    crop_row_id: str
    plant_stop_id: str
    soil_moisture_pct: float
    temperature_c: float
    humidity_pct: float
    riped_detected: bool
    unriped_detected: bool
    infection_severity_pct: float
    action_taken: str

    def to_sheet_row(self) -> list[str | float]:
        """Serialize in exact Phase 2 Google Sheets column order."""
        return [
            self.timestamp,
            self.crop_row_id,
            self.plant_stop_id,
            f"{self.soil_moisture_pct:.0f}%",
            round(self.temperature_c, 1),
            f"{self.humidity_pct:.0f}%",
            "Yes" if self.riped_detected else "No",
            "Yes" if self.unriped_detected else "No",
            f"{self.infection_severity_pct:.0f}%",
            self.action_taken,
        ]

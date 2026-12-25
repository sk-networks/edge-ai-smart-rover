"""Configuration loader with typed dataclasses and safe defaults."""

from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path
from typing import Any

try:
    import yaml  # type: ignore
except ImportError:  # pragma: no cover
    yaml = None


DEFAULT_CLASSES = ("HEALTHY", "RIPED", "UNHEALTHY", "UNRIPED")


@dataclass
class ModelConfig:
    path: str = "models/best.onnx"
    input_size: int = 640
    confidence_threshold: float = 0.35
    nms_iou_threshold: float = 0.45
    classes: tuple[str, ...] = DEFAULT_CLASSES
    min_box_area_ratio: float = 0.0008
    max_box_area_ratio: float = 0.60
    min_aspect_ratio: float = 0.15
    max_aspect_ratio: float = 6.50
    num_threads: int = 3


@dataclass
class CameraConfig:
    device_index: int = 0
    width: int = 640
    height: int = 480
    fps: int = 30


@dataclass
class SprayConfig:
    history_size: int = 5
    min_samples: int = 3
    min_unhealthy_hits: int = 3
    min_infection_ratio_pct: float = 15.0
    min_duration_sec: float = 1.0
    max_duration_sec: float = 5.0
    mode: str = "relay"
    active_high: bool = True


@dataclass
class MotionConfig:
    motor_pwm_freq_hz: int = 1000
    drive_duty_cycle: float = 40.0
    stop_settle_sec: float = 0.3
    cooldown_sec: float = 2.0
    control_loop_sleep_sec: float = 0.005


@dataclass
class GpioConfig:
    left_ena: int = 12
    left_in1: int = 23
    left_in2: int = 24
    right_enb: int = 13
    right_in3: int = 27
    right_in4: int = 22
    pump_pin: int = 18
    dht_pin: int = 4
    dht_sensor: str = "DHT11"
    soil_moisture_do_pin: int = 17
    soil_wet_is_low: bool = True


@dataclass
class GoogleSheetsConfig:
    enabled: bool = False
    credentials_path: str = "config/google_credentials.json"
    spreadsheet_id: str = ""
    worksheet_name: str = "Sheet1"


@dataclass
class TelemetryConfig:
    enabled: bool = True
    poll_interval_sec: float = 2.0
    upload_interval_sec: float = 30.0
    local_log_path: str = "logs/telemetry_local.csv"
    offline_queue_path: str = "logs/telemetry_queue.jsonl"
    default_row_id: str = "Row 1"
    google_sheets: GoogleSheetsConfig = field(default_factory=GoogleSheetsConfig)


@dataclass
class RoverConfig:
    model: ModelConfig = field(default_factory=ModelConfig)
    camera: CameraConfig = field(default_factory=CameraConfig)
    spray: SprayConfig = field(default_factory=SprayConfig)
    motion: MotionConfig = field(default_factory=MotionConfig)
    gpio: GpioConfig = field(default_factory=GpioConfig)
    telemetry: TelemetryConfig = field(default_factory=TelemetryConfig)


def _merge_dataclass(instance: Any, data: dict[str, Any] | None) -> None:
    if not isinstance(data, dict):
        return
    for key, value in data.items():
        if not hasattr(instance, key):
            continue
        current = getattr(instance, key)
        if hasattr(current, "__dataclass_fields__") and isinstance(value, dict):
            _merge_dataclass(current, value)
        elif isinstance(current, tuple) and isinstance(value, list):
            setattr(instance, key, tuple(value))
        else:
            setattr(instance, key, value)


def _validate(cfg: RoverConfig) -> None:
    if not (0.0 < cfg.model.confidence_threshold <= 1.0):
        raise ValueError("model.confidence_threshold must be in (0, 1]")
    if not (0.0 < cfg.model.nms_iou_threshold <= 1.0):
        raise ValueError("model.nms_iou_threshold must be in (0, 1]")
    if cfg.spray.history_size < 1:
        raise ValueError("spray.history_size must be >= 1")
    if cfg.spray.min_samples > cfg.spray.history_size:
        raise ValueError("spray.min_samples cannot exceed spray.history_size")
    if cfg.spray.min_duration_sec > cfg.spray.max_duration_sec:
        raise ValueError("spray.min_duration_sec cannot exceed spray.max_duration_sec")
    if not (0.0 <= cfg.motion.drive_duty_cycle <= 100.0):
        raise ValueError("motion.drive_duty_cycle must be in [0, 100]")


def load_config(path: str | Path | None = None) -> RoverConfig:
    """Load RoverConfig from YAML (with graceful fallback to defaults if PyYAML is absent)."""
    cfg = RoverConfig()
    if path is not None:
        cfg_path = Path(path)
        if cfg_path.exists():
            if yaml is None:
                import logging

                logging.getLogger(__name__).warning(
                    "PyYAML not installed; falling back to built-in default configuration."
                )
            else:
                with cfg_path.open("r", encoding="utf-8") as fh:
                    raw = yaml.safe_load(fh) or {}
                if not isinstance(raw, dict):
                    raise ValueError(f"Config file {cfg_path} must contain a YAML mapping.")
                _merge_dataclass(cfg, raw)

    # Apply optional environment variable overrides
    env_sheet_id = os.getenv("GOOGLE_SHEETS_SPREADSHEET_ID")
    if env_sheet_id:
        cfg.telemetry.google_sheets.spreadsheet_id = env_sheet_id
        cfg.telemetry.google_sheets.enabled = True
    env_creds = os.getenv("GOOGLE_CREDENTIALS_PATH")
    if env_creds:
        cfg.telemetry.google_sheets.credentials_path = env_creds
    env_row = os.getenv("ROVER_ROW_ID")
    if env_row:
        cfg.telemetry.default_row_id = env_row

    _validate(cfg)
    return cfg

"""Unit tests for telemetry averaging, CSV writing, and MockHardware."""

import csv
from pathlib import Path

from src.config import TelemetryConfig
from src.hardware import MockHardware
from src.models import SensorReading
from src.telemetry import SHEET_HEADERS, TelemetryLogger, average_readings


def test_average_readings_handles_none_values():
    samples = [
        SensorReading(temperature_c=28.0, humidity_pct=60.0, soil_moisture_pct=40.0),
        SensorReading(temperature_c=None, humidity_pct=64.0, soil_moisture_pct=50.0),
        SensorReading(temperature_c=30.0, humidity_pct=None, soil_moisture_pct=30.0),
    ]
    soil, temp, hum = average_readings(samples)
    assert soil == 40.0
    assert temp == 29.0
    assert hum == 62.0


def test_telemetry_writes_local_csv_and_increments_row(tmp_path: Path):
    csv_path = tmp_path / "telemetry.csv"
    cfg = TelemetryConfig(local_log_path=str(csv_path), offline_queue_path=str(tmp_path / "q.jsonl"))
    logger = TelemetryLogger(cfg, row_id="Row 1")
    logger.add_sample(SensorReading(temperature_c=28.5, humidity_pct=65.0, soil_moisture_pct=42.0))

    rec = logger.build_record(
        infection_severity_pct=75.0,
        action_taken="Heavy Spray (3.82s Relay ON)",
        riped_detected=True,
        unriped_detected=False,
    )
    assert logger.record(rec) is True
    assert csv_path.exists()

    with csv_path.open("r", encoding="utf-8") as fh:
        rows = list(csv.reader(fh))
    assert rows[0] == SHEET_HEADERS
    assert rows[1][1] == "Row 1"
    assert rows[1][2] == "Stop 1"
    assert rows[1][6] == "Yes"
    assert rows[1][7] == "No"

    assert logger.increment_row() == "Row 2"
    assert logger.stop_counter == 0


def test_mock_hardware_lifecycle():
    hw = MockHardware(seed=7)
    hw.setup()
    assert hw.initialized is True
    hw.set_drive(40.0)
    assert hw.motor_duty_cycle == 40.0
    hw.set_pump(True)
    assert hw.pump_on is True
    reading = hw.read_sensors()
    assert reading.temperature_c is not None
    assert reading.humidity_pct is not None
    hw.cleanup()
    assert hw.cleaned_up is True
    assert hw.motor_duty_cycle == 0.0
    assert hw.pump_on is False

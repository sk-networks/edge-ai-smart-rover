"""Row-wise telemetry aggregation, offline CSV/JSONL logging, and Google Sheets sync."""

from __future__ import annotations

import csv
from dataclasses import asdict
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
from typing import Sequence

from src.config import TelemetryConfig
from src.models import SensorReading, TelemetryRecord

logger = logging.getLogger(__name__)

SHEET_HEADERS = [
    "Timestamp",
    "Crop Row ID",
    "Plant Stop ID",
    "Soil Moisture (%)",
    "Temperature (C)",
    "Humidity (%)",
    "Riped Fruits Detected",
    "Unriped Fruits Detected",
    "Infection Severity (%)",
    "Action Taken",
]


def average_readings(readings: Sequence[SensorReading]) -> tuple[float, float, float]:
    """Compute (soil_moisture_pct, temperature_c, humidity_pct) averages over valid samples."""
    soil_vals = [r.soil_moisture_pct for r in readings if r.soil_moisture_pct is not None]
    temp_vals = [r.temperature_c for r in readings if r.temperature_c is not None]
    hum_vals = [r.humidity_pct for r in readings if r.humidity_pct is not None]

    avg_soil = sum(soil_vals) / len(soil_vals) if soil_vals else 0.0
    avg_temp = sum(temp_vals) / len(temp_vals) if temp_vals else 0.0
    avg_hum = sum(hum_vals) / len(hum_vals) if hum_vals else 0.0
    return (round(avg_soil, 1), round(avg_temp, 1), round(avg_hum, 1))


class GoogleSheetsSink:
    """Lazy wrapper around `gspread` using a Google Cloud Service Account."""

    def __init__(self, credentials_path: str, spreadsheet_id: str, worksheet_name: str) -> None:
        self.credentials_path = credentials_path
        self.spreadsheet_id = spreadsheet_id
        self.worksheet_name = worksheet_name
        self._sheet = None

    def _connect(self):
        if self._sheet is not None:
            return self._sheet
        import gspread  # type: ignore

        client = gspread.service_account(filename=self.credentials_path)
        book = client.open_by_key(self.spreadsheet_id)
        ws = book.worksheet(self.worksheet_name)
        if not ws.row_values(1):
            ws.append_row(SHEET_HEADERS, value_input_option="USER_ENTERED")
        self._sheet = ws
        return ws

    def append(self, record: TelemetryRecord) -> None:
        ws = self._connect()
        ws.append_row(record.to_sheet_row(), value_input_option="USER_ENTERED")


class TelemetryLogger:
    """Buffers 2 s sensor samples, writes 30 s / per-stop records to CSV + optional Sheets."""

    def __init__(self, cfg: TelemetryConfig, row_id: str | None = None) -> None:
        self.cfg = cfg
        self.crop_row_id = row_id or cfg.default_row_id
        self.stop_counter = 0
        self._samples: list[SensorReading] = []
        self._local_csv = Path(cfg.local_log_path)
        self._queue_file = Path(cfg.offline_queue_path)
        self._sheets: GoogleSheetsSink | None = None

        if cfg.google_sheets.enabled and cfg.google_sheets.spreadsheet_id:
            self._sheets = GoogleSheetsSink(
                credentials_path=cfg.google_sheets.credentials_path,
                spreadsheet_id=cfg.google_sheets.spreadsheet_id,
                worksheet_name=cfg.google_sheets.worksheet_name,
            )

    def add_sample(self, reading: SensorReading) -> None:
        self._samples.append(reading)

    def increment_row(self) -> str:
        """Advance Crop Row ID after rover completes a headland U-turn."""
        digits = "".join(ch for ch in self.crop_row_id if ch.isdigit())
        next_num = int(digits) + 1 if digits else 2
        self.crop_row_id = f"Row {next_num}"
        self.stop_counter = 0
        return self.crop_row_id

    def build_record(
        self,
        infection_severity_pct: float,
        action_taken: str,
        riped_detected: bool = False,
        unriped_detected: bool = False,
    ) -> TelemetryRecord:
        self.stop_counter += 1
        avg_soil, avg_temp, avg_hum = average_readings(self._samples)
        self._samples.clear()
        ts = datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M:%S")
        return TelemetryRecord(
            timestamp=ts,
            crop_row_id=self.crop_row_id,
            plant_stop_id=f"Stop {self.stop_counter}",
            soil_moisture_pct=avg_soil,
            temperature_c=avg_temp,
            humidity_pct=avg_hum,
            riped_detected=riped_detected,
            unriped_detected=unriped_detected,
            infection_severity_pct=round(infection_severity_pct, 1),
            action_taken=action_taken,
        )

    def record(self, entry: TelemetryRecord) -> bool:
        """Write record to local CSV; upload to Google Sheets or enqueue offline on failure."""
        self._write_csv(entry)
        if self._sheets is None:
            return True
        try:
            self._sheets.append(entry)
            return True
        except Exception as exc:
            logger.warning("Google Sheets upload failed (%s); queueing offline", exc)
            self._enqueue_offline(entry)
            return False

    def _write_csv(self, entry: TelemetryRecord) -> None:
        self._local_csv.parent.mkdir(parents=True, exist_ok=True)
        write_header = not self._local_csv.exists()
        with self._local_csv.open("a", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            if write_header:
                writer.writerow(SHEET_HEADERS)
            writer.writerow(entry.to_sheet_row())

    def _enqueue_offline(self, entry: TelemetryRecord) -> None:
        self._queue_file.parent.mkdir(parents=True, exist_ok=True)
        with self._queue_file.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(asdict(entry)) + "\n")

    def flush_offline_queue(self) -> int:
        """Retry uploading any records saved while field Wi-Fi was disconnected."""
        if self._sheets is None or not self._queue_file.exists():
            return 0
        lines = [ln.strip() for ln in self._queue_file.read_text(encoding="utf-8").splitlines() if ln.strip()]
        remaining: list[str] = []
        flushed = 0
        for line in lines:
            try:
                data = json.loads(line)
                self._sheets.append(TelemetryRecord(**data))
                flushed += 1
            except Exception:
                remaining.append(line)
        if remaining:
            self._queue_file.write_text("\n".join(remaining) + "\n", encoding="utf-8")
        else:
            self._queue_file.unlink(missing_ok=True)
        return flushed

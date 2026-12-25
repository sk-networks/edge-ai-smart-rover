"""Three-thread shared-state runtime mirroring Phase 2 Slide 14 architecture.

Threads:
  1. CameraThread    : Continuously captures frames into a single overwrite slot
                       so old frames are always dropped (zero backlog latency).
  2. DetectionWorker : Reads latest frame, runs ~0.8 s YOLOv8 ONNX inference on
                       3 CPU cores, pauses during spray/cooldown, writes
                       lock-protected latest FrameResult + sequence counter.
  3. TelemetryThread : Samples DHT11/DHT22 + soil DO every 2 s and logs periodic
                       averages every 30 s to CSV / Google Sheets.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Any

from src.config import CameraConfig
from src.detector import DetectorBackend
from src.hardware import HardwareInterface
from src.models import FrameResult
from src.telemetry import TelemetryLogger

logger = logging.getLogger(__name__)


class SharedState:
    """Lock-protected single-slot frame & detection result mailbox."""

    def __init__(self) -> None:
        self._frame_lock = threading.Lock()
        self._latest_frame: Any = None
        self._result_lock = threading.Lock()
        self._latest_result: FrameResult | None = None
        self.detection_paused = threading.Event()
        self.stop_event = threading.Event()

    def set_frame(self, frame: Any) -> None:
        with self._frame_lock:
            self._latest_frame = frame

    def get_frame(self) -> Any:
        with self._frame_lock:
            return self._latest_frame

    def set_result(self, result: FrameResult) -> None:
        with self._result_lock:
            self._latest_result = result

    def get_result(self) -> FrameResult | None:
        with self._result_lock:
            return self._latest_result


class CameraThread(threading.Thread):
    """Captures USB camera frames continuously into the single-slot mailbox."""

    def __init__(
        self,
        shared: SharedState,
        cam_cfg: CameraConfig,
        simulate: bool = False,
    ) -> None:
        super().__init__(name="CameraThread", daemon=True)
        self.shared = shared
        self.cam_cfg = cam_cfg
        self.simulate = simulate

    def run(self) -> None:
        if self.simulate:
            tick = 0
            interval = 1.0 / max(1, self.cam_cfg.fps)
            while not self.shared.stop_event.is_set():
                tick += 1
                self.shared.set_frame({"simulated_frame": tick})
                time.sleep(interval)
            return

        import cv2

        cap = cv2.VideoCapture(self.cam_cfg.device_index)
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.cam_cfg.width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.cam_cfg.height)
        cap.set(cv2.CAP_PROP_FPS, self.cam_cfg.fps)
        if not cap.isOpened():
            logger.error("Failed to open camera index %d", self.cam_cfg.device_index)
            return

        try:
            while not self.shared.stop_event.is_set():
                ok, frame = cap.read()
                if ok:
                    self.shared.set_frame(frame)
                else:
                    time.sleep(0.01)
        finally:
            cap.release()


class DetectionWorker(threading.Thread):
    """Runs YOLOv8 inference on the latest frame and publishes lock-protected results."""

    def __init__(
        self,
        shared: SharedState,
        detector: DetectorBackend,
        simulate_inference_sec: float = 0.05,
        simulate: bool = False,
    ) -> None:
        super().__init__(name="DetectionWorker", daemon=True)
        self.shared = shared
        self.detector = detector
        self.simulate = simulate
        self.simulate_inference_sec = simulate_inference_sec
        self._seq = 0

    def run(self) -> None:
        while not self.shared.stop_event.is_set():
            if self.shared.detection_paused.is_set():
                time.sleep(0.02)
                continue
            frame = self.shared.get_frame()
            if frame is None:
                time.sleep(0.01)
                continue
            self._seq += 1
            result = self.detector.infer(frame, self._seq)
            self.shared.set_result(result)
            if self.simulate:
                time.sleep(self.simulate_inference_sec)


class TelemetryThread(threading.Thread):
    """Polls environmental sensors every 2 s and flushes offline queue periodically."""

    def __init__(
        self,
        shared: SharedState,
        hardware: HardwareInterface,
        telemetry: TelemetryLogger,
        poll_interval_sec: float = 2.0,
    ) -> None:
        super().__init__(name="TelemetryThread", daemon=True)
        self.shared = shared
        self.hardware = hardware
        self.telemetry = telemetry
        self.poll_interval_sec = poll_interval_sec

    def run(self) -> None:
        while not self.shared.stop_event.is_set():
            reading = self.hardware.read_sensors()
            self.telemetry.add_sample(reading)
            self.shared.stop_event.wait(self.poll_interval_sec)

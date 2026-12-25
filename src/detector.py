"""YOLOv8 ONNX Runtime detector plus deterministic MockDetector for simulation."""

from __future__ import annotations

import logging
import random
import time
from typing import Any, Protocol

from src.config import ModelConfig
from src.decision_logic import filter_detections
from src.models import Detection, FrameResult

logger = logging.getLogger(__name__)


class DetectorBackend(Protocol):
    """Common interface for real ONNX and mock detectors."""

    def infer(self, frame: Any, sequence_id: int) -> FrameResult:
        ...


def decode_yolov8_output(
    raw_output: Any,
    model_cfg: ModelConfig,
) -> list[Detection]:
    """Decode raw YOLOv8 ONNX output tensor of shape (1, 4+C, N) or (4+C, N).

    Coordinates are converted from pixel center-width-height (cx, cy, w, h)
    to normalized corner coordinates (x1, y1, x2, y2) in [0, 1].
    """
    import numpy as np  # lazy import so laptop simulation needs no numpy

    arr = np.asarray(raw_output)
    if arr.ndim == 3:
        arr = arr[0]
    # Standard Ultralytics ONNX export is (4 + num_classes, num_anchors)
    if arr.shape[0] < arr.shape[1] and arr.shape[0] == 4 + len(model_cfg.classes):
        arr = arr.T

    size = float(model_cfg.input_size)
    raw_dets: list[Detection] = []
    for row in arr:
        cx, cy, w, h = float(row[0]), float(row[1]), float(row[2]), float(row[3])
        scores = row[4:]
        class_id = int(np.argmax(scores))
        conf = float(scores[class_id])
        if conf < model_cfg.confidence_threshold:
            continue
        x1 = max(0.0, min(1.0, (cx - w / 2.0) / size))
        y1 = max(0.0, min(1.0, (cy - h / 2.0) / size))
        x2 = max(0.0, min(1.0, (cx + w / 2.0) / size))
        y2 = max(0.0, min(1.0, (cy + h / 2.0) / size))
        label = (
            model_cfg.classes[class_id]
            if class_id < len(model_cfg.classes)
            else f"CLASS_{class_id}"
        )
        raw_dets.append(
            Detection(
                class_id=class_id,
                label=label,
                confidence=conf,
                x1=x1,
                y1=y1,
                x2=x2,
                y2=y2,
            )
        )

    return filter_detections(raw_dets, model_cfg)


class Yolov8OnnxDetector:
    """CPU-optimized YOLOv8 ONNX Runtime inference engine for Raspberry Pi 4B / 5."""

    def __init__(self, model_cfg: ModelConfig) -> None:
        self.cfg = model_cfg
        try:
            import cv2  # noqa: F401
            import numpy as np  # noqa: F401
            import onnxruntime as ort
        except ImportError as exc:
            raise RuntimeError(
                "Real inference requires opencv-python, numpy, and onnxruntime. "
                "Install them via `pip install -r requirements.txt` or pass `--simulate`."
            ) from exc

        sess_opts = ort.SessionOptions()
        sess_opts.intra_op_num_threads = max(1, self.cfg.num_threads)
        sess_opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL

        self.session = ort.InferenceSession(
            self.cfg.path,
            sess_options=sess_opts,
            providers=["CPUExecutionProvider"],
        )
        self.input_name = self.session.get_inputs()[0].name
        logger.info(
            "Loaded ONNX model %s (size=%dx%d, threads=%d)",
            self.cfg.path,
            self.cfg.input_size,
            self.cfg.input_size,
            self.cfg.num_threads,
        )

    def preprocess(self, frame: Any) -> Any:
        import cv2
        import numpy as np

        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        resized = cv2.resize(rgb, (self.cfg.input_size, self.cfg.input_size))
        blob = resized.astype(np.float32) / 255.0
        blob = np.transpose(blob, (2, 0, 1))
        return np.expand_dims(blob, axis=0)

    def infer(self, frame: Any, sequence_id: int) -> FrameResult:
        t0 = time.perf_counter()
        blob = self.preprocess(frame)
        outputs = self.session.run(None, {self.input_name: blob})
        detections = decode_yolov8_output(outputs[0], self.cfg)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return FrameResult(
            sequence_id=sequence_id,
            timestamp=time.time(),
            inference_ms=round(elapsed_ms, 2),
            detections=tuple(detections),
        )


class MockDetector:
    """Deterministic/seeded detector generating realistic tomato crop scenarios."""

    def __init__(self, seed: int = 42, model_cfg: ModelConfig | None = None) -> None:
        self._rng = random.Random(seed)
        self._cfg = model_cfg or ModelConfig()
        self._cycle = 0

    def _box(self, class_id: int, label: str, conf: float) -> Detection:
        x1 = self._rng.uniform(0.05, 0.70)
        y1 = self._rng.uniform(0.05, 0.70)
        w = self._rng.uniform(0.10, 0.22)
        h = self._rng.uniform(0.10, 0.22)
        return Detection(
            class_id=class_id,
            label=label,
            confidence=round(conf, 3),
            x1=round(x1, 3),
            y1=round(y1, 3),
            x2=round(min(0.98, x1 + w), 3),
            y2=round(min(0.98, y1 + h), 3),
        )

    def infer(self, frame: Any, sequence_id: int) -> FrameResult:
        self._cycle += 1
        dets: list[Detection] = []

        # Alternate between healthy stretches and infected clusters to exercise FSM
        phase = self._cycle % 10
        if phase in (4, 5, 6, 7):
            unhealthy_n = self._rng.randint(2, 5)
            healthy_n = self._rng.randint(1, 3)
        else:
            unhealthy_n = 0
            healthy_n = self._rng.randint(3, 5)

        for _ in range(healthy_n):
            dets.append(self._box(0, "HEALTHY", self._rng.uniform(0.62, 0.89)))
        for _ in range(unhealthy_n):
            dets.append(self._box(2, "UNHEALTHY", self._rng.uniform(0.58, 0.92)))
        if self._rng.random() < 0.45:
            dets.append(self._box(1, "RIPED", self._rng.uniform(0.75, 0.94)))
        if self._rng.random() < 0.55:
            dets.append(self._box(3, "UNRIPED", self._rng.uniform(0.70, 0.92)))

        filtered = filter_detections(dets, self._cfg)
        return FrameResult(
            sequence_id=sequence_id,
            timestamp=time.time(),
            inference_ms=round(self._rng.uniform(760.0, 840.0), 1),
            detections=tuple(filtered),
        )

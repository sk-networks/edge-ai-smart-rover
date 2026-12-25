"""Detection post-processing, NMS, and severity-based spray decision logic.

Implements the exact Phase 2 pipeline:
  1. Confidence threshold >= 0.35
  2. Non-Maximum Suppression (IoU 0.45)
  3. Area (0.08%–60%) and aspect-ratio (0.15–6.5) filters
  4. 3-of-5 sliding window confirmation gate
  5. Infection ratio:  p = U / (H + U) * 100%
  6. Variable-rate spray duration:
       T = 1 + 4 * (p - 15) / 85  seconds   (for 15% <= p <= 100%)
"""

from __future__ import annotations

from collections import deque
from typing import Iterable, Sequence

from src.config import ModelConfig, SprayConfig
from src.models import Detection, FrameResult, SprayDecision


def compute_iou(a: Detection, b: Detection) -> float:
    """Compute Intersection-over-Union (IoU) between two normalized bounding boxes."""
    ix1 = max(a.x1, b.x1)
    iy1 = max(a.y1, b.y1)
    ix2 = min(a.x2, b.x2)
    iy2 = min(a.y2, b.y2)

    iw = max(0.0, ix2 - ix1)
    ih = max(0.0, iy2 - iy1)
    inter = iw * ih
    if inter <= 0.0:
        return 0.0

    union = a.area + b.area - inter
    return inter / union if union > 1e-9 else 0.0


def apply_nms(detections: Sequence[Detection], iou_threshold: float = 0.45) -> list[Detection]:
    """Class-aware Non-Maximum Suppression (pure Python, zero extra dependencies)."""
    by_class: dict[int, list[Detection]] = {}
    for det in detections:
        by_class.setdefault(det.class_id, []).append(det)

    kept: list[Detection] = []
    for class_dets in by_class.values():
        sorted_dets = sorted(class_dets, key=lambda d: d.confidence, reverse=True)
        selected: list[Detection] = []
        for candidate in sorted_dets:
            if all(compute_iou(candidate, prev) < iou_threshold for prev in selected):
                selected.append(candidate)
        kept.extend(selected)

    return sorted(kept, key=lambda d: d.confidence, reverse=True)


def filter_detections(
    detections: Iterable[Detection],
    model_cfg: ModelConfig,
) -> list[Detection]:
    """Filter boxes by confidence, normalized area, aspect ratio, then apply NMS."""
    valid: list[Detection] = []
    for det in detections:
        if det.confidence < model_cfg.confidence_threshold:
            continue
        if not (model_cfg.min_box_area_ratio <= det.area <= model_cfg.max_box_area_ratio):
            continue
        if not (model_cfg.min_aspect_ratio <= det.aspect_ratio <= model_cfg.max_aspect_ratio):
            continue
        valid.append(det)
    return apply_nms(valid, iou_threshold=model_cfg.nms_iou_threshold)


def calculate_infection_ratio(unhealthy_count: int, healthy_count: int) -> float:
    """Calculate leaf infection ratio p = U / (H + U) * 100%."""
    total = unhealthy_count + healthy_count
    if total <= 0:
        return 0.0
    return (unhealthy_count / total) * 100.0


def calculate_spray_duration(
    infection_ratio_pct: float,
    cfg: SprayConfig | None = None,
) -> float:
    """Map infection ratio p (%) to variable-rate spray duration T (seconds).

    Formula (default Phase 2 parameters):
        T = 1 + 4 * (p - 15) / 85   for 15 <= p <= 100
        T = 0.0                     for p < 15
    """
    spray_cfg = cfg or SprayConfig()
    p_min = spray_cfg.min_infection_ratio_pct
    if infection_ratio_pct < p_min:
        return 0.0

    p = min(100.0, max(p_min, infection_ratio_pct))
    span_p = 100.0 - p_min
    if span_p <= 0.0:
        return spray_cfg.max_duration_sec

    t = spray_cfg.min_duration_sec + (
        spray_cfg.max_duration_sec - spray_cfg.min_duration_sec
    ) * ((p - p_min) / span_p)
    return round(t, 3)


def format_action_label(should_spray: bool, duration_sec: float, infection_ratio_pct: float) -> str:
    """Generate human-readable action string matching telemetry log format."""
    if not should_spray or duration_sec <= 0.0:
        return "No Spray (Healthy)"
    if infection_ratio_pct >= 65.0:
        return f"Heavy Spray ({duration_sec:.2f}s Relay ON)"
    if infection_ratio_pct >= 35.0:
        return f"Moderate Spray ({duration_sec:.2f}s Relay ON)"
    return f"Light Mist ({duration_sec:.2f}s Relay ON)"


class SeverityWindowEvaluator:
    """Sliding-window 3-of-5 temporal confirmation gate for spray triggering."""

    def __init__(self, cfg: SprayConfig | None = None) -> None:
        self.cfg = cfg or SprayConfig()
        self._history: deque[FrameResult] = deque(maxlen=self.cfg.history_size)
        self._last_seq_id: int | None = None

    def reset(self) -> None:
        """Clear temporal window after a spray/cooldown cycle."""
        self._history.clear()
        self._last_seq_id = None

    def __len__(self) -> int:
        return len(self._history)

    def push(self, result: FrameResult) -> bool:
        """Record a new inference result; ignores duplicate sequence IDs."""
        if self._last_seq_id is not None and result.sequence_id == self._last_seq_id:
            return False
        self._last_seq_id = result.sequence_id
        self._history.append(result)
        return True

    def evaluate(self) -> SprayDecision:
        """Evaluate whether the sliding window warrants triggering variable-rate spray."""
        samples = len(self._history)
        total_healthy = sum(r.healthy_count for r in self._history)
        total_unhealthy = sum(r.unhealthy_count for r in self._history)
        unhealthy_hits = sum(1 for r in self._history if r.unhealthy_count > 0)
        ratio = calculate_infection_ratio(total_unhealthy, total_healthy)

        if samples < self.cfg.min_samples:
            return SprayDecision(
                should_spray=False,
                infection_ratio_pct=round(ratio, 2),
                spray_duration_sec=0.0,
                unhealthy_hits=unhealthy_hits,
                window_samples=samples,
                total_healthy=total_healthy,
                total_unhealthy=total_unhealthy,
                reason=f"Warming up ({samples}/{self.cfg.min_samples} samples)",
                action_label="Monitoring",
            )

        if unhealthy_hits < self.cfg.min_unhealthy_hits:
            return SprayDecision(
                should_spray=False,
                infection_ratio_pct=round(ratio, 2),
                spray_duration_sec=0.0,
                unhealthy_hits=unhealthy_hits,
                window_samples=samples,
                total_healthy=total_healthy,
                total_unhealthy=total_unhealthy,
                reason=(
                    f"Confirmation gate not met "
                    f"({unhealthy_hits}/{self.cfg.min_unhealthy_hits} unhealthy frames)"
                ),
                action_label="No Spray (Monitoring)",
            )

        if ratio < self.cfg.min_infection_ratio_pct:
            return SprayDecision(
                should_spray=False,
                infection_ratio_pct=round(ratio, 2),
                spray_duration_sec=0.0,
                unhealthy_hits=unhealthy_hits,
                window_samples=samples,
                total_healthy=total_healthy,
                total_unhealthy=total_unhealthy,
                reason=(
                    f"Ratio {ratio:.1f}% below threshold "
                    f"({self.cfg.min_infection_ratio_pct:.1f}%)"
                ),
                action_label="No Spray (Below Threshold)",
            )

        duration = calculate_spray_duration(ratio, self.cfg)
        return SprayDecision(
            should_spray=True,
            infection_ratio_pct=round(ratio, 2),
            spray_duration_sec=duration,
            unhealthy_hits=unhealthy_hits,
            window_samples=samples,
            total_healthy=total_healthy,
            total_unhealthy=total_unhealthy,
            reason=(
                f"Triggered: {unhealthy_hits}/{samples} unhealthy frames, "
                f"p={ratio:.1f}%, T={duration:.2f}s"
            ),
            action_label=format_action_label(True, duration, ratio),
        )

    def window_fruit_flags(self) -> tuple[bool, bool]:
        """Return (riped_detected, unriped_detected) across the current window."""
        riped = any(r.riped_count > 0 for r in self._history)
        unriped = any(r.unriped_count > 0 for r in self._history)
        return riped, unriped

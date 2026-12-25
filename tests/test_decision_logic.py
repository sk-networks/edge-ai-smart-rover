"""Unit tests for detection filtering, NMS, and severity-based spray logic."""

import pytest

from src.config import ModelConfig, SprayConfig
from src.decision_logic import (
    SeverityWindowEvaluator,
    apply_nms,
    calculate_infection_ratio,
    calculate_spray_duration,
    compute_iou,
    filter_detections,
)
from src.models import Detection, FrameResult


def _det(class_id: int, label: str, conf: float = 0.8, x1=0.1, y1=0.1, x2=0.3, y2=0.3) -> Detection:
    return Detection(class_id=class_id, label=label, confidence=conf, x1=x1, y1=y1, x2=x2, y2=y2)


def test_iou_identical_and_disjoint():
    a = _det(0, "HEALTHY", x1=0.1, y1=0.1, x2=0.3, y2=0.3)
    b = _det(0, "HEALTHY", x1=0.5, y1=0.5, x2=0.7, y2=0.7)
    assert compute_iou(a, a) == pytest.approx(1.0)
    assert compute_iou(a, b) == pytest.approx(0.0)


def test_nms_suppresses_overlapping_same_class_only():
    high = _det(2, "UNHEALTHY", conf=0.90, x1=0.10, y1=0.10, x2=0.30, y2=0.30)
    low_same = _det(2, "UNHEALTHY", conf=0.70, x1=0.11, y1=0.11, x2=0.31, y2=0.31)
    other_class = _det(0, "HEALTHY", conf=0.80, x1=0.11, y1=0.11, x2=0.31, y2=0.31)
    kept = apply_nms([low_same, high, other_class], iou_threshold=0.45)
    assert len(kept) == 2
    assert kept[0].confidence == 0.90
    assert kept[1].label == "HEALTHY"


def test_filter_detections_removes_tiny_huge_and_low_conf():
    cfg = ModelConfig()
    valid = _det(0, "HEALTHY", conf=0.60, x1=0.1, y1=0.1, x2=0.25, y2=0.25)
    low_conf = _det(0, "HEALTHY", conf=0.20, x1=0.4, y1=0.4, x2=0.55, y2=0.55)
    tiny = _det(0, "HEALTHY", conf=0.90, x1=0.0, y1=0.0, x2=0.01, y2=0.01)
    huge = _det(0, "HEALTHY", conf=0.90, x1=0.0, y1=0.0, x2=0.95, y2=0.95)
    bad_aspect = _det(0, "HEALTHY", conf=0.90, x1=0.0, y1=0.0, x2=0.80, y2=0.05)

    kept = filter_detections([valid, low_conf, tiny, huge, bad_aspect], cfg)
    assert kept == [valid]


def test_infection_ratio_and_spray_duration_formula():
    assert calculate_infection_ratio(0, 0) == 0.0
    assert calculate_infection_ratio(1, 1) == pytest.approx(50.0)
    assert calculate_infection_ratio(3, 1) == pytest.approx(75.0)

    cfg = SprayConfig()
    assert calculate_spray_duration(14.9, cfg) == 0.0
    assert calculate_spray_duration(15.0, cfg) == pytest.approx(1.0, abs=0.01)
    assert calculate_spray_duration(50.0, cfg) == pytest.approx(2.647, abs=0.01)
    assert calculate_spray_duration(100.0, cfg) == pytest.approx(5.0, abs=0.01)


def test_sliding_window_three_of_five_gate():
    evaluator = SeverityWindowEvaluator(SprayConfig())
    # Warm-up frames (only 2 samples) -> must NOT trigger
    assert evaluator.push(FrameResult(1, 0.0, 800, (_det(2, "UNHEALTHY"),)))
    assert not evaluator.evaluate().should_spray
    assert not evaluator.push(FrameResult(1, 0.1, 800, (_det(2, "UNHEALTHY"),)))  # duplicate ignored

    assert evaluator.push(FrameResult(2, 0.8, 800, (_det(2, "UNHEALTHY"),)))
    assert not evaluator.evaluate().should_spray

    # 3rd unhealthy frame triggers!
    assert evaluator.push(FrameResult(3, 1.6, 800, (_det(2, "UNHEALTHY"), _det(0, "HEALTHY"))))
    decision = evaluator.evaluate()
    assert decision.should_spray is True
    assert decision.unhealthy_hits == 3
    assert decision.infection_ratio_pct == pytest.approx(75.0)
    assert decision.spray_duration_sec > 3.5

    evaluator.reset()
    assert len(evaluator) == 0

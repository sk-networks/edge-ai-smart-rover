"""Unit tests for the non-blocking RoverStateMachine FSM."""

from src.config import MotionConfig, SprayConfig
from src.decision_logic import SeverityWindowEvaluator
from src.models import Detection, FrameResult, RoverState
from src.state_machine import RoverStateMachine


def _unhealthy_frame(seq: int, t: float) -> FrameResult:
    return FrameResult(
        sequence_id=seq,
        timestamp=t,
        inference_ms=800.0,
        detections=(
            Detection(2, "UNHEALTHY", 0.85, 0.1, 0.1, 0.3, 0.3),
            Detection(1, "RIPED", 0.90, 0.4, 0.4, 0.55, 0.55),
        ),
    )


def test_full_drive_stop_spray_cooldown_cycle():
    events = []
    motion = MotionConfig(stop_settle_sec=0.3, cooldown_sec=2.0)
    evaluator = SeverityWindowEvaluator(SprayConfig())
    fsm = RoverStateMachine(
        motion,
        evaluator,
        on_spray_complete=lambda dec, flags: events.append((dec, flags)),
    )
    fsm.start(now=0.0)
    assert fsm.state == RoverState.DRIVING
    assert fsm.motors_enabled is True
    assert fsm.pump_enabled is False

    # Push 3 unhealthy frames to pass 3-of-5 gate (ratio = 100% -> T = 5.0 s)
    fsm.step(0.8, _unhealthy_frame(1, 0.8))
    fsm.step(1.6, _unhealthy_frame(2, 1.6))
    r3 = fsm.step(2.4, _unhealthy_frame(3, 2.4))
    assert r3.state_changed is True
    assert fsm.state == RoverState.STOPPING
    assert fsm.is_detection_paused is True
    assert fsm.motors_enabled is False

    # Before settle time ends -> still STOPPING
    fsm.step(2.6, None)
    assert fsm.state == RoverState.STOPPING

    # At 0.3 s settle -> enter SPRAYING
    r_spray = fsm.step(2.71, None)
    assert r_spray.current_state == RoverState.SPRAYING
    assert fsm.pump_enabled is True

    # After 5.0 s spray -> enter COOLDOWN and fire telemetry callback
    r_cool = fsm.step(7.72, None)
    assert r_cool.current_state == RoverState.COOLDOWN
    assert r_cool.spray_completed is True
    assert fsm.total_sprays == 1
    assert len(events) == 1
    assert events[0][1] == (True, False)  # (riped_detected, unriped_detected)

    # After 2.0 s cooldown -> return to DRIVING with empty sliding window
    r_drive = fsm.step(9.73, None)
    assert r_drive.current_state == RoverState.DRIVING
    assert fsm.is_detection_paused is False
    assert len(evaluator) == 0

"""Non-blocking rover control finite state machine (FSM).

Transitions (matching Phase 2 runtime slide):
    DRIVING  --[3-of-5 unhealthy & p >= 15%]--> STOPPING
    STOPPING --[0.3 s settle]-----------------> SPRAYING
    SPRAYING --[T = 1.0..5.0 s elapsed]-------> COOLDOWN
    COOLDOWN --[2.0 s elapsed; reset window]--> DRIVING
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from src.config import MotionConfig
from src.decision_logic import SeverityWindowEvaluator
from src.models import FrameResult, RoverState, SprayDecision


@dataclass(frozen=True)
class StepReport:
    """Immutable snapshot returned on every FSM tick for logging/testing."""

    previous_state: RoverState
    current_state: RoverState
    state_changed: bool
    decision: SprayDecision | None
    spray_completed: bool
    spray_duration_sec: float


class RoverStateMachine:
    """Deterministic, testable state machine controlling drive, stop, spray, and cooldown."""

    def __init__(
        self,
        motion_cfg: MotionConfig,
        evaluator: SeverityWindowEvaluator,
        on_spray_complete: Callable[[SprayDecision, tuple[bool, bool]], None] | None = None,
    ) -> None:
        self.motion_cfg = motion_cfg
        self.evaluator = evaluator
        self.on_spray_complete = on_spray_complete

        self.state: RoverState = RoverState.DRIVING
        self._state_entered_at: float = 0.0
        self._active_decision: SprayDecision | None = None
        self._active_fruit_flags: tuple[bool, bool] = (False, False)
        self.total_sprays: int = 0
        self.total_spray_time_sec: float = 0.0

    def start(self, now: float) -> None:
        """Initialize the FSM in DRIVING state at timestamp `now`."""
        self.state = RoverState.DRIVING
        self._state_entered_at = now
        self._active_decision = None
        self.evaluator.reset()

    @property
    def is_detection_paused(self) -> bool:
        """Detection worker pauses during STOPPING/SPRAYING/COOLDOWN to avoid self-triggers."""
        return self.state in (RoverState.STOPPING, RoverState.SPRAYING, RoverState.COOLDOWN)

    @property
    def motors_enabled(self) -> bool:
        return self.state == RoverState.DRIVING

    @property
    def pump_enabled(self) -> bool:
        return self.state == RoverState.SPRAYING

    def _enter(self, new_state: RoverState, now: float) -> None:
        self.state = new_state
        self._state_entered_at = now

    def step(self, now: float, latest_result: FrameResult | None = None) -> StepReport:
        """Advance the state machine by one non-blocking tick."""
        prev = self.state
        elapsed = max(0.0, now - self._state_entered_at)
        decision: SprayDecision | None = None
        spray_completed = False
        spray_duration = 0.0

        if self.state == RoverState.DRIVING:
            if latest_result is not None and self.evaluator.push(latest_result):
                decision = self.evaluator.evaluate()
                if decision.should_spray:
                    self._active_decision = decision
                    self._active_fruit_flags = self.evaluator.window_fruit_flags()
                    self._enter(RoverState.STOPPING, now)

        elif self.state == RoverState.STOPPING:
            if elapsed >= self.motion_cfg.stop_settle_sec:
                self._enter(RoverState.SPRAYING, now)

        elif self.state == RoverState.SPRAYING:
            target = self._active_decision.spray_duration_sec if self._active_decision else 0.0
            if elapsed >= target:
                spray_completed = True
                spray_duration = target
                self.total_sprays += 1
                self.total_spray_time_sec += target
                if self.on_spray_complete and self._active_decision is not None:
                    self.on_spray_complete(self._active_decision, self._active_fruit_flags)
                self._enter(RoverState.COOLDOWN, now)

        elif self.state == RoverState.COOLDOWN:
            if elapsed >= self.motion_cfg.cooldown_sec:
                self.evaluator.reset()
                self._active_decision = None
                self._active_fruit_flags = (False, False)
                self._enter(RoverState.DRIVING, now)

        return StepReport(
            previous_state=prev,
            current_state=self.state,
            state_changed=(self.state != prev),
            decision=decision or self._active_decision,
            spray_completed=spray_completed,
            spray_duration_sec=spray_duration,
        )

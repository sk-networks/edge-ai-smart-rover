"""CLI entry point for the Edge-AI Powered Smart Rover control stack.

Examples:
    # Run safely on any laptop (no Raspberry Pi / camera required):
    python -m src.main --simulate --max-steps 80

    # Run on Raspberry Pi 4B / 5 with real YOLOv8 ONNX model and GPIO:
    python -m src.main --config config/config.yaml --model models/best.onnx
"""

from __future__ import annotations

import argparse
import logging
import signal
import sys
import time

from src.config import load_config
from src.decision_logic import SeverityWindowEvaluator
from src.detector import DetectorBackend, MockDetector, Yolov8OnnxDetector
from src.hardware import HardwareInterface, MockHardware, RaspberryPiHardware
from src.models import RoverState, SprayDecision
from src.state_machine import RoverStateMachine
from src.telemetry import TelemetryLogger
from src.threads import CameraThread, DetectionWorker, SharedState, TelemetryThread

logger = logging.getLogger("smart_rover")


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="smart-rover",
        description="Autonomous 6WD Edge-AI Smart Rover for Variable-Rate Spraying",
    )
    parser.add_argument("--config", default="config/config.yaml", help="Path to YAML config file")
    parser.add_argument("--model", default=None, help="Override path to YOLOv8 ONNX model")
    parser.add_argument("--camera", type=int, default=None, help="Override USB camera index")
    parser.add_argument("--row-id", default=None, help="Initial crop row ID (e.g. 'Row 1')")
    parser.add_argument(
        "--simulate",
        action="store_true",
        help="Run with MockHardware & MockDetector (safe on any laptop without GPIO/camera)",
    )
    parser.add_argument(
        "--max-steps",
        type=int,
        default=0,
        help="Stop after N control-loop iterations (0 = run continuously until Ctrl+C)",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=("DEBUG", "INFO", "WARNING", "ERROR"),
        help="Logging verbosity",
    )
    return parser


def run_rover(args: argparse.Namespace) -> int:
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%H:%M:%S",
    )

    cfg = load_config(args.config)
    if args.model is not None:
        cfg.model.path = args.model
    if args.camera is not None:
        cfg.camera.device_index = args.camera
    if args.row_id is not None:
        cfg.telemetry.default_row_id = args.row_id

    if args.simulate:
        # Speed up settle/cooldown only slightly? Keep realistic ratios so logs match Phase 2.
        cfg.motion.stop_settle_sec = 0.2
        cfg.motion.cooldown_sec = 0.5
        cfg.spray.min_duration_sec = 0.3
        cfg.spray.max_duration_sec = 1.0
        cfg.motion.control_loop_sleep_sec = 0.05
        cfg.telemetry.poll_interval_sec = 0.25

    hardware: HardwareInterface = (
        MockHardware()
        if args.simulate
        else RaspberryPiHardware(cfg.gpio, cfg.motion, cfg.spray)
    )
    detector: DetectorBackend = (
        MockDetector(model_cfg=cfg.model) if args.simulate else Yolov8OnnxDetector(cfg.model)
    )
    telemetry = TelemetryLogger(cfg.telemetry, row_id=cfg.telemetry.default_row_id)

    def _on_spray_complete(decision: SprayDecision, fruit_flags: tuple[bool, bool]) -> None:
        riped, unriped = fruit_flags
        entry = telemetry.build_record(
            infection_severity_pct=decision.infection_ratio_pct,
            action_taken=decision.action_label,
            riped_detected=riped,
            unriped_detected=unriped,
        )
        telemetry.record(entry)
        logger.info(
            "TELEMETRY LOGGED | %s %s | p=%.1f%% | %s | Soil=%.1f%% Temp=%.1fC RH=%.1f%%",
            entry.crop_row_id,
            entry.plant_stop_id,
            entry.infection_severity_pct,
            entry.action_taken,
            entry.soil_moisture_pct,
            entry.temperature_c,
            entry.humidity_pct,
        )

    evaluator = SeverityWindowEvaluator(cfg.spray)
    fsm = RoverStateMachine(cfg.motion, evaluator, on_spray_complete=_on_spray_complete)
    shared = SharedState()

    def _handle_signal(signum, _frame):
        logger.info("Received signal %d — shutting down safely...", signum)
        shared.stop_event.set()

    signal.signal(signal.SIGINT, _handle_signal)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _handle_signal)

    hardware.setup()
    cam_thread = CameraThread(shared, cfg.camera, simulate=args.simulate)
    det_thread = DetectionWorker(shared, detector, simulate=args.simulate)
    tel_thread = TelemetryThread(shared, hardware, telemetry, cfg.telemetry.poll_interval_sec)

    mode_label = "SIMULATION" if args.simulate else "RASPBERRY PI HARDWARE"
    logger.info("Starting Edge-AI Smart Rover [%s] | Row=%s", mode_label, telemetry.crop_row_id)

    cam_thread.start()
    det_thread.start()
    if cfg.telemetry.enabled:
        tel_thread.start()

    fsm.start(time.monotonic())
    hardware.set_drive(cfg.motion.drive_duty_cycle)
    steps = 0

    try:
        while not shared.stop_event.is_set():
            steps += 1
            now = time.monotonic()
            latest = shared.get_result()
            report = fsm.step(now, latest)

            if report.state_changed:
                logger.info(
                    "FSM: %s -> %s%s",
                    report.previous_state.value,
                    report.current_state.value,
                    f" | {report.decision.reason}" if report.decision else "",
                )
                if report.current_state == RoverState.DRIVING:
                    shared.detection_paused.clear()
                    hardware.set_pump(False)
                    hardware.set_drive(cfg.motion.drive_duty_cycle)
                elif report.current_state == RoverState.STOPPING:
                    shared.detection_paused.set()
                    hardware.stop_motors()
                    hardware.set_pump(False)
                elif report.current_state == RoverState.SPRAYING:
                    hardware.stop_motors()
                    hardware.set_pump(True)
                elif report.current_state == RoverState.COOLDOWN:
                    hardware.stop_motors()
                    hardware.set_pump(False)

            if args.max_steps > 0 and steps >= args.max_steps:
                logger.info(
                    "Reached max-steps=%d (sprays=%d, total_spray_s=%.2f)",
                    args.max_steps,
                    fsm.total_sprays,
                    fsm.total_spray_time_sec,
                )
                break

            time.sleep(cfg.motion.control_loop_sleep_sec)
    finally:
        shared.stop_event.set()
        hardware.cleanup()
        cam_thread.join(timeout=1.5)
        det_thread.join(timeout=1.5)
        if cfg.telemetry.enabled:
            tel_thread.join(timeout=1.5)
        logger.info("Smart Rover stopped safely.")

    return 0


def main() -> int:
    parser = build_arg_parser()
    args = parser.parse_args()
    return run_rover(args)


if __name__ == "__main__":
    sys.exit(main())

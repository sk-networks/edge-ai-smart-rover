# Changelog

All notable changes to the Edge-AI Powered Smart Rover project are documented in this file.

## [1.0.0] - 2026-12-25

### Added
- Full modular Edge-AI rover codebase (`src/`) matching the Phase 2 Raspberry Pi 4B + YOLOv8 ONNX Runtime architecture.
- Three-thread runtime (`CameraThread`, `DetectionWorker`, `TelemetryThread`) with lock-protected single-slot frame handoff.
- Exact Phase 2 severity-based spraying logic (`3-of-5` temporal confirmation gate, `p = U / (H + U) * 100%`, `T = 1 + 4 * (p - 15) / 85` seconds).
- Non-blocking `RoverStateMachine` (`DRIVING → STOPPING → SPRAYING → COOLDOWN → DRIVING`).
- Hardware abstraction layer (`RaspberryPiHardware` + `MockHardware` for `--simulate` laptop mode).
- Local CSV telemetry logger, offline JSONL retry queue, and Google Sheets sync (`src/telemetry.py`).
- **AGRI VISION** responsive web dashboard (`dashboard/`) with filters, dark mode, English/Kannada toggle, alerts, CSV export, Print-to-PDF, and optional live API server.
- YOLOv8 training, ONNX export, and evaluation pipeline (`training/`).
- Unit test suite (`tests/`) and GitHub Actions CI workflow (`.github/workflows/ci.yml`).
- Complete documentation suite: `README.md`, `docs/ARCHITECTURE.md`, `docs/HARDWARE_SETUP.md`, `docs/GOOGLE_SHEETS_SETUP.md`, `docs/GITHUB_GUIDE.md`.
- Optimized visual assets, hero banner, real prototype photo, evaluation plots, and vector `docs/images/gpio-pinout.svg`.

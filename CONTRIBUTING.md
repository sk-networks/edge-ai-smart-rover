# Contributing to Edge-AI Powered Smart Rover

Thanks for helping improve this project!

## Development Setup

1. Fork and clone the repository.
2. Create a virtual environment and install dev dependencies:
   ```bash
   python -m venv .venv
   pip install -r requirements-dev.txt PyYAML
   ```
3. Run the test suite and simulation check before opening a pull request:
   ```bash
   pytest -v
   python -m src.main --simulate --max-steps 40
   ```

## Guidelines

- Keep all secrets (`.env`, `config/google_credentials.json`) and large binaries (`*.pt`, `*.onnx`, `datasets/`, `*.mp4`, `*.pptx`) out of Git commits.
- Use feature branches (`feat/...`, `fix/...`, `docs/...`) and Conventional Commit messages.
- Include unit tests for any changes to `src/decision_logic.py`, `src/state_machine.py`, or `src/telemetry.py`.
- Update `docs/` and `README.md` if you change GPIO pin mappings, config keys, or telemetry schemas.

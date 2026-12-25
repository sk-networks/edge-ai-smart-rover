# System Architecture & Engineering Design

This document captures the complete software, hardware, control, and telemetry architecture of the **Edge-AI Powered Smart Rover for Variable-Rate Spraying and Crop Health Monitoring**.

---

## 1. Design Philosophy

The rover uses a **Centralized Edge-Computing Architecture**: a single Raspberry Pi 4B handles high-level YOLOv8 ONNX inference, deterministic actuator control, and asynchronous cloud telemetry — eliminating cloud latency and tethered laptop dependencies in remote agricultural fields.

### Core Architectural Principles

- **Zero backlog latency:** The camera thread overwrites a single latest-frame slot instead of growing a queue. Slow ML inference never stalls frame capture or motor safety cutoffs.
- **Deterministic safety:** The finite state machine (FSM) ticks every `5 ms` using non-blocking reads and pauses inference during spraying/cooldown so spray mist or stopped frames never re-trigger the pump.
- **Hardware abstraction:** Identical control, decision, and telemetry code runs under `MockHardware`/`MockDetector` (`--simulate`) on laptops and CI, and under `RaspberryPiHardware`/`Yolov8OnnxDetector` on the field rover.
- **Offline-first telemetry:** Every monitoring stop writes immediately to `logs/telemetry_local.csv`. If Wi-Fi drops, Google Sheets rows are queued to `logs/telemetry_queue.jsonl` and retried later.

---

## 2. Three-Thread Concurrency Model (Raspberry Pi 4B)

Raspberry Pi 4B provides **4× Cortex-A72 CPU cores**. Work is partitioned as follows:

| Thread | Core Budget | Rate / Timing | Responsibility |
| --- | --- | --- | --- |
| `CameraThread` | Shared w/ Control (1 core) | Up to `30 fps` | `cap.read()` → overwrites single-slot `SharedState._latest_frame` |
| `DetectionWorker` | `3 cores` (`intra_op_num_threads=3`) | `~0.8 s/frame` (`≈1.25 results/s`) | Preprocesses `BGR→RGB`, resizes `640×640`, runs ONNX Runtime, filters + NMS, writes lock-protected `FrameResult` |
| `Main / Control Loop` | Shared w/ Camera (1 core) | `5 ms` sleep (`~200 Hz`) | Reads latest result without blocking, drives `RoverStateMachine`, updates L298N PWM & relay |
| `TelemetryThread` | Background I/O | `2 s` sensor poll | Samples DHT11/DHT22 + Soil DO, averages readings, logs per-stop records to CSV & Google Sheets |

```mermaid
sequenceDiagram
    participant C as CameraThread
    participant S as SharedState
    participant D as DetectionWorker
    participant M as Main Control FSM
    participant H as GPIO / Pump / Motors

    C->>S: set_frame(latest_frame) [30 fps]
    D->>S: get_frame()
    D->>D: YOLOv8 ONNX (~800 ms) + NMS + filter
    D->>S: set_result(FrameResult, seq)
    M->>S: get_result() [non-blocking, 5 ms]
    M->>M: 3-of-5 window gate & p = U/(H+U)*100
    M->>S: detection_paused.set()
    M->>H: stop_motors() [0.3 s settle]
    M->>H: set_pump(True) [T = 1.0–5.0 s]
    M->>H: set_pump(False) [2.0 s cooldown]
    M->>M: evaluator.reset()
    M->>S: detection_paused.clear()
    M->>H: set_drive(40% PWM)
```

---

## 3. Finite State Machine (FSM) Timing Budget

| State | Motors (L298N) | Pump (Relay) | Detection Worker | Exit Condition |
| --- | :---: | :---: | :---: | --- |
| `DRIVING` | ON (`40%` @ `1 kHz`) | OFF | Active | `≥3` window samples, `≥3` unhealthy frames, `p ≥ 15%` |
| `STOPPING` | OFF | OFF | Paused | `0.3 s` chassis settle elapsed |
| `SPRAYING` | OFF | ON | Paused | Variable duration `T ∈ [1.0, 5.0] s` elapsed |
| `COOLDOWN` | OFF | OFF | Paused | `2.0 s` post-spray dwell elapsed → reset sliding window |

- **Earliest first trigger:** `~2.4 s` (`3 × 0.8 s` inference cycles).
- **Stop-to-restart cycle:** `0.3 + T + 2.0` = **`3.3 s` (min)** to **`7.3 s` (max)**.

---

## 4. Detection Post-Processing & Variable-Rate Dose Math

1. **Preprocessing:** `BGR → RGB`, resize to `640×640`, scale pixel values to `[0.0, 1.0]`, NCHW float32 tensor.
2. **Decode:** Ultralytics YOLOv8 output `(1, 4+C, N)` decoded to normalized `[x1, y1, x2, y2]` boxes.
3. **Filtering:**
   - Confidence `≥ 0.35`
   - Box area ratio in `[0.0008, 0.60]` (`0.08%–60%` of frame)
   - Aspect ratio `w / h` in `[0.15, 6.5]`
   - Class-aware Non-Maximum Suppression (`IoU = 0.45`)
4. **Severity Calculation:**
   $$p = \frac{\sum U}{\sum (H + U)} \times 100\%$$
   summed across the last `5` valid inference frames.
5. **Linear Dose Mapping:**
   $$T = 1 + 4 \times \frac{p - 15}{85} \quad (15\% \le p \le 100\%)$$

| Infection Ratio `p` | Spray Time `T` | Action Label |
| :---: | :---: | --- |
| `< 15%` | `0.00 s` | No Spray (Below Threshold) |
| `15%` | `1.00 s` | Light Mist |
| `35%` | `1.94 s` | Moderate Spray |
| `50%` | `2.65 s` | Moderate Spray |
| `65%` | `3.35 s` | Heavy Spray |
| `100%` | `5.00 s` | Heavy Spray |

---

## 5. Telemetry Schema

Exact 10-column schema shared between `src/telemetry.py`, Google Sheets, `logs/telemetry_local.csv`, and `dashboard/`:

| # | Column Name | Example |
| :---: | --- | --- |
| 1 | `Timestamp` | `2026-08-28 08:15:22` |
| 2 | `Crop Row ID` | `Row 1` |
| 3 | `Plant Stop ID` | `Stop 2` |
| 4 | `Soil Moisture (%)` | `42%` |
| 5 | `Temperature (C)` | `28.5` |
| 6 | `Humidity (%)` | `65%` |
| 7 | `Riped Fruits Detected` | `Yes` / `No` |
| 8 | `Unriped Fruits Detected` | `Yes` / `No` |
| 9 | `Infection Severity (%)` | `75%` |
| 10 | `Action Taken` | `Heavy Spray (3.82s Relay ON)` |

---

## 6. Known Limitations & Phase 3 Engineering Roadmap

1. **Background false positives:** Non-plant green/leaf-like objects can trigger `HEALTHY`/`UNHEALTHY` boxes. *Mitigation:* add negative background images during training + mount ultrasonic/proximity plant gate.
2. **Inference-to-spray spatial lag:** `~0.8 s` CPU inference means the rover moves slightly past the leaf before halting. *Mitigation:* INT8 quantization, Jetson Orin Nano TensorRT upgrade, and wheel encoder nozzle-offset delay.
3. **Binary relay dosing vs. true pressure modulation:** Current hardware uses relay ON-time dosing (`mode: "relay"`). *Mitigation:* swap relay for a logic-level MOSFET (`mode: "mosfet"`, already supported in `src/hardware.py`) for continuous PWM pump pressure control.
4. **Autonomous headland turning:** Add magnetometer/IMU (`QMC5883L` / `MPU6050`) to automatically increment `Crop Row ID` on U-turns.
5. **Dry-run & low-battery protection:** Add ADS1115 / MCP3008 ADC for analog battery voltage divider and ultrasonic tank-level cutoff.

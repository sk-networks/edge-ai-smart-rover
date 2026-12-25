<div align="center">

<img src="docs/images/hero-banner.jpg" alt="Edge-AI Powered Smart Rover Hero Banner" width="100%" />

# Edge-AI Powered Smart Rover for Variable-Rate Spraying & Crop Health Monitoring

**Autonomous 6WD precision-agriculture rover powered by Raspberry Pi 4B, YOLOv8 ONNX Runtime, Severity-Based Variable-Rate Spraying, and the AGRI VISION Cloud Dashboard.**

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![YOLOv8 ONNX](https://img.shields.io/badge/AI-YOLOv8%20ONNX%20Runtime-00A67E?logo=onnx&logoColor=white)](https://onnxruntime.ai/)
[![Hardware](https://img.shields.io/badge/Hardware-Raspberry%20Pi%204B%20%7C%206WD-C51A4A?logo=raspberrypi&logoColor=white)](https://www.raspberrypi.com/)
[![CI](https://img.shields.io/badge/CI-GitHub%20Actions-2088FF?logo=githubactions&logoColor=white)](.github/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

[Overview](#-overview) •
[Live Prototype](#-working-prototype) •
[System Architecture](#-system-architecture) •
[Decision Logic](#-severity-based-spraying-logic) •
[Quickstart](#-quickstart) •
[Model Results](#-model-training--results) •
[AGRI VISION Dashboard](#-agri-vision-web-dashboard) •
[GitHub Guide](docs/GITHUB_GUIDE.md)

</div>

---

## 🌱 Overview

Conventional agricultural pest management relies on **blanket spraying**, applying agrochemicals uniformly regardless of infection presence. Up to **50% of sprayed chemicals** can be wasted as runoff or drift — increasing costs, degrading soil health, and exposing farm workers to hazardous toxins.

This project delivers a **self-contained, offline-capable Edge-AI Smart Rover** that:

- **Sees locally without cloud dependency** — runs **YOLOv8 (`640×640` ONNX Runtime)** directly on a **Raspberry Pi 4B** (3 CPU cores dedicated to inference, 1 core reserved for capture & control).
- **Detects both health and ripeness** across 4 classes: `HEALTHY`, `UNHEALTHY`, `RIPED`, and `UNRIPED`.
- **Sprays proportionally to infection severity** — uses a **3-of-5 temporal confirmation gate** and calculates variable relay ON-time `T = 1 + 4 × (p − 15) ÷ 85` seconds (`1.0 s` to `5.0 s`).
- **Logs row-wise IoT telemetry** — polls DHT11/DHT22 (temperature & humidity) and digital soil moisture every `2 s`, uploading `30 s` / per-stop records to **Google Sheets** over Wi-Fi (with offline CSV + JSONL queueing when disconnected).
- **Visualizes field health in AGRI VISION** — a mobile-first dashboard supporting filters, dark mode, **English / Kannada (`EN`/`KN`)** toggle, alerts, CSV export, and printable PDF reports.

<p align="center">
  <img src="docs/images/field-motivation.jpg" alt="Real-world tomato farm blanket spraying motivation" width="92%" />
  <br />
  <sub><em>Field motivation: manual blanket spraying and chemical waste observed in tomato crop rows.</em></sub>
</p>

---

## 🤖 Working Prototype

<p align="center">
  <img src="docs/images/rover-prototype.jpg" alt="6WD Smart Rover Prototype Running Live YOLOv8 Detection" width="82%" />
  <br />
  <sub><em>6WD rocker-bogie rover prototype running live YOLOv8 crop health & ripeness detection on the onboard display.</em></sub>
</p>

---

## ✨ Key Features

| Capability | Specification |
| --- | --- |
| **Platform** | 6WD DC gear motor chassis, rocker-bogie suspension, L298N dual H-bridge (`1 kHz` PWM @ `40%` drive duty) |
| **Edge Compute** | Raspberry Pi 4B (4 GB / 8 GB) — compatible with Raspberry Pi 5 / Jetson Nano |
| **Vision Model** | YOLOv8n exported to ONNX (`640×640`, 4 classes: `HEALTHY`, `RIPED`, `UNRIPED`, `UNHEALTHY`) |
| **Inference Rate** | ~`0.8 s/frame` (`≈ 1.25 results/s`) on 3 Cortex-A72 cores; camera capture runs independently up to `30 fps` |
| **Spraying Control** | Non-blocking FSM (`DRIVING → STOPPING → SPRAYING → COOLDOWN → DRIVING`); variable `1.0–5.0 s` relay dose (MOSFET PWM upgrade supported) |
| **Environmental Sensors** | DHT11 / DHT22 (temperature & humidity) + digital Soil Moisture module (`3.3V` safe logic) |
| **Cloud Telemetry** | Asynchronous Google Sheets logging with automatic local CSV (`logs/telemetry_local.csv`) & offline JSONL retry queue |
| **Web Dashboard** | **AGRI VISION** — zero-build static web app (`Dashboard`, `Crop Monitoring`, `Alerts`, `Reports`) + optional live Python API server |
| **Laptop Simulation** | Full `--simulate` mode with `MockHardware` + `MockDetector` so anyone can run & test without a Raspberry Pi |

---

## 🏗 System Architecture

```mermaid
flowchart LR
    subgraph SENSORS["Input Modules & Sensors"]
        CAM["USB Web Camera<br/>640×480 @ 30 fps"]
        DHT["DHT11 / DHT22<br/>Temp & Humidity"]
        SOIL["Soil Moisture DO<br/>(3.3V Digital)"]
    end

    subgraph PI["Raspberry Pi 4B — 3-Thread Runtime"]
        T1["CameraThread<br/>Single-slot latest frame"]
        T2["DetectionWorker<br/>YOLOv8 ONNX (3 cores)"]
        FSM["Main Control Loop<br/>5 ms FSM tick (1 core)"]
        T3["TelemetryThread<br/>2 s poll • offline queue"]
        T1 --> T2 --> FSM
        DHT --> T3
        SOIL --> T3
    end

    subgraph ACT["Actuation"]
        L298N["L298N Driver<br/>6WD DC Motors (1 kHz PWM)"]
        RELAY["5V Relay Module<br/>DC Spray Pump (1–5 s)"]
    end

    subgraph CLOUD["Monitoring & Analytics"]
        CSV["Local CSV + JSONL Queue"]
        GS["Google Sheets API"]
        UI["AGRI VISION Dashboard<br/>EN / KN • Alerts • PDF/CSV"]
        GS --> UI
    end

    CAM --> T1
    FSM --> L298N
    FSM --> RELAY
    T3 --> CSV
    T3 --> GS
```

### Block Diagram & Concurrency Design

| Block Diagram | 3-Thread Software Architecture |
| :---: | :---: |
| <img src="docs/images/block-diagram.png" alt="Project Block Diagram" width="100%" /> | <img src="docs/images/software-architecture.png" alt="Three-Thread Software Architecture" width="100%" /> |

> Full deep-dive design (timing budgets, power tree, failure modes, and Phase 3 roadmap): **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)**

---

## 🔌 Hardware Wiring & Bill of Materials

| Circuit Diagram (Prototype) | Clean Raspberry Pi 4B Power & GPIO Pinout |
| :---: | :---: |
| <img src="docs/images/circuit-diagram.png" alt="Circuit Diagram" width="100%" /> | <img src="docs/images/gpio-pinout.svg" alt="GPIO Pinout Diagram" width="100%" /> |

### BCM Pinout Summary

| Component | Signal | Raspberry Pi BCM Pin | Physical Pin | Notes |
| --- | --- | :---: | :---: | --- |
| L298N Left Bank | `ENA` (PWM) / `IN1` / `IN2` | `12` / `23` / `24` | `32` / `16` / `18` | `1 kHz` PWM controls wheel speed |
| L298N Right Bank | `ENB` (PWM) / `IN3` / `IN4` | `13` / `27` / `22` | `33` / `13` / `15` | Remove L298N 5V jumper when using Buck |
| 5V Relay / Pump | `IN` | `18` | `12` | `1.0–5.0 s` variable ON-time dose |
| DHT11 / DHT22 | `DATA` | `4` | `7` | `3.3V` VCC + `10 kΩ` pull-up resistor |
| Soil Moisture | `DO` (Digital Out) | `17` | `11` | Power module at **`3.3V`** (GPIO-safe) |

> Detailed assembly, safety notes, and Raspberry Pi OS installation: **[docs/HARDWARE_SETUP.md](docs/HARDWARE_SETUP.md)**

---

## 🧠 Severity-Based Spraying Logic

| Detection-to-Spray Pipeline | Runtime Control Flow |
| :---: | :---: |
| <img src="docs/images/decision-logic.png" alt="Detection to Spray Decision Logic" width="100%" /> | <img src="docs/images/runtime-control-flow.png" alt="Runtime Control Flow" width="100%" /> |

Every inference passes through four guardrails before actuating the pump:

1. **Confidence & Geometry Filtering**: confidence ≥ `0.35`, NMS IoU `0.45`, normalized box area `0.08%–60%`, aspect ratio `0.15–6.5`.
2. **Temporal Confirmation (`3-of-5` Gate)**: at least `3` of the last `5` valid inferences must detect `UNHEALTHY` foliage (`≥ 2.4 s` earliest trigger).
3. **Infection Ratio Calculation**:
   $$p = \frac{U}{H + U} \times 100\%$$
   where `U` = confirmed `UNHEALTHY` boxes and `H` = confirmed `HEALTHY` boxes across the 5-frame window. Trigger threshold: `p ≥ 15%`.
4. **Variable-Rate Spray Duration (`T`)**:
   $$T = 1 + 4 \times \frac{p - 15}{85} \quad \text{seconds} \qquad (15\% \le p \le 100\%)$$

| Infection Ratio (`p`) | Spray Duration (`T`) | Action Classification |
| :---: | :---: | --- |
| `< 15%` | `0.0 s` | No Spray (Healthy / Below Threshold) |
| `15%` | `1.00 s` | Light Mist |
| `50%` | `2.65 s` | Moderate Spray |
| `100%` | `5.00 s` | Heavy Spray |

---

## 📊 Model Training & Results

Annotated in **Roboflow** with 4 classes (`HEALTHY`, `UNHEALTHY`, `RIPED`, `UNRIPED`) and trained with **Ultralytics YOLOv8** for `75 epochs` at `640×640`:

<p align="center">
  <img src="docs/images/dataset-annotation-samples.jpg" alt="Roboflow Dataset Annotation Samples" width="96%" />
</p>

| Normalized Confusion Matrix | Training & Validation Curves (75 Epochs) |
| :---: | :---: |
| <img src="docs/images/confusion-matrix.png" alt="Normalized Confusion Matrix" width="100%" /> | <img src="docs/images/training-curves.png" alt="Training Curves" width="100%" /> |

### Real-Time Detection Examples

<p align="center">
  <img src="docs/images/detection-results.jpg" alt="YOLOv8 Real-Time Crop Detection Grid" width="96%" />
</p>

### Key Evaluation Observations (Phase 2)

- **Ripeness classification is strong**: `RIPED` (**75%**) and `UNRIPED` (**73%**) with minimal cross-stage confusion.
- **Health classification is functional baseline**: `UNHEALTHY` (**59%**) and `HEALTHY` (**57%**), with only **5%** overlap between the two health classes.
- **Main improvement opportunity**: reducing background false positives (`58%` labeled healthy, `37%` unhealthy) via negative background images, tighter augmentation, and proximity gating in Phase 3.

---

## 🌐 AGRI VISION Web Dashboard

Row-wise field telemetry logs automatically to **Google Sheets** (`Timestamp`, `Crop Row ID`, `Plant Stop ID`, `Soil Moisture (%)`, `Temperature`, `Humidity`, `Riped/Unriped`, `Infection Severity (%)`, `Action Taken`) and powers the **AGRI VISION** web interface.

| Google Sheets Telemetry Log | AGRI VISION Mobile Interface |
| :---: | :---: |
| <img src="docs/images/google-sheets-log.png" alt="Google Sheets Log" width="100%" /> | <img src="docs/images/dashboard-showcase.jpg" alt="AGRI VISION Dashboard Screens" width="100%" /> |

> The repository includes a working, zero-build version of AGRI VISION under [`dashboard/`](dashboard/) with **Dashboard, Monitoring, Alerts, Reports, Dark Mode, English/Kannada (`EN`/`KN`) toggle, CSV export, and Print-to-PDF**.

---

## 🚀 Quickstart

### 1. Clone the Repository

```bash
git clone https://github.com/<YOUR_USERNAME>/edge-ai-smart-rover.git
cd edge-ai-smart-rover
```

### 2. Run in Simulation Mode (Any Laptop — No Raspberry Pi Needed!)

```bash
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# Linux / macOS:
# source .venv/bin/activate

pip install PyYAML pytest
pytest -v
python -m src.main --simulate --max-steps 80
```

### 3. Launch the AGRI VISION Dashboard Locally

```bash
python dashboard/server.py --port 8000
```

Open **http://127.0.0.1:8000** in your browser. If `logs/telemetry_local.csv` exists (generated by running the rover), the badge switches automatically from **DEMO DATA** to **LIVE ROVER**.

### 4. Deploy on Raspberry Pi 4B / 5

```bash
pip install -r requirements-rpi.txt
# Place your exported ONNX weights at models/best.onnx
python -m src.main --config config/config.yaml --model models/best.onnx
```

### 5. Train & Export Your Own YOLOv8 ONNX Model

```bash
pip install ultralytics roboflow onnx onnxslim
python training/train_yolov8.py --data training/data.yaml --epochs 75 --imgsz 640
python training/export_onnx.py --weights training/runs/tomato_yolov8n/weights/best.pt --out models/best.onnx
python training/evaluate.py --weights models/best.onnx --data training/data.yaml
```

---

## 📁 Repository Structure

```text
edge-ai-smart-rover/
├── .github/workflows/ci.yml        # Automated pytest + compile + simulation CI
├── config/
│   ├── config.yaml                 # Centralized hardware, model, spray & telemetry config
│   └── google_credentials.example.json
├── dashboard/                      # AGRI VISION zero-build web dashboard
│   ├── index.html
│   ├── styles.css
│   ├── app.js
│   ├── sample_data.json
│   └── server.py                   # Optional stdlib HTTP + /api/telemetry server
├── docs/
│   ├── ARCHITECTURE.md             # Full engineering architecture & timing analysis
│   ├── HARDWARE_SETUP.md           # Wiring, pinout, Raspberry Pi OS & safety guide
│   ├── GOOGLE_SHEETS_SETUP.md      # Google Cloud Service Account setup
│   ├── GITHUB_GUIDE.md             # Beginner-to-pro GitHub create/push/access guide
│   ├── images/                     # Optimized photos, diagrams & SVG pinout
│   └── reports/Phase1_Synopsis.pdf # Academic synopsis report
├── src/
│   ├── config.py                   # Typed YAML config loader + env overrides
│   ├── models.py                   # Domain dataclasses & enums
│   ├── decision_logic.py           # Filtering, NMS, 3-of-5 gate & spray formula
│   ├── state_machine.py            # Non-blocking FSM (Drive/Stop/Spray/Cooldown)
│   ├── detector.py                 # YOLOv8 ONNX Runtime + MockDetector
│   ├── hardware.py                 # RPi.GPIO backend + MockHardware
│   ├── telemetry.py                # 2s averaging, CSV, offline JSONL & Sheets sink
│   ├── threads.py                  # 3-thread shared-state runtime
│   └── main.py                     # CLI entry point (--simulate / hardware)
├── tests/                          # Unit tests (decision logic, FSM, telemetry)
├── training/                       # YOLOv8 training, ONNX export & evaluation
├── .env.example
├── .gitignore
├── CONTRIBUTING.md
├── CHANGELOG.md
├── LICENSE
├── pyproject.toml
├── requirements.txt
├── requirements-rpi.txt
└── requirements-dev.txt
```

---

## 📚 Documentation

- **[docs/GITHUB_GUIDE.md](docs/GITHUB_GUIDE.md)** — Complete step-by-step guide to create a GitHub repository, push this project, access it anywhere, upload `.onnx` weights via Releases, and host AGRI VISION on GitHub Pages.
- **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)** — Deep-dive system architecture, thread model, latency budget, power tree, and roadmap.
- **[docs/HARDWARE_SETUP.md](docs/HARDWARE_SETUP.md)** — Complete physical wiring, Raspberry Pi setup, calibration, and LiPo safety checklist.
- **[docs/GOOGLE_SHEETS_SETUP.md](docs/GOOGLE_SHEETS_SETUP.md)** — Step-by-step Google Sheets API & service account setup.
- **[docs/reports/Phase1_Synopsis.pdf](docs/reports/Phase1_Synopsis.pdf)** — Phase 1 project synopsis.

---

## 👥 Project Team

**BMS Institute of Technology and Management (BMSIT&M)**  
*Department of Electronics and Communication Engineering* (An Autonomous Institution Affiliated to VTU), Bengaluru – 560119 • Academic Year **2025–2026**

| Member Name | USN |
| --- | --- |
| **Preetham N** | `1BY23EC079` |
| **Sachin Huli** | `1BY23EC088` |
| **Shreeshail Singare** | `1BY23EC100` |
| **Susheel Kumar S** | `1BY23EC110` |

**Project Guide:** **Dr. Suryakanth B M**, Assistant Professor, Department of ECE, BMSIT&M

---

## 📄 License

This project is released under the [MIT License](LICENSE).

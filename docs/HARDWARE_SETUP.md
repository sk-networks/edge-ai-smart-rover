# Hardware Setup, Wiring & Raspberry Pi Deployment Guide

## 1. Bill of Materials (BOM)

| Category | Component | Qty | Notes |
| --- | --- | :---: | --- |
| Compute | Raspberry Pi 4B (4 GB or 8 GB) | 1 | Raspberry Pi 5 / Jetson Nano also supported |
| Storage | microSD Card (32 GB+ Class 10 / A2) | 1 | Raspberry Pi OS 64-bit |
| Vision | USB Web Camera (720p/1080p UVC) | 1 | Plug-and-play with OpenCV |
| Mobility | 6WD Rocker-Bogie Chassis + DC Gear Motors | 1 set | 3 left + 3 right wired in parallel |
| Motor Driver | L298N Dual H-Bridge Module | 1 | Controls left & right motor banks |
| Power | 3S LiPo Battery (11.1–12.6 V) | 1 | Always use inline fuse + kill switch |
| Regulation | DC-DC Buck Converter (12V → 5.1V / 3A) | 1 | Powers Raspberry Pi reliably |
| Spraying | 5V Single-Channel Relay Module + 12V DC Pump | 1 set | Optional upgrade: logic-level MOSFET |
| Sprayer | Fluid Tank + Silicone Tubing + Fine-Mist Nozzle | 1 set | Mount below electronics deck |
| Sensors | DHT11 (or DHT22) Temp & Humidity Sensor | 1 | Use `10 kΩ` pull-up between VCC and DATA |
| Sensors | Soil Moisture Sensor Module (with LM393 DO) | 1 | Power at **`3.3V`** for safe Pi GPIO |
| Protection | 10A Inline Fuse, Emergency Kill Switch, Common GND bus | 1 set | Mandatory before field tests |

---

## 2. Wiring & Pinout Verification

Refer to [`docs/images/gpio-pinout.svg`](images/gpio-pinout.svg) and [`docs/images/circuit-diagram.png`](images/circuit-diagram.png):

| Subsystem | Module Pin | Connect To |
| --- | --- | --- |
| **Power** | 3S LiPo `+` | Kill switch → 10A fuse → Buck IN+, L298N `12V`, Relay `COM` |
| **Power** | 3S LiPo `−` | Common GND bus (connect Pi, Buck, L298N, Relay, Pump `−`) |
| **Power** | Buck `5.1V OUT+` | Raspberry Pi 5V rail (Pin 2 / Pin 4 or USB-C) |
| **L298N** | `ENA` / `IN1` / `IN2` | `GPIO 12` (Pin 32) / `GPIO 23` (Pin 16) / `GPIO 24` (Pin 18) |
| **L298N** | `ENB` / `IN3` / `IN4` | `GPIO 13` (Pin 33) / `GPIO 27` (Pin 13) / `GPIO 22` (Pin 15) |
| **L298N** | `5V` jumper | **Remove** if using external Buck converter (prevents back-feeding) |
| **Relay** | `IN` / `VCC` / `GND` | `GPIO 18` (Pin 12) / `5V` / `GND` |
| **Relay** | `NO` | DC Water Pump `+` (Pump `−` goes to common `GND`) |
| **DHT11/22** | `VCC` / `DATA` / `GND` | `3.3V` / `GPIO 4` (Pin 7) + `10 kΩ` pull-up / `GND` |
| **Soil DO** | `VCC` / `DO` / `GND` | **`3.3V`** (NEVER `5V`!) / `GPIO 17` (Pin 11) / `GND` |

> ⚠️ **CRITICAL SAFETY CHECKLIST**
> 1. Verify Buck Converter output voltage is **`5.1 V`** with a multimeter **before** plugging in the Raspberry Pi.
> 2. Never connect a `5V` sensor output directly to a Raspberry Pi GPIO input (max `3.3V`).
> 3. Keep the spray tank & silicone tubing physically separated/sealed below the Raspberry Pi and L298N.
> 4. Always test motor direction with the rover **wheels lifted off the ground** first.

---

## 3. Raspberry Pi OS Setup

```bash
# 1. Update OS & system libs
sudo apt update && sudo apt upgrade -y
sudo apt install -y python3-venv python3-pip libgpiod2 libopenblas-dev git

# 2. Clone repository
git clone https://github.com/<YOUR_USERNAME>/edge-ai-smart-rover.git
cd edge-ai-smart-rover

# 3. Create virtual environment & install dependencies
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements-rpi.txt

# 4. Place your exported YOLOv8 ONNX weights in models/best.onnx
mkdir -p models
# (Download from your GitHub Release or copy via scp)

# 5. Quick smoke test (no hardware actuation)
pytest -v
python -m src.main --simulate --max-steps 30

# 6. Verify camera index
ls /dev/video*

# 7. Run live rover control stack
python -m src.main --config config/config.yaml --model models/best.onnx
```

---

## 4. Field Calibration Tips

- **Soil Moisture potentiometer:** Adjust the blue trimpot on the LM393 board until the `DO` LED toggles cleanly between dry soil and freshly watered soil.
- **L298N wheel balance:** If the rover drifts left or right, verify all 3 motors on each side share the same polarity and check tire grip/gearbox drag.
- **Pump active polarity:** Most 5V relay modules are **active-LOW**. If the pump stays ON when idle, set `spray.active_high: false` in `config/config.yaml`.

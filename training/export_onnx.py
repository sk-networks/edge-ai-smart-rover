"""Export trained YOLOv8 `.pt` weights to 640x640 ONNX for Raspberry Pi 4B / 5 CPU.

Usage:
    python training/export_onnx.py --weights training/runs/tomato_yolov8n/weights/best.pt --out models/best.onnx
"""

from __future__ import annotations

import argparse
from pathlib import Path
import shutil


def main() -> None:
    parser = argparse.ArgumentParser(description="Export YOLOv8 PyTorch model to ONNX")
    parser.add_argument("--weights", required=True, help="Path to trained best.pt")
    parser.add_argument("--out", default="models/best.onnx", help="Destination ONNX file path")
    parser.add_argument("--imgsz", type=int, default=640, help="Square input size")
    parser.add_argument("--opset", type=int, default=12, help="ONNX opset version")
    args = parser.parse_args()

    from ultralytics import YOLO  # type: ignore

    model = YOLO(args.weights)
    exported = Path(
        model.export(format="onnx", imgsz=args.imgsz, opset=args.opset, simplify=True, dynamic=False)
    )
    dest = Path(args.out)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(exported, dest)
    print(f"Exported ONNX model saved to: {dest} ({dest.stat().st_size / (1024 * 1024):.2f} MB)")


if __name__ == "__main__":
    main()

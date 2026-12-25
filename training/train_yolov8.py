"""Train YOLOv8 on the 4-class tomato health & ripeness dataset.

Usage (on a GPU workstation or Google Colab):
    pip install ultralytics roboflow
    python training/train_yolov8.py --data training/data.yaml --epochs 75 --imgsz 640
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path


def download_from_roboflow(workspace: str, project: str, version: int, out_dir: str) -> Path:
    """Optional helper to download dataset in YOLOv8 format using ROBOFLOW_API_KEY."""
    from roboflow import Roboflow  # type: ignore

    api_key = os.environ.get("ROBOFLOW_API_KEY")
    if not api_key:
        raise EnvironmentError("Set ROBOFLOW_API_KEY before using --download-roboflow.")
    rf = Roboflow(api_key=api_key)
    dataset = rf.workspace(workspace).project(project).version(version).download(
        "yolov8", location=out_dir
    )
    return Path(dataset.location) / "data.yaml"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Train YOLOv8 crop health model")
    parser.add_argument("--model", default="yolov8n.pt", help="Base Ultralytics checkpoint")
    parser.add_argument("--data", default="training/data.yaml", help="Dataset YAML path")
    parser.add_argument("--epochs", type=int, default=75, help="Training epochs (Phase 2 used 75)")
    parser.add_argument("--imgsz", type=int, default=640, help="Square input size")
    parser.add_argument("--batch", type=int, default=16, help="Batch size")
    parser.add_argument("--device", default="0", help="CUDA device id or 'cpu'")
    parser.add_argument("--project", default="training/runs", help="Output runs folder")
    parser.add_argument("--name", default="tomato_yolov8n", help="Experiment name")
    parser.add_argument("--download-roboflow", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    data_yaml = Path(args.data)

    if args.download_roboflow:
        data_yaml = download_from_roboflow(
            workspace=os.environ["ROBOFLOW_WORKSPACE"],
            project=os.environ["ROBOFLOW_PROJECT"],
            version=int(os.environ.get("ROBOFLOW_VERSION", "1")),
            out_dir="datasets/tomato-health-ripeness",
        )

    from ultralytics import YOLO  # type: ignore

    model = YOLO(args.model)
    model.train(
        data=str(data_yaml),
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        device=args.device,
        project=args.project,
        name=args.name,
        patience=20,
        hsv_h=0.015,
        hsv_s=0.6,
        hsv_v=0.4,
        fliplr=0.5,
        mosaic=1.0,
        mixup=0.1,
    )
    print(f"Training complete. Best weights saved under {args.project}/{args.name}/weights/best.pt")


if __name__ == "__main__":
    main()

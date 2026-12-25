"""Evaluate a trained YOLOv8 model and save normalized confusion matrix + metrics."""

from __future__ import annotations

import argparse


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate YOLOv8 model on validation/test split")
    parser.add_argument("--weights", required=True, help="Path to best.pt or best.onnx")
    parser.add_argument("--data", default="training/data.yaml", help="Dataset YAML path")
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--conf", type=float, default=0.35)
    parser.add_argument("--iou", type=float, default=0.45)
    parser.add_argument("--split", default="val", choices=("val", "test"))
    args = parser.parse_args()

    from ultralytics import YOLO  # type: ignore

    model = YOLO(args.weights)
    metrics = model.val(
        data=args.data,
        imgsz=args.imgsz,
        conf=args.conf,
        iou=args.iou,
        split=args.split,
        plots=True,
    )
    print(f"Precision : {metrics.box.mp:.4f}")
    print(f"Recall    : {metrics.box.mr:.4f}")
    print(f"mAP@50    : {metrics.box.map50:.4f}")
    print(f"mAP@50-95 : {metrics.box.map:.4f}")


if __name__ == "__main__":
    main()

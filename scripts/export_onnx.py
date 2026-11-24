"""Exporta yolo11n.pt a ONNX para cada imgsz usado (forma fija): models/yolo11n-<imgsz>.onnx.
ONNX Runtime en CPU es ≈2× más rápido que PyTorch eager en esta laptop. Uso: python scripts/export_onnx.py 320 416"""
import _bootstrap  # noqa: F401
import shutil
import sys

from ultralytics import YOLO

from visionint.config import MODELS

sizes = [int(s) for s in sys.argv[1:]] or [320, 416]
pt = MODELS / "yolo11n.pt"
if not pt.exists():
    sys.exit("Falta models/yolo11n.pt: ejecuta primero scripts/download_models.py")
for sz in sizes:
    dst = MODELS / f"yolo11n-{sz}.onnx"
    if dst.exists():
        print(f"[ok] {dst.name} ya existe")
        continue
    out = YOLO(str(pt)).export(format="onnx", imgsz=sz, simplify=True, verbose=False)
    shutil.move(out, dst)
    print(f"[ok] {dst.name}")

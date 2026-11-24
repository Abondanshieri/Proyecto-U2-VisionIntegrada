"""Descarga los modelos a models/ (no se versionan). Verifica tamaño mínimo para detectar punteros LFS."""
import _bootstrap  # noqa: F401
import sys
import urllib.request

from visionint.config import MODELS

FILES = {
    "yolo11n.pt": ("https://github.com/ultralytics/assets/releases/download/v8.4.0/yolo11n.pt", 4_000_000),
    "face_detection_yunet_2023mar.onnx": (
        "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
        100_000),
    "face_recognition_sface_2021dec.onnx": (
        "https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx",
        5_000_000),
}

ok = True
MODELS.mkdir(exist_ok=True)
for name, (url, min_size) in FILES.items():
    dst = MODELS / name
    if dst.exists() and dst.stat().st_size >= min_size:
        print(f"[ok]   {name} ya existe ({dst.stat().st_size/1e6:.1f} MB)")
        continue
    print(f"[bajando] {name} ...")
    urllib.request.urlretrieve(url, dst)
    size = dst.stat().st_size
    if size < min_size:
        print(f"[ERROR] {name}: solo {size} bytes (¿puntero LFS?)")
        dst.unlink()
        ok = False
    else:
        print(f"[ok]   {name} ({size/1e6:.1f} MB)")
sys.exit(0 if ok else 1)

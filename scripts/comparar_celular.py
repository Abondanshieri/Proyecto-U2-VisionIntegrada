"""Compara yolo11n y yolo11s con TU cámara: sostén un celular a la vista durante 20 s, a distintas distancias.
Ambos modelos ven exactamente los mismos cuadros. No se guarda ninguna imagen.
Uso: python scripts/comparar_celular.py [--camara 0] [--segundos 20]"""
import _bootstrap  # noqa: F401
import argparse
import time

import numpy as np
from ultralytics import YOLO

from visionint.capture import VideoSource
from visionint.config import MODELS

CELULAR = 67
ap = argparse.ArgumentParser()
ap.add_argument("--camara", default="0")
ap.add_argument("--segundos", type=int, default=20)
a = ap.parse_args()

modelos = {k: YOLO(str(MODELS / f"yolo11{k}-640.onnx"), task="detect") for k in ("n", "s")}
vistos = {k: [] for k in modelos}
total = 0
print(f"Sostén el celular a la vista durante {a.segundos} s (cerca, a un brazo, lejos). Empieza en 3 s…")
time.sleep(3)
fin = time.time() + a.segundos
with VideoSource(a.camara, 1280, 720) as cam:
    while time.time() < fin:
        ok, frame = cam.read()
        if not ok:
            continue
        total += 1
        for k, m in modelos.items():
            r = m.predict(frame, classes=[CELULAR], conf=0.15, imgsz=640, verbose=False)[0]
            vistos[k].append(float(r.boxes.conf.max()) if len(r.boxes) else 0.0)
print(f"\n{total} cuadros analizados")
for k, v in vistos.items():
    v = np.array(v)
    print(f"yolo11{k}: celular visto en {np.mean(v >= 0.25) * 100:3.0f}% de los cuadros (confianza ≥ 0,25), "
          f"{np.mean(v >= 0.5) * 100:3.0f}% con confianza ≥ 0,5")

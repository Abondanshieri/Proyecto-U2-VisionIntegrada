"""Prueba una cámara antes de usarla en el aula: resolución, cuadros por segundo y ancho en píxeles de cada rostro.
El reconocimiento necesita rostros de >= 65 px de ancho (examen.MIN_ROSTRO acusa desde 50): con esto se mide a qué distancia llega.
Uso:  python scripts/probar_camara.py --camara 1
      python scripts/probar_camara.py --camara http://192.168.43.20:8081/video --segundos 30
Guarda la última imagen con los rostros marcados en data/prueba_camara.jpg."""
import _bootstrap  # noqa: F401
import argparse
import time
from pathlib import Path

import cv2

from visionint.capture import VideoSource
from visionint.config import Config
from visionint.face import FaceEngine

ap = argparse.ArgumentParser()
ap.add_argument("--camara", default="0")
ap.add_argument("--segundos", type=float, default=20)
ap.add_argument("--ancho", type=int, default=1920)
ap.add_argument("--alto", type=int, default=1080)
ap.add_argument("--rotar", type=int, default=0, choices=(0, 90, 180, 270), help="girar la imagen si el celular la manda de lado o al revés")
a = ap.parse_args()

cfg = Config()
motor = FaceEngine(cfg.face_detector, cfg.face_recognizer, cfg.face_score)
fuente = VideoSource(a.camara, a.ancho, a.alto, a.rotar)
t0, n, ultimo, anchos, tam = time.time(), 0, None, [], None
print(f"Probando {a.camara!r} durante {a.segundos:.0f} s. Ponte a la distancia que quieras medir y mira a la cámara.", flush=True)
while time.time() - t0 < a.segundos:
    ok, img = fuente.read(timeout=3.0)
    if not ok or img is None:
        print("sin imagen (¿se cortó la cámara?)"); break
    n += 1; tam = img.shape[1], img.shape[0]
    if n % 3 == 0:
        filas = motor.detect(img); ultimo = (img.copy(), filas)
        if len(filas):
            anchos = [int(f[2]) for f in filas]
            print(f"  {time.time() - t0:4.1f} s  rostros: {len(filas)}  anchos (px): {anchos}", flush=True)
fuente.release() if hasattr(fuente, "release") else None
seg = time.time() - t0
print(f"\nResolución {tam[0]}x{tam[1]} · {n / seg:.1f} cuadros/s")
if ultimo is not None:
    img, filas = ultimo
    for f in filas:
        x, y, w, h = (int(v) for v in f[:4]); cv2.rectangle(img, (x, y), (x + w, y + h), (0, 200, 120), 3); cv2.putText(img, f"{w}px", (x, max(20, y - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 200, 120), 2)
    ruta = Path("data") / "prueba_camara.jpg"; ruta.parent.mkdir(exist_ok=True); cv2.imwrite(str(ruta), img); print("Imagen:", ruta.resolve())

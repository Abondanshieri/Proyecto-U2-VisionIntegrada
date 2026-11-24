"""Genera data/demo_pan.avi: un paneo + zoom suave sobre la imagen de ejemplo `bus.jpg` de Ultralytics.
Simula una cámara en movimiento sobre una escena con personas, para probar y medir el pipeline sin cámara."""
import _bootstrap  # noqa: F401
import urllib.request

import cv2
import numpy as np

from visionint.config import ROOT

DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)
img_path = DATA / "bus.jpg"
if not img_path.exists():
    urllib.request.urlretrieve("https://ultralytics.com/images/bus.jpg", img_path)
img = cv2.imread(str(img_path))
H, W = img.shape[:2]
out_w, out_h, n = 640, 480, 150

vw = cv2.VideoWriter(str(DATA / "demo_pan.avi"), cv2.VideoWriter_fourcc(*"MJPG"), 30, (out_w, out_h))
for i in range(n):
    u = i / (n - 1)
    zoom = 1.0 + 0.25 * u                      # acercamiento gradual
    cw, ch = int(W / zoom * 0.8), int(H / zoom * 0.8)
    x0 = int((W - cw) * (0.1 + 0.8 * u))       # paneo izquierda -> derecha
    y0 = int((H - ch) * (0.5 + 0.1 * np.sin(u * 6.28)))
    vw.write(cv2.resize(img[y0:y0 + ch, x0:x0 + cw], (out_w, out_h)))
vw.release()
print("OK ->", DATA / "demo_pan.avi", f"({n} frames)")

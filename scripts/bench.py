"""Benchmark sin ventana: latencia por etapa y FPS de extremo a extremo sobre un video (reproducible)."""
import _bootstrap  # noqa: F401
import argparse
import time

from visionint.capture import VideoSource
from visionint.config import Config
from visionint.pipeline import Pipeline

ap = argparse.ArgumentParser()
ap.add_argument("--source", required=True)
ap.add_argument("--imgsz", type=int, default=320)
ap.add_argument("--tracker", default="bytetrack.yaml")
ap.add_argument("--no-face", action="store_true")
ap.add_argument("--no-vo", action="store_true")
ap.add_argument("--warmup", type=int, default=10)
a = ap.parse_args()

cfg = Config(source=a.source, imgsz=a.imgsz, tracker=a.tracker, face_enabled=not a.no_face, vo_enabled=not a.no_vo)
pipe = Pipeline(cfg)
n, t0 = 0, None
with VideoSource(a.source, cfg.width, cfg.height) as src:
    while True:
        ok, frame = src.read()
        if not ok:
            break
        pipe.process(frame)
        if pipe.frame_idx == a.warmup:
            t0 = time.perf_counter()
        elif t0 is not None:
            n += 1
dt = time.perf_counter() - t0 if t0 else 0
print(f"frames medidos: {n}  tiempo: {dt:.2f}s  FPS extremo a extremo: {n/dt:.1f}" if dt else "video muy corto")
print(f"config: imgsz={a.imgsz} tracker={a.tracker} face={not a.no_face} vo={not a.no_vo}")
for k, v in pipe.timer.summary().items():
    print(f"  {k:14s} {v:6.1f} ms (media móvil)")

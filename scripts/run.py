"""Ejecuta el pipeline en vivo con ventana. Teclas: q = salir."""
import _bootstrap  # noqa: F401
import argparse
from pathlib import Path

import cv2

from visionint.capture import VideoSource
from visionint.config import Config
from visionint.overlay import draw
from visionint.pipeline import Pipeline

ap = argparse.ArgumentParser()
ap.add_argument("--source", default="0", help="índice de cámara, URL o ruta de video")
ap.add_argument("--imgsz", type=int, default=320)
ap.add_argument("--tracker", default="bytetrack.yaml", choices=["bytetrack.yaml", "botsort.yaml"])
ap.add_argument("--no-face", action="store_true")
ap.add_argument("--no-vo", action="store_true")
ap.add_argument("--calib", type=Path, default=None, help=".npz de scripts/calibrate.py")
ap.add_argument("--save", type=Path, default=None, help="guardar el video anotado (ej. outputs/demo.avi)")
a = ap.parse_args()

cfg = Config(source=a.source, imgsz=a.imgsz, tracker=a.tracker, face_enabled=not a.no_face,
             vo_enabled=not a.no_vo, calib_file=a.calib)
pipe = Pipeline(cfg)
writer = None
with VideoSource(cfg.source, cfg.width, cfg.height) as src:
    while True:
        ok, frame = src.read()
        if not ok:
            break
        res = pipe.process(frame)
        out = draw(cv2.resize(frame, (cfg.width, cfg.height)), res, pipe.timer.fps, pipe.timer.summary(),
                   pipe.vo.trajectory if pipe.vo else None)
        if a.save:
            if writer is None:
                a.save.parent.mkdir(parents=True, exist_ok=True)
                writer = cv2.VideoWriter(str(a.save), cv2.VideoWriter_fourcc(*"MJPG"), 20, (cfg.width, cfg.height))
            writer.write(out)
        cv2.imshow("Vision Integrada (q = salir)", out)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break
if writer:
    writer.release()
cv2.destroyAllWindows()

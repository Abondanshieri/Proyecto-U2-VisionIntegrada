"""Detección de objetos + tracking multi-objeto (Ultralytics YOLO con ByteTrack/BoT-SORT)."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass

import numpy as np

from .config import Config


@dataclass(frozen=True)
class Track:
    id: int
    box: tuple[float, float, float, float]  # x1, y1, x2, y2 en píxeles
    cls: int
    name: str
    conf: float


@contextmanager
def _sin_espera_activa(hilos: int = 6):
    """Ultralytics crea la sesión ONNX con espera activa: sus hilos siguen ocupando núcleos sin trabajar y
    frenan la búsqueda de rostros (medido en el Ryzen 7 7730U: 2,8 → 5,5 pasadas/s al desactivarla)."""
    import onnxruntime as ort
    original = ort.InferenceSession

    class Sesion(original):
        def __init__(self, ruta, sess_options=None, *args, **kwargs):
            opciones = sess_options or ort.SessionOptions()
            opciones.add_session_config_entry("session.intra_op.allow_spinning", "0")
            opciones.intra_op_num_threads = hilos
            super().__init__(ruta, opciones, *args, **kwargs)

    ort.InferenceSession = Sesion
    try:
        yield
    finally:
        ort.InferenceSession = original


class DetectorTracker:
    def __init__(self, cfg: Config) -> None:
        from ultralytics import YOLO  # import perezoso: tarda en cargar y no hace falta en los tests
        self.cfg = cfg
        weights = cfg.resolve_yolo()
        self.model = YOLO(str(weights), task="detect")
        self.backend = "onnx" if weights.suffix == ".onnx" else "pytorch"
        if self.backend == "onnx":
            with _sin_espera_activa():  # la sesión se crea en la primera inferencia
                self.update(np.zeros((cfg.imgsz, cfg.imgsz, 3), np.uint8))

    def update(self, frame_bgr: np.ndarray) -> list[Track]:
        r = self.model.track(
            frame_bgr, persist=True, tracker=self.cfg.tracker, imgsz=self.cfg.imgsz, conf=self.cfg.conf,
            classes=list(self.cfg.classes) if self.cfg.classes else None, device="cpu", verbose=False,
        )[0]
        b = r.boxes
        if b is None or b.id is None:
            return []
        xyxy, ids = b.xyxy.cpu().numpy(), b.id.int().cpu().tolist()
        cls, conf = b.cls.int().cpu().tolist(), b.conf.cpu().tolist()
        names = r.names
        return [Track(i, tuple(map(float, box)), c, names[c], float(s))
                for box, i, c, s in zip(xyxy, ids, cls, conf)]

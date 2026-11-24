"""Detección de objetos + tracking multi-objeto (Ultralytics YOLO con ByteTrack/BoT-SORT)."""

from __future__ import annotations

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


class DetectorTracker:
    def __init__(self, cfg: Config) -> None:
        from ultralytics import YOLO  # import perezoso: tarda en cargar y no hace falta en los tests
        self.cfg = cfg
        weights = cfg.resolve_yolo()
        self.model = YOLO(str(weights), task="detect")
        self.backend = "onnx" if weights.suffix == ".onnx" else "pytorch"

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

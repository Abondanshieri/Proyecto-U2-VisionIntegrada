"""Orquestador: detección+tracking -> rostros (cache por track) -> odometría visual, con timing por etapa."""

from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np

from .config import PERSON_CLASS, Config
from .detector import DetectorTracker, Track
from .face import FaceEngine, FaceIdentifier, Gallery, Identity
from .metrics import StageTimer
from .vo import MonocularVO, VOState, intrinsics_from_fov


@dataclass
class FrameResult:
    frame_idx: int
    tracks: list[Track] = field(default_factory=list)
    identities: dict[int, Identity] = field(default_factory=dict)
    vo: VOState | None = None


class Pipeline:
    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg
        self.timer = StageTimer()
        self.frame_idx = 0
        self.detector = DetectorTracker(cfg)

        self.faces: FaceIdentifier | None = None
        if cfg.face_enabled:
            self.gallery = Gallery.load(cfg.gallery_path)
            engine = FaceEngine(cfg.face_detector, cfg.face_recognizer, cfg.face_score)
            self.faces = FaceIdentifier(engine, self.gallery, cfg.face_threshold, cfg.face_every,
                                        cfg.face_retry, PERSON_CLASS)

        self.vo: MonocularVO | None = None
        if cfg.vo_enabled:
            K = (np.load(cfg.calib_file)["K"] if cfg.calib_file
                 else intrinsics_from_fov(cfg.width, cfg.height, cfg.hfov_deg))
            self.vo = MonocularVO(K, scale=cfg.vo_scale)

    def process(self, frame: np.ndarray) -> FrameResult:
        if frame.shape[1] != self.cfg.width or frame.shape[0] != self.cfg.height:
            frame = cv2.resize(frame, (self.cfg.width, self.cfg.height))
        res = FrameResult(self.frame_idx)

        with self.timer.measure("detect+track"):
            res.tracks = self.detector.update(frame)
        if self.faces is not None:
            if self.frame_idx % 30 == 0:  # registros nuevos desde el celular
                self.gallery.reload_if_changed(self.cfg.gallery_path)
            with self.timer.measure("face"):
                res.identities = self.faces.update(frame, res.tracks, self.frame_idx)
        if self.vo is not None:
            with self.timer.measure("vo"):
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                moving = [t.box for t in res.tracks if t.cls == PERSON_CLASS]
                res.vo = self.vo.update(gray, exclude_boxes=moving)

        self.timer.tick()
        self.frame_idx += 1
        return res

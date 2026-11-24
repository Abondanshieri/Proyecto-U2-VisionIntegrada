"""Dibujo de resultados sobre el frame: cajas con ID/identidad, HUD de métricas y mini-mapa de VO."""

from __future__ import annotations

import cv2
import numpy as np

from .config import PERSON_CLASS
from .face import UNKNOWN
from .pipeline import FrameResult

GREEN, RED, YELLOW, WHITE = (60, 200, 60), (50, 50, 230), (0, 200, 230), (255, 255, 255)


def _text(img, s, org, color=WHITE, scale=0.5):
    cv2.putText(img, s, org, cv2.FONT_HERSHEY_SIMPLEX, scale, (0, 0, 0), 3, cv2.LINE_AA)
    cv2.putText(img, s, org, cv2.FONT_HERSHEY_SIMPLEX, scale, color, 1, cv2.LINE_AA)


def draw_minimap(img: np.ndarray, trajectory: list[tuple[float, float]], size: int = 150) -> None:
    h, w = img.shape[:2]
    x0, y0 = w - size - 8, 8
    cv2.rectangle(img, (x0, y0), (x0 + size, y0 + size), (30, 30, 30), -1)
    cv2.rectangle(img, (x0, y0), (x0 + size, y0 + size), WHITE, 1)
    pts = np.array(trajectory, np.float32)
    span = max(float(np.ptp(pts[:, 0])), float(np.ptp(pts[:, 1])), 1e-6)
    c = (pts.min(0) + pts.max(0)) / 2.0
    px = ((pts - c) / span * (size - 24) + size / 2.0)
    px[:, 1] = size - px[:, 1]  # z hacia arriba
    px = (px + np.array([x0, y0])).astype(np.int32)
    if len(px) > 1:
        cv2.polylines(img, [px.reshape(-1, 1, 2)], False, YELLOW, 1, cv2.LINE_AA)
    cv2.circle(img, tuple(int(v) for v in px[-1]), 4, RED, -1)
    _text(img, "VO (x,z)", (x0 + 4, y0 + 14), scale=0.4)


def draw(frame: np.ndarray, res: FrameResult, fps: float, timings: dict[str, float],
         trajectory: list[tuple[float, float]] | None = None) -> np.ndarray:
    out = frame.copy()
    for t in res.tracks:
        x1, y1, x2, y2 = map(int, t.box)
        color, label = GREEN, f"#{t.id} {t.name}"
        if t.cls == PERSON_CLASS:
            ident = res.identities.get(t.id)
            if ident is not None:
                known = ident.name is not None
                color = GREEN if known else RED
                label += f" · {ident.name if known else UNKNOWN} ({ident.score:.2f})"
        cv2.rectangle(out, (x1, y1), (x2, y2), color, 2)
        _text(out, label, (x1, max(y1 - 6, 12)), color)

    hud = [f"FPS {fps:4.1f}"] + [f"{k} {v:4.1f} ms" for k, v in timings.items()]
    if res.vo is not None:
        p = res.vo.position
        hud.append(f"VO pos ({p[0]:+.2f},{p[2]:+.2f}) yaw {res.vo.yaw_deg:+.0f}  feat {res.vo.n_tracked}")
    for i, line in enumerate(hud):
        _text(out, line, (8, 18 + 16 * i))
    if trajectory:
        draw_minimap(out, trajectory)
    return out

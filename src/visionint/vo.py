"""Odometría visual monocular: flujo óptico LK + matriz esencial (RANSAC) + recoverPose.

Limitaciones conocidas (documentar en el informe):
- Monocular => la traslación solo se conoce hasta un factor de escala (`scale`).
- Se asume escena mayormente estática; las personas detectadas se excluyen de las características nuevas
  y RANSAC descarta el resto de movimientos independientes.
- Sin movimiento (paralaje ~0) la matriz esencial es inestable, por eso se omite la actualización.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import cv2
import numpy as np


def intrinsics_from_fov(width: int, height: int, hfov_deg: float = 60.0) -> np.ndarray:
    fx = (width / 2.0) / math.tan(math.radians(hfov_deg) / 2.0)
    return np.array([[fx, 0, width / 2.0], [0, fx, height / 2.0], [0, 0, 1.0]], dtype=np.float64)


def estimate_relative_pose(p0: np.ndarray, p1: np.ndarray, K: np.ndarray, thresh: float = 1.0):
    """Pose relativa entre dos vistas. Devuelve (R, t_unitario, n_inliers) con x1 = R·x0 + t, o None."""
    if len(p0) < 8:
        return None
    E, mask = cv2.findEssentialMat(p0, p1, K, cv2.RANSAC, 0.999, thresh)
    if E is None or E.shape[1] != 3 or E.shape[0] < 3:
        return None
    E = E[:3]  # OpenCV puede devolver varias soluciones apiladas
    inl = mask.ravel() > 0
    if inl.sum() < 8:
        return None
    R, t, n = _pick_pose_by_chirality(E, p0[inl].astype(np.float64), p1[inl].astype(np.float64), K)
    return R, t, n


def _pick_pose_by_chirality(E: np.ndarray, a: np.ndarray, b: np.ndarray, K: np.ndarray):
    """Elige entre las 4 soluciones (R1|R2, ±t) la que deja más puntos triangulados delante de ambas cámaras.

    Se implementa a mano porque `cv2.recoverPose` (OpenCV 5.0) descartó TODOS los puntos (n=0) y eligió la
    solución equivocada en escenas con línea base diminuta (movimiento entre frames a 30 FPS), aunque
    `decomposeEssentialMat` sí contenía la solución correcta con 400/400 puntos delante de ambas cámaras."""
    R1, R2, t = cv2.decomposeEssentialMat(E)
    t = t.ravel()
    P0 = K @ np.hstack([np.eye(3), np.zeros((3, 1))])
    best_n, best = -1, None
    for R, tt in ((R1, t), (R1, -t), (R2, t), (R2, -t)):
        P1 = K @ np.hstack([R, tt.reshape(3, 1)])
        X = cv2.triangulatePoints(P0, P1, a.T, b.T)
        with np.errstate(divide="ignore", invalid="ignore"):
            X3 = X[:3] / X[3]
        z0, z1 = X3[2], (R @ X3 + tt.reshape(3, 1))[2]
        n = int(np.count_nonzero(np.isfinite(z0) & np.isfinite(z1) & (z0 > 0) & (z1 > 0)))
        if n > best_n:
            best_n, best = n, (R, tt)
    return best[0], best[1], best_n


def integrate_pose(R_w: np.ndarray, t_w: np.ndarray, R: np.ndarray, t: np.ndarray, scale: float = 1.0):
    """Acumula el movimiento relativo (x1 = R·x0 + t) en la pose mundo de la cámara."""
    t_w = t_w + R_w @ (-R.T @ t) * scale
    R_w = R_w @ R.T
    return R_w, t_w


@dataclass
class VOState:
    position: np.ndarray = field(default_factory=lambda: np.zeros(3))
    yaw_deg: float = 0.0
    n_tracked: int = 0
    n_inliers: int = 0
    updated: bool = False
    parallax_px: float = 0.0  # mediana del desplazamiento de los puntos entre dos cuadros: ~0 si la cámara está quieta


class MonocularVO:
    def __init__(self, K: np.ndarray, scale: float = 1.0, max_corners: int = 400,
                 min_tracked: int = 120, min_parallax_px: float = 1.0, min_inliers: int = 15) -> None:
        self.K, self.scale = K, scale
        self.max_corners, self.min_tracked = max_corners, min_tracked
        self.min_parallax_px, self.min_inliers = min_parallax_px, min_inliers
        self.R_w = np.eye(3)
        self.t_w = np.zeros(3)
        self.trajectory: list[tuple[float, float]] = [(0.0, 0.0)]  # (x, z) vista cenital
        self._prev_gray: np.ndarray | None = None
        self._prev_pts: np.ndarray | None = None

    def reanclar(self, K: np.ndarray) -> None:
        """Cambió el tamaño del cuadro (el celular giró): nueva calibración y se vuelve a empezar a seguir puntos."""
        self.K = K
        self._prev_gray = self._prev_pts = None

    def _detect(self, gray: np.ndarray, exclude_boxes=None) -> np.ndarray:
        mask = None
        if exclude_boxes:
            mask = np.full(gray.shape[:2], 255, np.uint8)
            for x1, y1, x2, y2 in exclude_boxes:
                mask[max(int(y1), 0):int(y2), max(int(x1), 0):int(x2)] = 0
        pts = cv2.goodFeaturesToTrack(gray, self.max_corners, 0.01, 8, mask=mask)
        return np.empty((0, 1, 2), np.float32) if pts is None else pts

    def _state(self, n_tracked=0, n_inliers=0, updated=False, parallax=0.0) -> VOState:
        yaw = math.degrees(math.atan2(self.R_w[0, 2], self.R_w[2, 2]))
        return VOState(self.t_w.copy(), yaw, n_tracked, n_inliers, updated, parallax)

    def update(self, gray: np.ndarray, exclude_boxes=None) -> VOState:
        if self._prev_gray is None or self._prev_pts is None or len(self._prev_pts) < 8:
            self._prev_gray, self._prev_pts = gray, self._detect(gray, exclude_boxes)
            return self._state()

        nxt, st, _ = cv2.calcOpticalFlowPyrLK(self._prev_gray, gray, self._prev_pts, None,
                                              winSize=(21, 21), maxLevel=3)
        ok = st.ravel() == 1
        p0, p1 = self._prev_pts[ok].reshape(-1, 2), nxt[ok].reshape(-1, 2)
        parallax = float(np.median(np.linalg.norm(p1 - p0, axis=1))) if len(p1) >= 8 else 0.0
        state = self._state(n_tracked=len(p1), parallax=parallax)

        if len(p1) >= 8 and parallax >= self.min_parallax_px:
            res = estimate_relative_pose(p0, p1, self.K)
            if res is not None and res[2] >= self.min_inliers:
                R, t, n_in = res
                self.R_w, self.t_w = integrate_pose(self.R_w, self.t_w, R, t, self.scale)
                self.trajectory.append((float(self.t_w[0]), float(self.t_w[2])))
                state = self._state(len(p1), n_in, True, parallax)

        if len(p1) < self.min_tracked:
            self._prev_pts = self._detect(gray, exclude_boxes)
        else:
            self._prev_pts = p1.reshape(-1, 1, 2).astype(np.float32)
        self._prev_gray = gray
        return state

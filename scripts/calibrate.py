"""Calibración de cámara con tablero de ajedrez. Guarda K y coeficientes de distorsión en calib.npz.
Uso: python scripts/calibrate.py --source 0 --cols 9 --rows 6   (c = capturar vista, s = calibrar y guardar)
Cols/rows = esquinas INTERNAS del tablero. Capturar ≥15 vistas con distintas poses; no cambiar zoom/enfoque después."""
import _bootstrap  # noqa: F401
import argparse
from pathlib import Path

import cv2
import numpy as np

from visionint.capture import VideoSource

ap = argparse.ArgumentParser()
ap.add_argument("--source", default="0")
ap.add_argument("--cols", type=int, default=9)
ap.add_argument("--rows", type=int, default=6)
ap.add_argument("--square", type=float, default=1.0, help="lado del cuadro (cualquier unidad)")
ap.add_argument("--out", type=Path, default=Path("calib.npz"))
a = ap.parse_args()

objp = np.zeros((a.rows * a.cols, 3), np.float32)
objp[:, :2] = np.mgrid[0:a.cols, 0:a.rows].T.reshape(-1, 2) * a.square
obj_pts, img_pts, size = [], [], None
crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.001)

with VideoSource(a.source, 1280, 720) as src:
    while True:
        ok, frame = src.read()
        if not ok:
            break
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        size = gray.shape[::-1]
        found, corners = cv2.findChessboardCorners(gray, (a.cols, a.rows))
        view = frame.copy()
        if found:
            corners = cv2.cornerSubPix(gray, corners, (11, 11), (-1, -1), crit)
            cv2.drawChessboardCorners(view, (a.cols, a.rows), corners, found)
        cv2.putText(view, f"vistas: {len(obj_pts)}  [c]=capturar [s]=calibrar [q]=salir", (8, 20),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2, cv2.LINE_AA)
        cv2.imshow("Calibracion", view)
        k = cv2.waitKey(1) & 0xFF
        if k == ord("c") and found:
            obj_pts.append(objp); img_pts.append(corners)
        elif k == ord("s") and len(obj_pts) >= 10:
            rms, K, dist, _, _ = cv2.calibrateCamera(obj_pts, img_pts, size, None, None)
            np.savez(a.out, K=K, dist=dist, size=np.array(size), rms=rms)
            print(f"Calibración guardada en {a.out}\nRMS reproyección: {rms:.3f} px (bueno < 1.0)\nK=\n{K}")
            break
        elif k == ord("q"):
            break
cv2.destroyAllWindows()

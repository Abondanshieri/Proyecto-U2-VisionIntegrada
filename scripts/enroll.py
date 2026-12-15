"""Registra a una persona AUTORIZADA en la galería (solo embeddings, nunca imágenes).
Requiere consentimiento informado y expreso de la persona (Ley 29733: dato biométrico = dato sensible).
Uso: python scripts/enroll.py --name ana --source 0   (c = capturar muestra, s = guardar y salir, q = cancelar)"""
import _bootstrap  # noqa: F401
import argparse

import cv2

from visionint.capture import VideoSource
from visionint.config import Config
from visionint.face import FaceEngine, Gallery, plantillas

ap = argparse.ArgumentParser()
ap.add_argument("--name", required=True)
ap.add_argument("--source", default="0")
ap.add_argument("--samples", type=int, default=5)
a = ap.parse_args()

cfg = Config()
engine = FaceEngine(cfg.face_detector, cfg.face_recognizer, cfg.face_score)
gallery = Gallery.load(cfg.gallery_path)
taken = 0
with VideoSource(a.source, cfg.width, cfg.height) as src:
    while True:
        ok, frame = src.read()
        if not ok:
            break
        faces = engine.detect(frame)
        view = frame.copy()
        for f in faces:
            x, y, w, h = map(int, f[:4])
            cv2.rectangle(view, (x, y), (x + w, y + h), (60, 200, 60), 2)
        cv2.putText(view, f"{a.name}: {taken}/{a.samples}  [c]=capturar [s]=guardar [q]=cancelar", (8, 20),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
        cv2.imshow("Enrolamiento", view)
        k = cv2.waitKey(1) & 0xFF
        if k == ord("c") and len(faces) == 1:
            for v in plantillas(engine, frame, faces[0]):
                gallery.add(a.name, v)
            taken += 1
        elif k == ord("s") and taken:
            gallery.save(cfg.gallery_path)
            print(f"Guardadas {taken} muestras de {a.name} en {cfg.gallery_path}")
            break
        elif k == ord("q"):
            print("Cancelado, no se guardó nada.")
            break
cv2.destroyAllWindows()

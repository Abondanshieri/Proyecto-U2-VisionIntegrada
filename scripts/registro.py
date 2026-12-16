"""Registro suelto (scripts/examen.py ya lo incluye junto con la ronda: usa ese). Levanta la página de registro. En otra terminal: ngrok http 8000 (el link https es el que se comparte;
<link>/qr muestra el código para proyectarlo).
Uso: python scripts/registro.py            | python scripts/registro.py --borrar  (elimina todos los rostros)"""
import _bootstrap  # noqa: F401
import argparse

import uvicorn

from visionint.config import Config
from visionint.face import FaceEngine
from visionint.registro import crear_app

ap = argparse.ArgumentParser()
ap.add_argument("--port", type=int, default=8000)
ap.add_argument("--borrar", action="store_true", help="borra la galería y sale")
ap.add_argument("--quitar", nargs="+", metavar="CODIGO", help="quita solo esos códigos (p. ej. uno mal escrito) y sale")
a = ap.parse_args()

cfg = Config()
if a.quitar:
    from visionint.face import Gallery
    g = Gallery.load(cfg.gallery_path)
    antes = set(g.names)
    for c in a.quitar:
        g.remove(c)
    g.save(cfg.gallery_path)
    print("Quitados:", sorted(antes & set(a.quitar)) or "ninguno (no estaban)", "| quedan:", sorted(set(g.names)))
elif a.borrar:
    cfg.gallery_path.unlink(missing_ok=True)
    print("Galería borrada.")
else:
    motor = FaceEngine(cfg.face_detector, cfg.face_recognizer, cfg.face_score)
    print(f"Registro en http://127.0.0.1:{a.port}  ·  para compartir: ngrok http {a.port}")
    uvicorn.run(crear_app(motor, cfg.gallery_path, cfg.face_threshold), host="127.0.0.1", port=a.port, log_level="warning")

"""Programa del examen: abre el panel en el navegador (ponlo en la ViewBoard y pulsa F11).
Uso: python scripts/examen.py                 (cámara 0)
     python scripts/examen.py --camara 1      (otra cámara, p. ej. la de la pantalla)
     python scripts/examen.py --camara http://192.168.43.1:8080/video   (celular)"""
import _bootstrap  # noqa: F401
import argparse
import threading
import webbrowser

import uvicorn

from visionint.capture import VideoSource
from visionint.config import MODELS, Config
from visionint.motor_examen import MotorExamen
from visionint.panel import crear_panel

ap = argparse.ArgumentParser()
ap.add_argument("--camara", default="0")
ap.add_argument("--ancho", type=int, default=1920, help="resolución pedida: más ancho, más alcance")
ap.add_argument("--alto", type=int, default=1080)
ap.add_argument("--puerto", type=int, default=8100)
ap.add_argument("--modelo", choices=("n", "s"), default="n", help="yolo11n (rápido) o yolo11s (más preciso, 2,6x más lento)")
a = ap.parse_args()

cfg = Config(source=a.camara, yolo_model=MODELS / f"yolo11{a.modelo}.pt", imgsz=640, conf=0.25, classes=(0, 67), width=a.ancho, height=a.alto)
motor = MotorExamen(cfg, lambda: VideoSource(cfg.source, cfg.width, cfg.height))
motor.arrancar()
url = f"http://127.0.0.1:{a.puerto}"
print(f"Panel en {url}  ·  Ctrl+C para salir")
threading.Timer(1.5, webbrowser.open, [url]).start()
uvicorn.run(crear_panel(motor), host="127.0.0.1", port=a.puerto, log_level="warning",
            timeout_graceful_shutdown=1)  # el video abierto no debe impedir cerrar con Ctrl+C

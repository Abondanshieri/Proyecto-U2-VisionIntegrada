"""Programa del examen: abre el panel en el navegador (ponlo en la ViewBoard y toca el botón de pantalla completa).
Sirve además, por el puerto público (el que abre ngrok), el REGISTRO y la RONDA del vigilante.
Uso: python scripts/examen.py                 (cámara 0)
     python scripts/examen.py --camara 1      (otra cámara, p. ej. la de la pantalla)
     python scripts/examen.py --camara http://192.168.43.1:8080/video   (celular como cámara fija)
     python scripts/examen.py --modelo s      (detector más preciso y 2,6x más lento)
Abre ngrok por su cuenta (si no hay uno abierto) y sirve el registro y la ronda con UN solo enlace.
Si el puerto 8000 ya lo usa scripts/registro.py, ciérralo: este programa ya incluye el registro."""
import _bootstrap  # noqa: F401
import argparse
import atexit
import shutil
import socket
import subprocess
import threading
import time
import webbrowser
from pathlib import Path

import uvicorn

from visionint.capture import VideoSource
from visionint.config import MODELS, Config
from visionint.face import FaceEngine
from visionint.motor_examen import MotorExamen
from visionint.panel import crear_panel, url_registro
from visionint.registro import crear_app
from visionint.ronda import rutas_ronda

ap = argparse.ArgumentParser()
ap.add_argument("--camara", default="0", help="índice, archivo, url o `env`; `ninguna` = no usar ninguna cámara (solo registro y ronda)")
ap.add_argument("--rotar", type=int, default=0, choices=(0, 90, 180, 270), help="girar la imagen de la cámara (celular puesto de lado o al revés)")
ap.add_argument("--recortar", default="", help="quedarse solo con una parte de la imagen: 'centro' (de 28 % hacia abajo: sin techo ni telón, suponiendo el iPhone en el centro del frente) o x1,y1,x2,y2 en fracciones")
ap.add_argument("--tapar", default="", help="zonas a ignorar: 'iphone' (recuadro y texto de IP Camera Lite) o rectángulos x1,y1,x2,y2 en fracciones, separados por ;")
ap.add_argument("--respaldo", default="0", help="cámara de reserva si la principal se cae (por defecto la webcam, 0; 'ninguno' la desactiva)")
ap.add_argument("--ancho", type=int, default=1920, help="resolución pedida: más ancho, más alcance")
ap.add_argument("--alto", type=int, default=1080)
ap.add_argument("--puerto", type=int, default=8100, help="panel de la pizarra (solo local)")
ap.add_argument("--publico", type=int, default=8000, help="registro y ronda (el que abre ngrok)")
ap.add_argument("--sin-navegador", action="store_true", help="no abrir el navegador al arrancar")
ap.add_argument("--sin-ngrok", action="store_true", help="no abrir ngrok (solo pruebas locales)")
ap.add_argument("--modelo", choices=("n", "s"), default="n", help="yolo11n (rápido) o yolo11s (más preciso, 2,6x más lento)")
a = ap.parse_args()

PRESETS = {"iphone": [(0.62, 0.03, 0.97, 0.38), (0.0, 0.0, 0.68, 0.24)]}  # recuadro de la 2.ª cámara y texto de IP Camera Lite (1440x1080)
RECORTES = {"centro": (0.0, 0.28, 1.0, 1.0)}
RECORTE = RECORTES.get(a.recortar) or (tuple(float(v) for v in a.recortar.split(",")) if a.recortar.strip() else None)
ZONAS = PRESETS.get(a.tapar) or [tuple(float(v) for v in z.split(",")) for z in a.tapar.split(";") if z.strip()]
cfg = Config(source=a.camara, yolo_model=MODELS / f"yolo11{a.modelo}.pt", imgsz=640, conf=0.25, classes=(0, 63, 67),
             width=a.ancho, height=a.alto)
SIN_CAMARA = a.camara == "ninguna"  # solo registro y ronda: la webcam queda libre para el navegador (p. ej. la página de registro)
RESPALDO = None if SIN_CAMARA or a.respaldo in ("", "ninguno") or a.respaldo == a.camara else (lambda: VideoSource(a.respaldo, 1280, 720))


def _sin_camara():
    raise RuntimeError("apagada a propósito (--camara ninguna): la webcam está libre para otras páginas")


motor = MotorExamen(cfg, _sin_camara if SIN_CAMARA else (lambda: VideoSource(cfg.source, cfg.width, cfg.height, a.rotar, ZONAS, RECORTE)), RESPALDO)
motor.arrancar()


def puerto_libre(p: int) -> bool:
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", p)) != 0


if puerto_libre(a.publico):
    publica = crear_app(FaceEngine(cfg.face_detector, cfg.face_recognizer, cfg.face_score), cfg.gallery_path, cfg.face_threshold)
    rutas_ronda(publica, motor.ronda, motor.token)
    threading.Thread(target=uvicorn.run, args=(publica,), kwargs=dict(host="127.0.0.1", port=a.publico, log_level="warning"),
                     daemon=True).start()
    print(f"Registro y ronda en http://127.0.0.1:{a.publico}  ·  para compartir: ngrok http {a.publico}")
else:
    print(f"AVISO: el puerto {a.publico} ya está en uso (¿scripts/registro.py?). Ciérralo y vuelve a abrir: sin eso no hay ronda.")



def abrir_ngrok(puerto: int) -> None:
    if url_registro():
        print("ngrok ya estaba abierto: se usa ese.")
        return
    exe = shutil.which("ngrok") or r"D:\Dev Tools\ngrok\ngrok.exe"
    if not Path(exe).exists():
        print("AVISO: no encontré ngrok; ábrelo con: ngrok http", puerto)
        return
    proceso = subprocess.Popen([exe, "http", str(puerto)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    atexit.register(proceso.terminate)  # solo se cierra el que abrió este programa
    for _ in range(30):
        if url_registro():
            return
        time.sleep(0.5)
    print("AVISO: ngrok no respondió; revisa tu cuenta o ábrelo a mano.")


if not a.sin_ngrok:
    abrir_ngrok(a.publico)
    print("Enlace público:", url_registro() or "(sin ngrok)", " · los dos códigos QR están en el botón de la pizarra")

url = f"http://127.0.0.1:{a.puerto}"
print(f"Panel en {url}  ·  Ctrl+C para salir")
if not a.sin_navegador:
    threading.Timer(1.5, webbrowser.open, [url]).start()
uvicorn.run(crear_panel(motor), host="127.0.0.1", port=a.puerto, log_level="warning", timeout_graceful_shutdown=1)

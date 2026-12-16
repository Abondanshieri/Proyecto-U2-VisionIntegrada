"""Mide si la segunda mirada (recortes alrededor de cada rostro) detecta más celulares y laptops que la pasada completa.
Con el programa del examen CERRADO (usa la webcam). Alguien sentado frente a la cámara muestra un celular (o laptop) a distintas distancias.
Uso:  python scripts/medir_aparatos.py --segundos 20 [--nombre Celular]"""
import _bootstrap  # noqa: F401
import argparse
import time

import cv2
import numpy as np

from visionint.config import Config, MODELS
from visionint.detector import BuscadorRecortes, NOMBRES_APARATO, regiones_de_cabezas, regiones_de_rostros
from visionint.face import FaceEngine

ap = argparse.ArgumentParser()
ap.add_argument("--segundos", type=float, default=20)
ap.add_argument("--nombre", default="Celular", choices=sorted(NOMBRES_APARATO.values()) + ["Audífonos", "Tableta"])
a = ap.parse_args()
cfg = Config(yolo_model=MODELS / "yolo11n.pt", imgsz=640, conf=0.25, classes=(0, 63, 67))
caras = FaceEngine(cfg.face_detector, cfg.face_recognizer, cfg.face_score)
CABEZA = a.nombre in ("Audífonos", "Tableta")  # estos salen del modelo de Open Images y se buscan alrededor de la cabeza
buscador = BuscadorRecortes(cfg, clases=(244, 516), conf=0.35, pesos=MODELS / "yolov8n-oiv7.onnx", nombres={244: "Audífonos", 516: "Tableta"}) if CABEZA else BuscadorRecortes(cfg, conf=0.25)
cam = cv2.VideoCapture(0, cv2.CAP_DSHOW); cam.set(3, 1280); cam.set(4, 720)
cuadros = con_cara = completa = recorte = ambas = 0
tam_completa, tam_recorte = [], []
print(f"Muestra un {a.nombre.lower()} frente a la cámara durante {a.segundos:.0f} s: cerca, a un brazo, a dos metros, sobre la mesa, en la mano…", flush=True)
t0 = time.time()
while time.time() - t0 < a.segundos:
    ok, im = cam.read()
    if not ok:
        continue
    cuadros += 1
    filas = caras.detect(im, ancho_max=1280)
    if not len(filas):
        continue
    con_cara += 1
    entera = [d for d in buscador.buscar(im, [(0, 0, im.shape[1], im.shape[0])]) if d.nombre == a.nombre]   # pasada completa (como hoy)
    cajas_c = [tuple(map(float, f[:4])) for f in filas]
    zonas = regiones_de_cabezas(cajas_c, im.shape[:2], 6) if CABEZA else regiones_de_rostros(cajas_c, im.shape[:2], 6)
    recortada = [d for d in buscador.buscar(im, zonas) if d.nombre == a.nombre] if zonas else []                # segunda mirada
    completa += bool(entera); recorte += bool(recortada); ambas += bool(entera or recortada)
    tam_completa += [d.box[2] - d.box[0] for d in entera]; tam_recorte += [d.box[2] - d.box[0] for d in recortada]
cam.release()
p = lambda n, d: f"{100 * n / d:5.1f} %" if d else "   -   "
print(f"\n{cuadros} cuadros, {con_cara} con un rostro a la vista (la segunda mirada solo busca alrededor de rostros)")
print(f"  pasada completa (como hasta hoy):  {completa:4d} cuadros con {a.nombre.lower()}  = {p(completa, con_cara)}   ancho mediano {np.median(tam_completa) if tam_completa else 0:.0f} px")
print(f"  segunda mirada (recortes):         {recorte:4d} cuadros con {a.nombre.lower()}  = {p(recorte, con_cara)}   ancho mediano {np.median(tam_recorte) if tam_recorte else 0:.0f} px")
print(f"  cualquiera de las dos:             {ambas:4d} cuadros                       = {p(ambas, con_cara)}")

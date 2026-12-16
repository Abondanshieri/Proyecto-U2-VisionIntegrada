"""Calibra el umbral de reconocimiento con datos EN VIVO: cuánto se parece una persona a sí misma y a los demás inscritos.
Cada persona se sienta frente a la cámara y se corre una vez:  python scripts/calibrar_reconocimiento.py --codigo 201234
(solo la webcam: cierra antes el programa del examen). Se acumula en outputs/calibracion.json. Al final:  --resumen
Con --lejos se repite cada toma reducida a 90/64/48/36 px de cara: simula la distancia sin moverse."""
import _bootstrap  # noqa: F401
import argparse
import json
import time
from pathlib import Path

import cv2
import numpy as np

from visionint.config import Config
from visionint.face import FaceEngine, Gallery, calidad_toma, nitidez_cara
from visionint.memoria import MemoriaRostro

ap = argparse.ArgumentParser()
ap.add_argument("--codigo", help="quién está frente a la cámara (debe estar inscrito)")
ap.add_argument("--segundos", type=float, default=12)
ap.add_argument("--camara", default="0")
ap.add_argument("--lejos", action="store_true", help="repite cada toma reducida para simular la distancia")
ap.add_argument("--resumen", action="store_true", help="no mide: resume lo acumulado y propone el umbral")
a = ap.parse_args()
cfg, ARCHIVO = Config(), Path("outputs") / "calibracion.json"
datos = json.loads(ARCHIVO.read_text(encoding="utf-8")) if ARCHIVO.exists() else []


def resumir() -> None:
    if not datos:
        print("Todavía no hay mediciones.")
        return
    print(f"\n{len(datos)} muestras de {sorted({d['codigo'] for d in datos})}")
    for top in sorted({d.get("top", 1) for d in datos}):
        print(f"\n=== puntaje con {'el MEJOR vector' if top == 1 else 'la media de los ' + str(top) + ' mejores'} de cada persona ===")
        resumir_top(top)


def resumir_top(top):
    datos_top = [d for d in datos if d.get("top", 1) == top]
    print(f"{'tamaño':>10s} {'n':>5s} | {'propia: mín':>11s} {'p5':>6s} {'mediana':>8s} | {'ajena: mediana':>14s} {'p99':>6s} {'máx':>6s} | umbral sugerido")
    sug = []
    for esc in sorted({d["ancho"] for d in datos_top}, reverse=True):
        m = [d for d in datos_top if d["ancho"] == esc]
        pro = np.array([d["propia"] for d in m]); aje = np.array([d["ajena"] for d in m])
        s = (np.percentile(aje, 99) + np.percentile(pro, 5)) / 2 if len(pro) >= 5 and len(aje) >= 5 else float("nan")
        sug.append(s)
        print(f"{esc:>7d} px {len(m):5d} | {pro.min():11.3f} {np.percentile(pro, 5):6.3f} {np.median(pro):8.3f} | {np.median(aje):14.3f} {np.percentile(aje, 99):6.3f} {aje.max():6.3f} | {s:.3f}")
    todas_pro = np.array([d["propia"] for d in datos_top]); todas_aje = np.array([d["ajena"] for d in datos_top])
    print(f"\nTODAS: propia p5 {np.percentile(todas_pro, 5):.3f}  ·  ajena p99 {np.percentile(todas_aje, 99):.3f}  ·  ajena máx {todas_aje.max():.3f}")
    print(f"umbral actual: {cfg.face_threshold}  ->  falsas aceptaciones con ese umbral: {(todas_aje >= cfg.face_threshold).mean() * 100:.1f} %   falsos rechazos: {(todas_pro < cfg.face_threshold).mean() * 100:.1f} %")
    ok = [s for s in sug if s == s]
    if ok:
        print(f"umbral sugerido (punto medio entre lo más alto de los ajenos y lo más bajo de los propios, tamaño por tamaño): entre {min(ok):.3f} y {max(ok):.3f}")


if a.resumen:
    resumir()
    raise SystemExit
g = Gallery.load(cfg.gallery_path)
if a.codigo and a.codigo not in g.names:
    raise SystemExit(f"{a.codigo} no está inscrito. Inscritos: {sorted(set(g.names))}")
motor = FaceEngine(cfg.face_detector, cfg.face_recognizer, cfg.face_score)
cam = cv2.VideoCapture(int(a.camara), cv2.CAP_DSHOW)
cam.set(cv2.CAP_PROP_FRAME_WIDTH, 1280); cam.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
print(f"Midiendo {a.segundos:.0f} s frente a la cámara como {a.codigo or '(alguien no inscrito)'}. Mira a la cámara y muévete un poco." , flush=True)
memorias: dict[int, MemoriaRostro] = {}
t0, n = time.time(), 0
ANCHOS = [None, 90, 64, 48, 36] if a.lejos else [None]
while time.time() - t0 < a.segundos:
    ok, im = cam.read()
    if not ok:
        continue
    caras = motor.detect(im)
    if not len(caras):
        continue
    f = caras[int(np.argmax(caras[:, 2]))]
    for ancho in ANCHOS:
        img, fila = im, f
        if ancho:
            k = ancho / float(f[2])
            if k >= 1:
                continue
            img = cv2.resize(im, None, fx=k, fy=k, interpolation=cv2.INTER_AREA); fila = np.array(f, np.float32); fila[:14] *= k
        v = motor.embed_vivo(img, fila)
        mem = memorias.setdefault(ancho or 0, MemoriaRostro())
        mem.agregar(v, calidad_toma(nitidez_cara(img, fila)))
        for top in (1, 3):  # con el mejor vector de cada persona (como funciona hoy) o con la media de sus 3 mejores
            puntajes = g.puntajes(mem.vector(), top)  # como en el programa: se promedian las mejores tomas
            if a.codigo:
                propia = puntajes[a.codigo]; ajena = max(s for c, s in puntajes.items() if c != a.codigo)
            else:
                propia, ajena = float("nan"), max(puntajes.values())
            datos.append({"codigo": a.codigo or "-", "top": top, "ancho": int(ancho or round(float(f[2]) / 10) * 10), "propia": propia if propia == propia else -1.0, "ajena": ajena, "hora": time.strftime("%H:%M:%S")})
    n += 1
cam.release()
ARCHIVO.parent.mkdir(exist_ok=True); ARCHIVO.write_text(json.dumps(datos), encoding="utf-8")
print(f"{n} cuadros medidos.")
resumir()

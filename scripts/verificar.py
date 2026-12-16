"""Revisión de punta a punta antes de exponer: ¿está todo listo? Un solo comando, con el programa del examen ya abierto.
Uso:  python scripts/verificar.py            (no toca el examen)
      python scripts/verificar.py --examen   (además inicia y termina un examen de prueba: borra las alertas anteriores)
Cada línea: OK / AVISO (conviene mirarlo) / FALLA (así no se puede). Termina con código 1 si hay alguna FALLA."""
import _bootstrap  # noqa: F401
import argparse
import ctypes
import json
import struct
import sys
import time
import urllib.request
from pathlib import Path

import cv2
import numpy as np

RAIZ = Path(__file__).resolve().parents[1]
PANEL, LOCAL = "http://127.0.0.1:8100", "http://127.0.0.1:8000"
ap = argparse.ArgumentParser()
ap.add_argument("--examen", action="store_true", help="inicia y termina un examen de prueba")
a = ap.parse_args()
filas: list[tuple[str, str, str]] = []


def pedir(url, metodo="GET", espera=6.0, cabeceras=None):
    rq = urllib.request.Request(url, method=metodo, headers=cabeceras or {})
    with urllib.request.urlopen(rq, timeout=espera) as r:
        return json.load(r)


def chequeo(nombre):
    def deco(f):
        try:
            nivel, detalle = f()
        except Exception as e:  # noqa: BLE001
            nivel, detalle = "FALLA", f"{type(e).__name__}: {str(e)[:90]}"
        filas.append((nivel, nombre, detalle))
        return f
    return deco


estado: dict = {}


@chequeo("Programa del examen (panel)")
def _():
    estado.update(pedir(PANEL + "/api/estado"))
    return "OK", f"responde; {estado['inscritos']} inscritos"


@chequeo("Cámara")
def _():
    e = estado
    if e["error"]:
        return "FALLA", e["error"]
    if e["ritmo"]["video"] < 5:
        return "AVISO", f"cámara {e['camara']} a solo {e['ritmo']['video']} cuadros/s (la imagen se verá entrecortada)"
    return ("AVISO" if e["camara"] == "respaldo" else "OK"), f"{e['camara']}, {e['ritmo']['video']} cuadros/s, {e['tamano'][0]}x{e['tamano'][1]}" + (" (la principal no responde)" if e["camara"] == "respaldo" else "")


@chequeo("Búsqueda de rostros y objetos")
def _():
    r = estado["ritmo"]
    return ("OK" if r["rostros"] >= 1 and r["objetos"] >= 1 else "AVISO"), f"rostros {r['rostros']}/s, objetos {r['objetos']}/s"


@chequeo("Inscritos")
def _():
    n = estado["inscritos"]
    return ("OK" if n >= 3 else "AVISO"), f"{n} inscritos" + ("" if n >= 3 else " (comparte el enlace del registro)")


@chequeo("Registro local (puerto 8000)")
def _():
    t = pedir(LOCAL + "/api/total")["total"]
    return ("OK" if t == estado["inscritos"] else "AVISO"), f"{t} inscritos en el registro" + ("" if t == estado["inscritos"] else f" (el panel cuenta {estado['inscritos']}: espera unos segundos)")


publica = {"url": None}


@chequeo("Enlace público (ngrok)")
def _():
    t = pedir("http://127.0.0.1:4040/api/tunnels", espera=4)["tunnels"]
    publica["url"] = next(x["public_url"] for x in t if x["public_url"].startswith("https"))
    total = pedir(publica["url"] + "/api/total", cabeceras={"ngrok-skip-browser-warning": "1"}, espera=15)["total"]
    return "OK", f"{publica['url']} responde ({total} inscritos)"


@chequeo("Ronda del vigilante (cuadro de prueba por el WebSocket)")
def _():
    from websockets.sync.client import connect
    k = (RAIZ / "gallery" / "ronda.clave").read_text(encoding="utf-8").strip()
    pedir(f"{LOCAL}/ronda/api/iniciar?k={k}", "POST")
    try:
        with connect(f"ws://127.0.0.1:8000/ronda/ws?k={k}", max_size=None, open_timeout=5) as ws:
            ws.send(cv2.imencode(".jpg", np.zeros((240, 320, 3), np.uint8))[1].tobytes())
            d = json.loads(ws.recv(timeout=8))
    finally:
        pedir(f"{LOCAL}/ronda/api/terminar?k={k}", "POST")
    ok = d.get("activa") and "rostros" in d and "caras" in d and "pendientes" in d and "tarea" in d
    return ("OK" if ok else "FALLA"), "responde con rostros, celulares y la lista por verificar" if ok else f"respuesta inesperada: {list(d)}"


@chequeo("Datos guardados (solo vectores, nunca fotos)")
def _():
    malos = [p.name for p in (RAIZ / "gallery").iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".bmp", ".mp4", ".avi")]
    return ("FALLA", f"hay imágenes en gallery/: {malos}") if malos else ("OK", "gallery/ solo tiene " + ", ".join(sorted(p.name for p in (RAIZ / 'gallery').iterdir())))


@chequeo("Energía de la laptop")
def _():
    class Estado(ctypes.Structure):
        _fields_ = [("ac", ctypes.c_ubyte), ("flag", ctypes.c_ubyte), ("pct", ctypes.c_ubyte), ("reservado", ctypes.c_ubyte), ("seg", ctypes.c_uint32), ("total", ctypes.c_uint32)]  # SYSTEM_POWER_STATUS
    s = Estado(); ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s))
    enchufada = s.ac == 1
    pct = "?" if s.pct == 255 else s.pct
    return ("OK" if enchufada or (s.pct != 255 and s.pct >= 60) else "AVISO"), f"{'enchufada' if enchufada else 'con batería'}, {pct} %" + ("" if enchufada else " (conéctala al cargador)")


@chequeo("Pantalla del ViewBoard (HDMI)")
def _():
    n = ctypes.windll.user32.GetSystemMetrics(80)
    return ("OK" if n >= 2 else "AVISO"), f"{n} pantalla(s) detectada(s)" + ("" if n >= 2 else ": el View no está conectado o no tiene señal")


@chequeo("Internet")
def _():
    urllib.request.urlopen("https://example.com", timeout=6).read(10)
    return "OK", "hay salida a internet"


if a.examen:
    @chequeo("Examen de prueba (iniciar y terminar)")
    def _():
        pedir(PANEL + "/api/iniciar", "POST")
        time.sleep(3)
        e = pedir(PANEL + "/api/estado")
        if not e["iniciado"]:
            return "FALLA", "no quedó iniciado"
        pedir(PANEL + "/api/terminar", "POST")
        d = pedir(PANEL + "/api/estado")
        return ("OK" if not d["iniciado"] else "FALLA"), f"inició, vio {len(e['lugares'])} rostro(s), terminó"

iconos = {"OK": "[ OK ]", "AVISO": "[AVISO]", "FALLA": "[FALLA]"}
print(f"\nVerificación {time.strftime('%d/%m/%Y %H:%M:%S')}\n")
for nivel, nombre, detalle in filas:
    print(f"{iconos[nivel]} {nombre}: {detalle}")
fallas = sum(n == "FALLA" for n, *_ in filas); avisos = sum(n == "AVISO" for n, *_ in filas)
print(f"\n{len(filas)} revisiones: {len(filas) - fallas - avisos} bien, {avisos} aviso(s), {fallas} falla(s).")
sys.exit(1 if fallas else 0)

"""Arranca el programa del examen con el iPhone como cámara fija, a partir del enlace que muestra la app IP Camera Lite.
Uso:  python scripts/iniciar_con_iphone.py "ipcamera:///#eyJ1cmwiOi..."
      python scripts/iniciar_con_iphone.py --sin-iphone        (solo la webcam)
Cierra con calma el programa anterior (si lo hay), elige la dirección que ve esta laptop y espera a que llegue imagen.
La clave de la cámara viaja por una variable de entorno: no queda en la línea de comandos."""
import _bootstrap  # noqa: F401
import argparse
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from visionint.iphone import con_credenciales, decodificar_enlace, direccion_alcanzable, ocultar_clave

RAIZ = Path(__file__).resolve().parents[1]
PANEL = "http://127.0.0.1:8100"

ap = argparse.ArgumentParser()
ap.add_argument("enlace", nargs="?", help="el enlace ipcamera:// que muestra la app (o una url http)")
ap.add_argument("--sin-iphone", action="store_true")
ap.add_argument("--recortar", default="centro", help="por defecto se supone el iPhone en el centro del frente y se descarta el techo (28 %% de arriba); '' para no recortar")
ap.add_argument("--rotar", type=int, default=0, choices=(0, 90, 180, 270))
a = ap.parse_args()


def ip_y_puerta() -> tuple[str | None, str | None]:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
    except OSError:
        ip = None
    finally:
        s.close()
    puerta, mejor = None, 10**9
    for linea in subprocess.run(["route", "print", "-4", "0.0.0.0"], capture_output=True, text=True, errors="replace").stdout.splitlines():
        m = re.match(r"\s*0\.0\.0\.0\s+0\.0\.0\.0\s+(\d+\.\d+\.\d+\.\d+)\s+(\d+\.\d+\.\d+\.\d+)\s+(\d+)", linea)  # sirve en cualquier idioma
        if m and int(m.group(3)) < mejor:
            puerta, mejor = m.group(1), int(m.group(3))
    return ip, puerta


def panel(ruta: str, metodo: str = "GET", espera: float = 4.0):
    rq = urllib.request.Request(PANEL + ruta, method=metodo)
    with urllib.request.urlopen(rq, timeout=espera) as r:
        return json.load(r)


def cerrar_anterior() -> None:
    try:
        panel("/api/estado", espera=2.0)
    except OSError:
        return  # no había programa
    print("Cerrando con calma el programa anterior...")
    try:
        panel("/api/salir", "POST")
    except OSError:
        pass
    for _ in range(30):
        time.sleep(1)
        try:
            panel("/api/estado", espera=1.0)
        except OSError:
            time.sleep(2)  # que la cámara alcance a soltarse del todo
            return
    sys.exit("El programa anterior no se cerró. Ciérralo a mano y vuelve a intentar.")


entorno = dict(os.environ)
args = [sys.executable, "-u", str(RAIZ / "scripts" / "examen.py"), "--sin-navegador"]
if a.sin_iphone or not a.enlace:
    args += ["--camara", "0", "--ancho", "1280", "--alto", "720"]
    print("Cámara: la webcam de la laptop.")
else:
    datos = decodificar_enlace(a.enlace)
    ip, puerta = ip_y_puerta()
    url, motivo = direccion_alcanzable(datos["url"], ip, puerta)
    entorno["VEEDOR_CAMARA"] = con_credenciales(url, datos["user"], datos["password"])
    print(f"Cámara: iPhone en {ocultar_clave(entorno['VEEDOR_CAMARA'])}\n  ({motivo})  · laptop {ip}, puerta de enlace {puerta}")
    args += ["--camara", "env", "--respaldo", "0"] + (["--rotar", str(a.rotar)] if a.rotar else []) + (["--recortar", a.recortar] if a.recortar else [])

cerrar_anterior()
registro = Path(tempfile.gettempdir()) / "veedor_programa.log"
proceso = subprocess.Popen(args, cwd=RAIZ, env=entorno, stdout=open(registro, "w"), stderr=subprocess.STDOUT,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0))
print(f"Programa arrancado (PID {proceso.pid}). Registro: {registro}")
for i in range(40):
    time.sleep(3)
    try:
        e = panel("/api/estado")
    except OSError:
        continue
    if e["ritmo"]["video"] > 1 and not e["error"]:
        print(f"Listo: cámara {e['camara']}, {e['ritmo']['video']} cuadros/s, imagen {e['tamano'][0]}x{e['tamano'][1]}, {e['inscritos']} inscritos.")
        break
    if i % 3 == 2:
        print(f"  esperando imagen... ({e['error'] or 'conectando'})")
else:
    print("AVISO: todavía no llega imagen; revisa que la app esté abierta, con el servidor iniciado y la pantalla encendida. El programa seguirá intentando (y usará la webcam si el iPhone no responde).")
print("Panel:", PANEL, " · para salir sin romper la cámara: POST", PANEL + "/api/salir")

"""Registro de rostros por web. El celular envía 3 fotos; aquí se convierten en vectores y se guardan en la
misma galería que lee el programa principal. Las fotos nunca se escriben en disco (Ley 29733)."""

from __future__ import annotations

import base64
import re
import threading
from pathlib import Path

import cv2
import numpy as np
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from .face import Gallery, plantillas

PAGINA = Path(__file__).with_name("registro.html")
PAGINA_QR = Path(__file__).with_name("qr.html")
MAX_FOTO = 2_000_000  # caracteres en base64


def evaluar_rostro(img: np.ndarray, rostros) -> tuple[np.ndarray | None, str | None]:
    """(rostro, None) si la foto sirve; si no, (None, ayuda). Solo cuenta quien está dentro del óvalo:
    lo que la persona no ve en pantalla (alguien detrás, un cuadro) se ignora."""
    if len(rostros) == 0:
        return None, "No veo tu rostro"
    alto, ancho = img.shape[:2]

    def en_ovalo(f):
        dx = (float(f[0]) + float(f[2]) / 2 - ancho / 2) / (0.25 * ancho)
        dy = (float(f[1]) + float(f[3]) / 2 - alto / 2) / (0.25 * alto)
        return dx * dx + dy * dy <= 1

    dentro = [f for f in rostros if en_ovalo(f)]
    if not dentro:
        return None, "Centra tu rostro"
    fila = max(dentro, key=lambda f: float(f[2]) * float(f[3]))
    x, y, w, h = (float(v) for v in fila[:4])
    if w / ancho < 0.2:
        return None, "Acércate"
    cara = img[max(int(y), 0):int(y + h), max(int(x), 0):int(x + w)]
    if cara.size == 0 or cv2.cvtColor(cara, cv2.COLOR_BGR2GRAY).mean() < 40:
        return None, "Busca más luz"
    return fila, None


def decodificar(foto: str) -> np.ndarray:
    try:
        datos = base64.b64decode(foto.split(",", 1)[-1], validate=True)
        img = cv2.imdecode(np.frombuffer(datos, np.uint8), cv2.IMREAD_COLOR)
    except (ValueError, cv2.error):
        img = None
    if img is None:
        raise HTTPException(400, "Foto no válida")
    return img


class Foto(BaseModel):
    foto: str = Field(max_length=MAX_FOTO)


class Registro(BaseModel):
    codigo: str = Field(max_length=20)
    acepto: bool
    fotos: list[str] = Field(min_length=1, max_length=5)


def crear_app(motor, ruta_galeria: Path) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    candado = threading.Lock()  # YuNet/SFace no admiten llamadas simultáneas; también protege la galería

    @app.get("/", response_class=HTMLResponse)
    def pagina():
        return PAGINA.read_text(encoding="utf-8")

    @app.post("/api/validar")
    def validar(datos: Foto):
        img = decodificar(datos.foto)
        with candado:
            rostros = motor.detect(img)
        ayuda = evaluar_rostro(img, rostros)[1]
        return {"ok": ayuda is None, "ayuda": ayuda}

    @app.post("/api/registrar")
    def registrar(datos: Registro):
        codigo = datos.codigo.strip()
        if not re.fullmatch(r"[0-9]{6}", codigo):
            raise HTTPException(400, "Tu código tiene 6 números")
        if not datos.acepto:
            raise HTTPException(400, "Falta tu consentimiento")
        imagenes = [decodificar(f[:MAX_FOTO]) for f in datos.fotos]
        with candado:
            vectores, falta = [], None
            for img in imagenes:
                fila, ayuda = evaluar_rostro(img, motor.detect(img))
                if ayuda:
                    falta = ayuda  # con que sirva una foto basta
                    continue
                vectores.extend(plantillas(motor, img, fila))
            if not vectores:
                raise HTTPException(400, falta)
            galeria = Gallery.load(ruta_galeria)
            galeria.remove(codigo)
            for v in vectores:
                galeria.add(codigo, v)
            galeria.save(ruta_galeria)
        return {"ok": True, "codigo": codigo, "total": len(set(galeria.names))}

    @app.get("/api/total")
    def total():  # solo la cantidad: la lista de nombres no sale de la laptop
        with candado:
            return {"total": len(set(Gallery.load(ruta_galeria).names))}

    @app.get("/qr", response_class=HTMLResponse)
    def qr(request: Request):
        host = request.headers.get("host", "")
        if not re.fullmatch(r"[A-Za-z0-9.\-:]+", host):
            raise HTTPException(400, "Host no válido")
        esquema = "https" if request.headers.get("x-forwarded-proto") == "https" else "http"
        url = f"{esquema}://{host}/"
        codigo = cv2.QRCodeEncoder.create().encode(url)
        codigo = cv2.copyMakeBorder(codigo, 2, 2, 2, 2, cv2.BORDER_CONSTANT, value=255)
        codigo = cv2.resize(codigo, None, fx=14, fy=14, interpolation=cv2.INTER_NEAREST)
        png = base64.b64encode(cv2.imencode(".png", codigo)[1].tobytes()).decode()
        return PAGINA_QR.read_text(encoding="utf-8").replace("{{PNG}}", png).replace("{{URL}}", url)

    return app

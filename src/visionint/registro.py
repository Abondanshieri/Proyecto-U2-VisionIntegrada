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

from .examen import de_frente, giro
from .face import NITIDEZ_MIN, Gallery, nitidez_cara, plantillas

PAGINA = Path(__file__).with_name("registro.html")
PAGINA_QR = Path(__file__).with_name("qr.html")
MAX_FOTO = 2_000_000  # caracteres en base64


LADO_MIN = 0.12   # giro mínimo para contar como toma de lado (0 = de frente; 0,5 = la nariz sobre un ojo)
LADO_MAX = 0.45


def evaluar_rostro(img: np.ndarray, rostros, frente: bool = True) -> tuple[np.ndarray | None, str | None]:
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
    if frente and not de_frente(fila):
        return None, "Mira de frente"
    if not frente and abs(giro(fila)) > LADO_MAX:
        return None, "No gires tanto"
    if nitidez_cara(img, fila) < NITIDEZ_MIN:
        return None, "Quédate quieto: sale borrosa"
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
    pose: str = Field(default="frente", pattern="^(frente|lado)$")


class Registro(BaseModel):
    codigo: str = Field(max_length=20)
    acepto: bool
    fotos: list[str] = Field(min_length=1, max_length=12)


MEJORES = {"frente": 3, "lado": 2}  # de las tomas que llegan, se usan las más nítidas: 3 de frente y 2 por cada lado


def crear_app(motor, ruta_galeria: Path, umbral: float = 0.363) -> FastAPI:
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
        fila, ayuda = evaluar_rostro(img, rostros, frente=datos.pose == "frente")
        return {"ok": ayuda is None, "ayuda": ayuda, "giro": round(giro(fila), 3) if fila is not None else None}

    @app.post("/api/registrar")
    def registrar(datos: Registro):
        codigo = datos.codigo.strip()
        if not re.fullmatch(r"[0-9]{6}", codigo):
            raise HTTPException(400, "Tu código tiene 6 números")
        if not datos.acepto:
            raise HTTPException(400, "Falta tu consentimiento")
        imagenes = [decodificar(f[:MAX_FOTO]) for f in datos.fotos]
        with candado:
            buenas, falta = [], None
            for img in imagenes:
                fila, ayuda = evaluar_rostro(img, motor.detect(img), frente=False)  # las de lado no son de frente a propósito
                if ayuda:
                    falta = ayuda  # con que sirva una foto basta
                    continue
                buenas.append((nitidez_cara(img, fila), img, fila, giro(fila)))
            if not buenas:
                raise HTTPException(400, falta)
            grupos = {"frente": [t for t in buenas if abs(t[3]) < LADO_MIN], "izq": [t for t in buenas if t[3] <= -LADO_MIN], "der": [t for t in buenas if t[3] >= LADO_MIN]}
            if not grupos["frente"]:
                raise HTTPException(400, "Falta una toma de frente: mira a la cámara")
            elegidas = []  # varias perspectivas: reconocer de lado y de frente evita confundir a dos personas parecidas
            for nombre, tomas in grupos.items():
                elegidas += sorted(tomas, key=lambda t: -t[0])[:MEJORES["frente" if nombre == "frente" else "lado"]]  # la segunda toma: las más nítidas
            por_toma = [plantillas(motor, img, fila) for _, img, fila, _ in elegidas]
            promedio = np.sum([v[0] for v in por_toma], axis=0)  # el vector de cada toma sin reducir
            galeria = Gallery.load(ruta_galeria)
            quien, _, _ = galeria.match_robusto(promedio, umbral, margen=0.0, top=1)
            if quien is not None and quien != codigo:  # el mismo rostro con otro código: error de tipeo o intento de inscribirse dos veces
                raise HTTPException(409, f"Tu rostro ya está inscrito con el código {quien}. Si ese código está mal, avisa al encargado para corregirlo.")
            if codigo in galeria.names and quien != codigo:  # el código existe pero con otro rostro: no se pisa
                raise HTTPException(409, "Ese código ya está inscrito con otro rostro. Revisa que tus 6 números estén bien.")
            galeria.remove(codigo)
            for vectores in por_toma:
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
        if re.match(r"(localhost|127\.|\[::1\])", host):  # abierto desde la propia laptop: el celular no llega a "localhost"
            from .panel import url_registro
            url = (url_registro() or url.rstrip("/")) + "/"
        codigo = cv2.QRCodeEncoder.create().encode(url)
        codigo = cv2.copyMakeBorder(codigo, 2, 2, 2, 2, cv2.BORDER_CONSTANT, value=255)
        codigo = cv2.resize(codigo, None, fx=14, fy=14, interpolation=cv2.INTER_NEAREST)
        png = base64.b64encode(cv2.imencode(".png", codigo)[1].tobytes()).decode()
        return PAGINA_QR.read_text(encoding="utf-8").replace("{{PNG}}", png).replace("{{URL}}", url)

    return app

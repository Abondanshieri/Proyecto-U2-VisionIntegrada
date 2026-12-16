"""Panel del examen para la pantalla táctil. Solo local (127.0.0.1): muestra rostros, no va por ngrok."""

from __future__ import annotations

import json
import os
import threading
import time
import urllib.request
from pathlib import Path

import cv2
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, Response, StreamingResponse

PAGINA = Path(__file__).with_name("panel.html")


def url_registro() -> str | None:
    """Link público del registro, si ngrok está abierto."""
    try:
        with urllib.request.urlopen("http://127.0.0.1:4040/api/tunnels", timeout=1) as r:
            return next(t["public_url"] for t in json.load(r)["tunnels"] if t["public_url"].startswith("https"))
    except (OSError, ValueError, KeyError, StopIteration):
        return None


def _salir_del_proceso() -> None:
    os._exit(0)


def crear_panel(motor, salir=_salir_del_proceso, espera_salida: float = 2.5) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.get("/", response_class=HTMLResponse)
    def pagina():
        return PAGINA.read_text(encoding="utf-8")

    @app.get("/video")
    def video():
        def cuadros():
            while True:
                jpg = motor.cuadro()
                if jpg:
                    yield b"--cuadro\r\nContent-Type: image/jpeg\r\n\r\n" + jpg + b"\r\n"
                time.sleep(1 / 15)
        return StreamingResponse(cuadros(), media_type="multipart/x-mixed-replace; boundary=cuadro")

    @app.get("/api/estado")
    def estado():
        return motor.estado()

    @app.post("/api/iniciar")
    def iniciar():
        motor.iniciar()
        return {"ok": True}

    @app.post("/api/terminar")
    def terminar():
        motor.terminar()
        return {"ok": True}

    @app.post("/api/salir")
    def cerrar():
        """Cierre limpio: primero se suelta la cámara con calma (las apps de celular como cámara se cuelgan si se les corta de golpe) y luego sale el programa."""
        motor.parar()
        def fin():
            time.sleep(espera_salida)
            salir()
        threading.Thread(target=fin, daemon=True).start()
        return {"ok": True}

    @app.get("/api/evidencia/{n}")
    def evidencia(n: int):
        if n not in motor.evidencias:
            raise HTTPException(404)
        return Response(motor.evidencias[n], media_type="image/jpeg", headers={"Cache-Control": "no-store"})

    def png_qr(destino: str) -> Response:
        url = url_registro()
        if not url:
            raise HTTPException(503, "El registro no está abierto")
        codigo = cv2.QRCodeEncoder.create().encode(url + destino)
        codigo = cv2.copyMakeBorder(codigo, 2, 2, 2, 2, cv2.BORDER_CONSTANT, value=255)
        codigo = cv2.resize(codigo, None, fx=16, fy=16, interpolation=cv2.INTER_NEAREST)
        return Response(cv2.imencode(".png", codigo)[1].tobytes(), media_type="image/png", headers={"Cache-Control": "no-store"})

    @app.get("/api/qr")
    def qr():
        return png_qr("/")

    @app.get("/api/qr_ronda")
    def qr_ronda():
        return png_qr(f"/ronda?k={motor.token}")

    return app

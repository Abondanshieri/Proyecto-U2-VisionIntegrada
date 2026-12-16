"""Ronda del vigilante: el celular de quien recorre el salón envía su cámara; aquí se sigue su recorrido con
odometría visual monocular y se buscan celulares de cerca (con el rostro de su dueño para nombrarlo).

La odometría monocular no conoce la escala (cada cuadro solo dice "hacia dónde", no "cuánto"), así que sola dibuja un
garabato. Por eso el recorrido se arma con los sensores del celular (pasos + rumbo, en metros) y la cámara confirma que
de verdad hay movimiento. Sin sensores se cae al recorrido visual, que solo da la forma.
Los cuadros se procesan en memoria y no se guardan."""

from __future__ import annotations

import hmac
import json
from collections import Counter
import math
import secrets
import threading
import time
from pathlib import Path
from typing import Callable

import cv2
import numpy as np
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse

from .examen import MANUALES
from .vo import MonocularVO

PAGINA = Path(__file__).with_name("ronda.html")
LADO_MAX = 640        # px: lo que se procesa; el celular ya envía algo así
MAX_CUADRO = 600_000  # bytes por cuadro
HFOV_LADO_LARGO = 65.0  # FOV típico de un celular, medido sobre el lado largo de la imagen
PUNTOS_MAX = 300
CONFIRMAR = 2.5       # s: un celular debe verse dos veces en este tiempo
REPOSO = 20.0         # s antes de volver a marcar al mismo dueño
MIN_SEGUIDOS = 30     # puntos seguidos mínimos para fiarse del recorrido
LARGO_PASO = 0.65     # m
UMBRAL_PASO = 0.5     # m/s² por encima de la aceleración lenta para contar un paso
ENTRE_PASOS = 0.3     # s
QUIETO_PX = 0.35      # la cámara se ve quieta si los puntos se mueven menos que esto entre cuadros...
QUIETO_SEG = 1.5      # ...durante este tiempo
SENSORES_VIVOS = 2.0  # s sin muestras y se vuelve al recorrido visual
MAX_MUESTRAS = 400    # por mensaje
MIN_CARA = 48         # px de ancho (en el cuadro reducido) para acusar a alguien de no estar inscrito
MIN_CARA_CONOCIDA = 28  # px: para reconocer a un inscrito basta menos; más chico ni se intenta
CONFIRMAR_CARA = 3.0  # s: una persona sin registrar debe verse tres veces en este tiempo para anotarla
CELDA = 1.5           # m: dos rostros sin registrar en la misma celda del recorrido se cuentan como una sola anotación


LECTURAS_VEREDICTO = 3  # lecturas claras e iguales para dar un veredicto: un cuadro suelto no decide
ESPERA_TAREA = 25.0     # s: si en este tiempo no hay certeza, se dice y se puede reintentar


def veredicto(motivo: str, esperado: str | None, lecturas: list[dict]) -> tuple[str, str | None, str] | None:
    """(estado, quién es, nota) o None si todavía no hay certeza. lecturas: [{"codigo": código | None, "claro": bool}], las más recientes al final.
    estado: "descartada" (era quien debía estar o sí está inscrito: falsa alarma) o "confirmada" (otra persona o nadie inscrito)."""
    if motivo in MANUALES:  # conducta: no hay rostro que comparar, decide quien la revisa de cerca
        return None
    claras = [l for l in lecturas[-6:] if l["claro"]]
    if len(claras) < LECTURAS_VEREDICTO:
        return None
    quien, veces = Counter(l["codigo"] for l in claras).most_common(1)[0]
    if veces < LECTURAS_VEREDICTO:
        return None
    if motivo in ("Cambio de sitio", "Otra persona en este sitio"):
        if quien is not None and quien == esperado:
            return "descartada", quien, f"Es {quien}, quien debía estar: falsa alarma"
        if quien is not None:
            return "confirmada", quien, f"No es {esperado or 'el titular'}: es {quien}"
        return "confirmada", None, f"No es {esperado or 'el titular'} ni nadie inscrito"
    if motivo == "Persona no registrada":
        if quien is not None:
            return "descartada", quien, f"Es {quien}: sí está inscrito"
        return "confirmada", None, "No está inscrito"
    if quien is not None:  # llegó después del inicio, etc.
        return "confirmada", quien, f"Es {quien} (llegó después del inicio)"
    return "confirmada", None, "Llegó después del inicio y no está inscrito"


class Caminante:
    """Recorrido a pie con los sensores del celular: un paso por cada golpe de la aceleración, hacia donde apunta el
    celular, de LARGO_PASO metros. Es lo que da metros; la cámara sola no puede."""

    def __init__(self) -> None:
        self.pos = (0.0, 0.0)
        self.pasos = 0
        self.rumbo = 0.0  # grados en sentido horario respecto al rumbo de la primera muestra
        self._t: float | None = None
        self._rapida = self._lenta = 0.0
        self._arriba = False
        self._ultimo = -1e9
        self._rumbo0: float | None = None
        self._seno, self._coseno = 0.0, 1.0

    def muestra(self, t: float, a: float, rumbo: float, avanzar: bool = True) -> bool:
        """t en s, a = módulo de la aceleración con gravedad (m/s²), rumbo en grados. True si dio un paso."""
        if self._t is None:
            self._rumbo0, self._rapida = rumbo, a
            self._lenta, self._t = a, t
        dt = min(max(t - self._t, 0.0), 0.5)
        self._t = t
        self._rapida += (1 - math.exp(-dt / 0.06)) * (a - self._rapida)
        self._lenta += (1 - math.exp(-dt / 1.0)) * (a - self._lenta)
        r = math.radians(rumbo - self._rumbo0)  # media circular: un salto 359°→1° no debe pasar por 180°
        k = 1 - math.exp(-dt / 0.25)
        self._seno += k * (math.sin(r) - self._seno)
        self._coseno += k * (math.cos(r) - self._coseno)
        self.rumbo = math.degrees(math.atan2(self._seno, self._coseno))

        d = self._rapida - self._lenta
        if self._arriba and d < UMBRAL_PASO / 3:
            self._arriba = False
        if not self._arriba and d > UMBRAL_PASO and t - self._ultimo >= ENTRE_PASOS:
            self._arriba, self._ultimo = True, t
            if avanzar:
                h = math.radians(self.rumbo)
                self.pos = (self.pos[0] + LARGO_PASO * math.sin(h), self.pos[1] + LARGO_PASO * math.cos(h))
                self.pasos += 1
                return True
        return False


def clave_de(ruta: Path) -> str:
    """Clave del enlace de la ronda: se guarda para que el QR siga valiendo al reiniciar el programa.
    Para invalidar el enlace, borra el archivo."""
    ruta = Path(ruta)
    if ruta.exists() and ruta.read_text(encoding="utf-8").strip():
        return ruta.read_text(encoding="utf-8").strip()
    clave = secrets.token_urlsafe(6)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(clave, encoding="utf-8")
    return clave


class MapaRonda:
    """Recorrido visto desde arriba y los sitios donde se vio un celular. Sin cámara ni modelos."""

    def __init__(self) -> None:
        self.camino: list[tuple[float, float]] = [(0.0, 0.0)]
        self.marcas: list[dict] = []
        self._vistas: dict[str | None, list[float]] = {}
        self._ultima: dict[str | None, float] = {}
        self._caras: dict[tuple, list[float]] = {}
        self._ultima_cara: dict[tuple, float] = {}
        self.vistos: dict[str, str] = {}  # código -> hora en que la ronda lo reconoció
        self.yaw = 0.0
        self.modo = "visual"  # "pasos" cuando hay sensores del celular: entonces el mapa está en metros

    def punto(self, x: float, z: float, yaw: float = 0.0) -> None:
        self.camino.append((float(x), float(z)))
        self.yaw = yaw

    def celular(self, t: float, codigo: str | None, pos: tuple[float, float]) -> bool:
        vistas = [v for v in self._vistas.get(codigo, []) if t - v <= CONFIRMAR] + [t]
        self._vistas[codigo] = vistas
        if len(vistas) < 2 or t - self._ultima.get(codigo, -1e9) < REPOSO:
            return False
        self._ultima[codigo] = t
        self.marcas.append({"x": float(pos[0]), "z": float(pos[1]), "codigo": codigo, "tipo": "celular", "hora": time.strftime("%H:%M:%S")})
        return True

    def conocido(self, codigo: str) -> None:
        self.vistos.setdefault(codigo, time.strftime("%H:%M:%S"))

    def persona(self, t: float, celda: tuple, pos: tuple[float, float]) -> bool:
        """Un rostro que no coincide con nadie inscrito: se anota al verlo tres veces seguidas en esa zona."""
        vistas = [v for v in self._caras.get(celda, []) if t - v <= CONFIRMAR_CARA] + [t]
        self._caras[celda] = vistas
        if len(vistas) < 3 or t - self._ultima_cara.get(celda, -1e9) < REPOSO:
            return False
        self._ultima_cara[celda] = t
        self.marcas.append({"x": float(pos[0]), "z": float(pos[1]), "codigo": None, "tipo": "persona", "hora": time.strftime("%H:%M:%S")})
        return True

    def estado(self) -> dict:
        paso = max(1, math.ceil(len(self.camino) / PUNTOS_MAX))
        camino = self.camino[::paso]
        if camino[-1] != self.camino[-1]:
            camino.append(self.camino[-1])
        return {"camino": [list(p) for p in camino], "marcas": list(self.marcas), "yaw": self.yaw, "modo": self.modo,
                "vistos": [{"codigo": c, "hora": h} for c, h in self.vistos.items()]}


class Ronda:
    def __init__(self, objetos: Callable, identificar: Callable, avisar: Callable,
                 caras: Callable | None = None, avisar_persona: Callable | None = None,
                 pendientes: Callable | None = None, resolver: Callable | None = None) -> None:
        """objetos(frame) -> (cajas_de_personas, cajas_de_celulares) en x1,y1,x2,y2;
        identificar(frame, caja_celular) -> código del dueño o None; avisar(t, código, caja_xywh, frame).
        caras(frame) -> [{"caja": (x, y, w, h), "codigo": código inscrito o None si claramente no es nadie inscrito}];
        avisar_persona(t, caja_xywh, frame) cuando se anota una persona sin registrar."""
        self.objetos, self.identificar, self.avisar = objetos, identificar, avisar
        self.caras, self.avisar_persona = caras, avisar_persona
        # verificación dirigida: pendientes() -> [{"n", "motivo", "esperado", "zona", "hora"}]; resolver(n, estado, quien, nota, frame, caja)
        self.pendientes, self.resolver = pendientes, resolver
        self.tarea: int | None = None
        self._lecturas: list[dict] = []
        self._tarea_desde = 0.0
        self.candado = threading.Lock()
        self.activa = False
        self.cuadros = 0
        self.seguimiento = True
        self._reiniciar()

    def _reiniciar(self) -> None:
        self.mapa, self.vo, self.cuadros, self.seguimiento = MapaRonda(), None, 0, True
        self.caminante: Caminante | None = None
        self._forma: tuple[int, int] | None = None
        self._ult_muestra = -1e9
        self._movimiento: list[tuple[float, float, int]] = []  # (t, paralaje, puntos seguidos)

    def iniciar(self) -> None:
        with self.candado:
            self._reiniciar()
            self.activa = True

    def fijar_tarea(self, n: int | None, t: float | None = None) -> None:
        """El vigilante elige cuál alerta va a verificar (o None para soltarla)."""
        with self.candado:
            self.tarea, self._lecturas = n, []
            self._tarea_desde = time.monotonic() if t is None else t

    def cerrar_manual(self, n: int, estado: str) -> bool:
        """El vigilante revisó una señal de conducta de cerca y decide: \"descartada\" (todo normal) o \"confirmada\"."""
        with self.candado:
            if estado not in ("descartada", "confirmada") or not self.pendientes or self.resolver is None:
                return False
            alerta = next((p for p in self.pendientes() if p["n"] == n and p["motivo"] in MANUALES), None)
            if alerta is None:
                return False
            nota = "Revisado de cerca: todo normal" if estado == "descartada" else "Revisado de cerca: conducta confirmada"
            self.resolver(n, estado, None, nota, None, None)
            if self.tarea == n:
                self.tarea, self._lecturas = None, []
            return True

    def terminar(self) -> None:
        with self.candado:
            self.activa = False
            self.tarea = None

    def _vo(self, alto: int, ancho: int) -> MonocularVO:
        f = (max(alto, ancho) / 2.0) / math.tan(math.radians(HFOV_LADO_LARGO) / 2.0)
        return MonocularVO(np.array([[f, 0, ancho / 2.0], [0, f, alto / 2.0], [0, 0, 1.0]]))

    def procesar(self, jpg: bytes, t: float | None = None) -> dict:
        frame = cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_COLOR)
        if frame is None:
            raise ValueError("el cuadro no es una imagen")
        t = time.monotonic() if t is None else t
        with self.candado:
            if not self.activa:
                return {"activa": False}
            k = LADO_MAX / max(frame.shape[:2])
            if k < 1:
                frame = cv2.resize(frame, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
            personas, celulares = self.objetos(frame)
            if self.vo is None:
                self.vo = self._vo(*frame.shape[:2])
                self._forma = frame.shape[:2]
            elif self._forma is None:
                self._forma = frame.shape[:2]
            elif frame.shape[:2] != self._forma:  # el celular giró: otro tamaño de cuadro (OpenCV no compara cuadros distintos)
                self._forma = frame.shape[:2]
                self.vo.reanclar(self._vo(*self._forma).K)
            estado = self.vo.update(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), exclude_boxes=personas)
            self._movimiento = [m for m in self._movimiento if t - m[0] <= QUIETO_SEG] + [(t, estado.parallax_px, estado.n_tracked)]
            if estado.updated and self.caminante is None:  # con sensores el mapa es solo de pasos: no se mezclan
                self.mapa.punto(estado.position[0], estado.position[2], estado.yaw_deg)
            self.cuadros += 1
            self.seguimiento = estado.n_tracked >= MIN_SEGUIDOS
            nuevo = False
            for x1, y1, x2, y2 in celulares:
                codigo = self.identificar(frame, (x1, y1, x2, y2))
                if self.mapa.celular(t, codigo, self.mapa.camino[-1]):
                    self.avisar(t, codigo, (x1, y1, x2 - x1, y2 - y1), frame)
                    nuevo = True
            conocidos = sin_registrar = lejos = 0
            mayor = 0.0
            caras_salida: list[dict] = []
            leidas: list[dict] = []
            alto_f, ancho_f = frame.shape[:2]
            if self.caras is not None:
                pos = self.mapa.camino[-1]
                for r in self.caras(frame):
                    x, y, ancho, alto = r["caja"]
                    mayor = max(mayor, ancho)
                    leidas.append(r)
                    tipo = "lejos"
                    if r["codigo"]:
                        if ancho < MIN_CARA_CONOCIDA:
                            lejos += 1
                            caras_salida.append({"x": x / ancho_f, "y": y / alto_f, "w": ancho / ancho_f, "h": alto / alto_f, "codigo": None, "tipo": "lejos"})
                            continue
                        conocidos += 1
                        self.mapa.conocido(r["codigo"])
                        tipo = "ok"
                    else:
                        if ancho < MIN_CARA:
                            lejos += 1  # se ve un rostro pero muy chico: se le dice a quien recorre que se acerque
                            caras_salida.append({"x": x / ancho_f, "y": y / alto_f, "w": ancho / ancho_f, "h": alto / alto_f, "codigo": None, "tipo": "lejos"})
                            continue
                        if not r.get("claro", True):
                            caras_salida.append({"x": x / ancho_f, "y": y / alto_f, "w": ancho / ancho_f, "h": alto / alto_f, "codigo": None, "tipo": "dudoso"})
                            continue  # dudoso: no se acusa
                        sin_registrar += 1
                        tipo = "sin"
                        if self.mapa.persona(t, (round(pos[0] / CELDA), round(pos[1] / CELDA)), pos):
                            if self.avisar_persona is not None:
                                self.avisar_persona(t, r["caja"], frame)
                            nuevo = True
                    if tipo in ("ok", "sin"):
                        caras_salida.append({"x": x / ancho_f, "y": y / alto_f, "w": ancho / ancho_f, "h": alto / alto_f, "codigo": r["codigo"], "tipo": tipo})
            tarea = self._avanzar_tarea(t, frame, leidas)
            return {"activa": True, "seguimiento": self.seguimiento or self._con_sensores(t),
                    "pendientes": self.pendientes() if self.pendientes else [], "tarea": tarea,
                    "celulares": sum(1 for m in self.mapa.marcas if m["tipo"] == "celular"), "nuevo": nuevo,
                    "rostros": {"conocidos": conocidos, "sin_registrar": sin_registrar, "lejos": lejos, "mayor": round(mayor)},
                    "caras": caras_salida[:8],
                    "pasos": self.caminante.pasos if self.caminante else 0, "modo": self.mapa.modo}

    def _avanzar_tarea(self, t: float, frame, leidas: list[dict]) -> dict | None:
        """Verificación dirigida: compara el rostro más grande con lo que se esperaba de la alerta elegida."""
        if self.tarea is None or not self.pendientes:
            return None
        alerta = next((p for p in self.pendientes() if p["n"] == self.tarea), None)
        if alerta is None:  # ya la resolvió otro (o se cerró el examen)
            self.tarea = None
            return {"n": None, "estado": "cerrada"}
        base = {"n": alerta["n"], "motivo": alerta["motivo"], "esperado": alerta["esperado"], "zona": alerta.get("zona", "")}
        if alerta["motivo"] in MANUALES:
            return {**base, "estado": "manual"}
        grandes = [r for r in leidas if r["caja"][2] >= MIN_CARA_CONOCIDA]
        if not grandes:
            if t - self._tarea_desde > ESPERA_TAREA:
                return {**base, "estado": "sin_certeza"}
            return {**base, "estado": "buscando", "lecturas": 0}
        r = max(grandes, key=lambda x: x["caja"][2])
        claro = bool(r.get("claro", True)) and (r["codigo"] is not None or r["caja"][2] >= MIN_CARA)
        self._lecturas.append({"codigo": r["codigo"], "claro": claro})
        veredicto_ = veredicto(alerta["motivo"], alerta["esperado"], self._lecturas)
        if veredicto_ is not None:
            estado, quien, nota = veredicto_
            if self.resolver is not None:
                self.resolver(alerta["n"], estado, quien, nota, frame, r["caja"])
            self.tarea, self._lecturas = None, []
            return {**base, "estado": "resuelta", "veredicto": estado, "quien": quien, "nota": nota}
        if t - self._tarea_desde > ESPERA_TAREA:
            return {**base, "estado": "sin_certeza"}
        return {**base, "estado": "midiendo", "lecturas": sum(1 for l in self._lecturas if l["claro"])}

    def _con_sensores(self, t: float) -> bool:
        return self.caminante is not None and t - self._ult_muestra <= SENSORES_VIVOS

    def _quieto(self, t: float) -> bool:
        """La cámara lo ve quieto: muchos puntos bien seguidos y casi sin moverse durante un rato."""
        m = [x for x in self._movimiento if t - x[0] <= QUIETO_SEG]
        return len(m) >= 3 and all(x[2] >= MIN_SEGUIDOS and x[1] < QUIETO_PX for x in m)

    def sensores(self, muestras: list, t: float | None = None) -> None:
        """muestras: [[ms, aceleración, rumbo], ...] del celular. Cuenta pasos salvo que la cámara vea que no te mueves."""
        t = time.monotonic() if t is None else t
        with self.candado:
            if not self.activa:
                return
            for ms, a, rumbo in muestras[:MAX_MUESTRAS]:
                if self.caminante is None:
                    self.caminante = Caminante()
                    self.mapa.camino, self.mapa.modo = [(0.0, 0.0)], "pasos"  # desde aquí el mapa va en metros
                if self.caminante.muestra(ms / 1000.0, float(a), float(rumbo), avanzar=not self._quieto(t)):
                    self.mapa.punto(*self.caminante.pos, self.caminante.rumbo)
                self.mapa.yaw = self.caminante.rumbo
            self._ult_muestra = t

    def estado(self) -> dict:
        with self.candado:
            return {"activa": self.activa, "cuadros": self.cuadros, "seguimiento": self.seguimiento,
                    "pasos": self.caminante.pasos if self.caminante else 0, **self.mapa.estado()}


def rutas_ronda(app: FastAPI, ronda: Ronda, clave: str) -> None:
    """La página es pública (no revela nada); todo lo demás exige la clave del enlace que muestra la pizarra."""

    def exigir(k: str) -> None:
        if not hmac.compare_digest(k.encode(), clave.encode()):
            raise HTTPException(403, "Enlace no válido")

    @app.get("/ronda", response_class=HTMLResponse)
    def pagina():
        return PAGINA.read_text(encoding="utf-8")

    @app.post("/ronda/api/iniciar")
    def iniciar(k: str = ""):
        exigir(k)
        ronda.iniciar()
        return {"ok": True}

    @app.post("/ronda/api/terminar")
    def terminar(k: str = ""):
        exigir(k)
        ronda.terminar()
        return {"ok": True}

    @app.websocket("/ronda/ws")
    async def conexion(socket: WebSocket, k: str = ""):
        """Todos los cuadros por una sola conexión: ngrok (plan gratis, 20 000 peticiones al mes) la cuenta como una."""
        if not hmac.compare_digest(k.encode(), clave.encode()):
            await socket.close(code=4403)
            return
        await socket.accept()
        try:
            while True:
                mensaje = await socket.receive()
                if mensaje["type"] == "websocket.disconnect":
                    break
                if mensaje.get("text") is not None:  # sensores o tarea elegida: sin respuesta, para no mezclarse con la de los cuadros
                    try:
                        orden = json.loads(mensaje["text"])
                        if "t" in orden:
                            await run_in_threadpool(ronda.fijar_tarea, orden["t"] if isinstance(orden["t"], int) else None)
                        elif "r" in orden:
                            await run_in_threadpool(ronda.cerrar_manual, orden["r"], orden.get("v"))
                        else:
                            await run_in_threadpool(ronda.sensores, orden["m"])
                    except (ValueError, KeyError, TypeError):
                        pass
                    continue
                datos = mensaje.get("bytes") or b""
                if len(datos) > MAX_CUADRO:
                    await socket.send_json({"error": "grande"})
                    continue
                try:
                    await socket.send_json(await run_in_threadpool(ronda.procesar, datos))
                except (ValueError, cv2.error):
                    await socket.send_json({"error": "cuadro"})
        except WebSocketDisconnect:
            pass

    @app.post("/ronda/api/cuadro")
    async def cuadro(request: Request, k: str = ""):
        exigir(k)
        datos = await request.body()
        if len(datos) > MAX_CUADRO:
            raise HTTPException(413, "Cuadro demasiado grande")
        try:
            return ronda.procesar(datos)
        except (ValueError, cv2.error):
            raise HTTPException(400, "Cuadro no válido")

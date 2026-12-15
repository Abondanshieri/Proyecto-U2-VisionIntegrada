"""Une cámara y modelos con las reglas. Tres hilos para que el video no espere a la IA:
leer la cámara, rostros (resolución completa, lo que da alcance) y personas/celulares (YOLO a 640)."""

from __future__ import annotations

import threading
import time

import cv2
import numpy as np

from .config import Config
from .detector import DetectorTracker
from .examen import Cara, Examen, de_frente
from .face import FaceEngine, Gallery, _unit

PERSONA, CELULAR = 0, 67
OTRA_PERSONA = 0.3    # parecido entre miradas por debajo del cual se olvida lo acumulado
PAUSA_ROSTROS = 0.15  # s  (≈6 pasadas/s: la gente está sentada)
PAUSA_OBJETOS = 0.2   # s  (5/s basta para un celular)


class MotorExamen:
    def __init__(self, cfg: Config, abrir_fuente) -> None:
        cv2.setNumThreads(8)  # medido: deja núcleos libres para YOLO mientras se buscan rostros
        self.cfg = cfg
        self.abrir_fuente = abrir_fuente
        self.rostros = FaceEngine(cfg.face_detector, cfg.face_recognizer, cfg.face_score)
        self.galeria = Gallery()
        self.galeria.reload_if_changed(cfg.gallery_path)
        self.objetos = DetectorTracker(cfg)
        self.examen = Examen(lambda: set(self.galeria.names))
        self.evidencias: dict[int, bytes] = {}
        self.tracks: list = []
        self.ritmo = {"video": 0.0, "rostros": 0.0, "objetos": 0.0}
        self.error: str | None = None
        self._frame: np.ndarray | None = None
        self._vivo = threading.Event()

    def arrancar(self) -> None:
        self._vivo.set()
        for f in (self._leer, self._mirar_rostros, self._mirar_objetos):
            threading.Thread(target=f, daemon=True).start()

    def parar(self) -> None:
        self._vivo.clear()

    def iniciar(self) -> None:
        self.evidencias.clear()
        self.examen.iniciar(time.monotonic())

    def terminar(self) -> None:
        self.examen.terminar()  # las alertas quedan a la vista hasta iniciar otro examen

    def estado(self) -> dict:
        frame = self._frame
        cajas = [(t.cls, t.id, [t.box[0], t.box[1], t.box[2] - t.box[0], t.box[3] - t.box[1]]) for t in self.tracks]
        return {**self.examen.estado(time.monotonic()), "inscritos": len(set(self.galeria.names)),
                "tamano": [frame.shape[1], frame.shape[0]] if frame is not None else None,
                "celulares": [c for cls, _, c in cajas if cls == CELULAR],
                "personas": [{"id": i, "caja": c} for cls, i, c in cajas if cls == PERSONA],
                "ritmo": {k: round(v, 1) for k, v in self.ritmo.items()}, "error": self.error}

    # --- hilos ---
    def _marcar(self, nombre: str, antes: float) -> float:
        ahora = time.monotonic()
        self.ritmo[nombre] = 0.9 * self.ritmo[nombre] + 0.1 / max(ahora - antes, 1e-3)
        return ahora

    def _leer(self) -> None:
        antes = time.monotonic()
        while self._vivo.is_set():
            try:
                with self.abrir_fuente() as fuente:
                    while self._vivo.is_set():
                        ok, frame = fuente.read()
                        if not ok:
                            break
                        self._frame, self.error = frame, None
                        antes = self._marcar("video", antes)
                        if not fuente.live:
                            time.sleep(1 / 30)
            except Exception as e:  # cámara desconectada: se avisa en pantalla y se reintenta
                self.error = f"Sin cámara: {e}"
            time.sleep(0.5)

    def _mirar_rostros(self) -> None:
        antes = revisado = time.monotonic()
        while self._vivo.is_set():
            inicio, frame = time.monotonic(), self._frame
            if frame is None:
                time.sleep(0.1)
                continue
            if inicio - revisado > 2:  # registros nuevos desde el celular
                self.galeria.reload_if_changed(self.cfg.gallery_path)
                revisado = inicio

            def identificar(memoria, fila, frame=frame):
                v = self.rostros.embed(frame, fila)
                if memoria and float(v @ _unit(np.sum(memoria, axis=0))) < OTRA_PERSONA:
                    memoria.clear()  # ahora hay otra persona en el sitio
                memoria.append(v)
                return self.galeria.match(np.sum(memoria, axis=0), self.cfg.face_threshold)

            caras = [Cara(tuple(float(x) for x in f[:4]), lambda m, f=f: identificar(m, f), de_frente(f))
                     for f in self.rostros.detect(frame)]
            self.examen.observar(inicio, caras)
            self._guardar_evidencias(frame)
            antes = self._marcar("rostros", antes)
            time.sleep(max(PAUSA_ROSTROS - (time.monotonic() - inicio), 0.01))

    def _mirar_objetos(self) -> None:
        antes = time.monotonic()
        while self._vivo.is_set():
            inicio, frame = time.monotonic(), self._frame
            if frame is None:
                time.sleep(0.1)
                continue
            self.tracks = self.objetos.update(frame)
            self.examen.celulares(inicio, [t.box for t in self.tracks if t.cls == CELULAR])
            self._guardar_evidencias(frame)
            antes = self._marcar("objetos", antes)
            time.sleep(max(PAUSA_OBJETOS - (time.monotonic() - inicio), 0.01))

    def _guardar_evidencias(self, frame: np.ndarray) -> None:
        """Recorte del momento de cada alerta. Solo en memoria: se borra al iniciar otro examen o al cerrar."""
        with self.examen.candado:
            nuevas = [a for a in self.examen.alertas if a.n not in self.evidencias]
        alto, ancho = frame.shape[:2]
        for a in nuevas:
            x, y, w, h = a.caja or (0, 0, ancho, alto)
            margen = 1.5 * max(w, h)
            x1, y1 = int(max(x - margen, 0)), int(max(y - margen, 0))
            x2, y2 = int(min(x + w + margen, ancho)), int(min(y + h + margen, alto))
            ok, jpg = cv2.imencode(".jpg", frame[y1:y2, x1:x2], [cv2.IMWRITE_JPEG_QUALITY, 85])
            if ok:
                self.evidencias[a.n] = jpg.tobytes()

    # --- imagen para la pantalla ---
    def cuadro(self, ancho: int = 1920) -> bytes | None:
        """El video sale limpio: los recuadros los dibuja el panel, nítidos a cualquier tamaño."""
        frame = self._frame
        if frame is None:
            return None
        k = ancho / frame.shape[1]
        img = cv2.resize(frame, None, fx=k, fy=k) if k < 1 else frame
        return cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 80])[1].tobytes()

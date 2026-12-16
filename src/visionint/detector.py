"""Detección de objetos + tracking multi-objeto (Ultralytics YOLO con ByteTrack/BoT-SORT)."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass

import numpy as np

from .config import Config


@dataclass(frozen=True)
class Track:
    id: int
    box: tuple[float, float, float, float]  # x1, y1, x2, y2 en píxeles
    cls: int
    name: str
    conf: float


@contextmanager
def _sin_espera_activa(hilos: int = 6):
    """Ultralytics crea la sesión ONNX con espera activa: sus hilos siguen ocupando núcleos sin trabajar y
    frenan la búsqueda de rostros (medido en el Ryzen 7 7730U: 2,8 → 5,5 pasadas/s al desactivarla)."""
    import onnxruntime as ort
    original = ort.InferenceSession

    class Sesion(original):
        def __init__(self, ruta, sess_options=None, *args, **kwargs):
            opciones = sess_options or ort.SessionOptions()
            opciones.add_session_config_entry("session.intra_op.allow_spinning", "0")
            opciones.intra_op_num_threads = hilos
            super().__init__(ruta, opciones, *args, **kwargs)

    ort.InferenceSession = Sesion
    try:
        yield
    finally:
        ort.InferenceSession = original


class DetectorTracker:
    def __init__(self, cfg: Config) -> None:
        from ultralytics import YOLO  # import perezoso: tarda en cargar y no hace falta en los tests
        self.cfg = cfg
        weights = cfg.resolve_yolo()
        self.model = YOLO(str(weights), task="detect")
        self.backend = "onnx" if weights.suffix == ".onnx" else "pytorch"
        if self.backend == "onnx":
            with _sin_espera_activa():  # la sesión se crea en la primera inferencia
                self.update(np.zeros((cfg.imgsz, cfg.imgsz, 3), np.uint8))

    def update(self, frame_bgr: np.ndarray) -> list[Track]:
        r = self.model.track(
            frame_bgr, persist=True, tracker=self.cfg.tracker, imgsz=self.cfg.imgsz, conf=self.cfg.conf,
            classes=list(self.cfg.classes) if self.cfg.classes else None, device="cpu", verbose=False,
        )[0]
        b = r.boxes
        if b is None or b.id is None:
            return []
        xyxy, ids = b.xyxy.cpu().numpy(), b.id.int().cpu().tolist()
        cls, conf = b.cls.int().cpu().tolist(), b.conf.cpu().tolist()
        names = r.names
        return [Track(i, tuple(map(float, box)), c, names[c], float(s))
                for box, i, c, s in zip(xyxy, ids, cls, conf)]


# ---------------- segunda mirada: aparatos en un recorte ampliado alrededor de cada persona ----------------
NOMBRES_APARATO = {63: "Laptop", 67: "Celular"}  # clases COCO que se buscan en la mesa y las manos
MAX_RECORTES = 6  # recortes por pasada: el resto se revisa en las pasadas siguientes


@dataclass(frozen=True)
class Aparato:
    nombre: str
    box: tuple[float, float, float, float]  # x1, y1, x2, y2 en la imagen completa
    conf: float


def regiones_de_rostros(cajas, forma, maximo: int = MAX_RECORTES, vuelta: int = 0) -> list[tuple[int, int, int, int]]:
    """Zonas (x1, y1, x2, y2) donde buscar aparatos: alrededor de cada rostro (xywh) caben el torso, las manos y la mesa.
    A distancia un celular mide 20-30 px y al reducir la imagen a 640 casi desaparece; en un recorte ampliado se ve 2-3 veces más grande.
    Se salta a quien ya está tan cerca que la pasada completa lo ve bien (su zona cubre media imagen). `vuelta` reparte las zonas entre pasadas."""
    alto, ancho = forma
    zonas = []
    for x, y, w, h in cajas:
        cx = x + w / 2
        x1, x2 = int(max(cx - 3.5 * w, 0)), int(min(cx + 3.5 * w, ancho))
        y1, y2 = int(max(y - 0.5 * h, 0)), int(min(y + 6.5 * h, alto))
        if (x2 - x1) * (y2 - y1) > 0.5 * ancho * alto or x2 - x1 < 96 or y2 - y1 < 96:
            continue
        zonas.append((x1, y1, x2, y2))
    zonas.sort()
    if not zonas:
        return []
    return [zonas[(vuelta + i) % len(zonas)] for i in range(min(maximo, len(zonas)))]


def regiones_de_cabezas(cajas, forma, maximo: int = 2, vuelta: int = 0, ancho_min: float = 40.0) -> list[tuple[int, int, int, int]]:
    """Zonas alrededor de la CABEZA (donde se ven unos audífonos de diadema): ±1,8 anchos de cara y de −0,9 a +1,9 alturas. Con una cara de menos de
    `ancho_min` px los audífonos serían unos pocos píxeles: no se intenta. `vuelta` reparte las cabezas entre pasadas."""
    alto, ancho = forma
    zonas = []
    for x, y, w, h in cajas:
        if w < ancho_min:
            continue
        cx = x + w / 2
        zonas.append((int(max(cx - 1.8 * w, 0)), int(max(y - 0.9 * h, 0)), int(min(cx + 1.8 * w, ancho)), int(min(y + 1.9 * h, alto))))
    zonas.sort()
    return [zonas[(vuelta + i) % len(zonas)] for i in range(min(maximo, len(zonas)))] if zonas else []


class BuscadorRecortes:
    """Su propio modelo: YOLO no admite llamadas simultáneas desde dos hilos.
    `pesos` y `nombres` permiten usar otro modelo (p. ej. Open Images, que sí trae audífonos): nombres = {índice de clase: nombre en español}."""

    def __init__(self, cfg: Config, clases=(63, 67), conf: float = 0.25, pesos=None, nombres: dict | None = None) -> None:
        from ultralytics import YOLO
        self.clases, self.conf, self.imgsz = list(clases), conf, cfg.imgsz
        self.nombres = nombres or NOMBRES_APARATO
        self.model = YOLO(str(pesos or cfg.resolve_yolo()), task="detect")
        with _sin_espera_activa(3):
            self.buscar(np.zeros((self.imgsz, self.imgsz, 3), np.uint8), [(0, 0, self.imgsz, self.imgsz)])

    def buscar(self, frame_bgr: np.ndarray, regiones) -> list[Aparato]:
        salida = []
        for x1, y1, x2, y2 in regiones:
            r = self.model.predict(frame_bgr[y1:y2, x1:x2], imgsz=self.imgsz, conf=self.conf, classes=self.clases, device="cpu", verbose=False)[0]
            if r.boxes is None or len(r.boxes) == 0:
                continue
            for caja, c, s in zip(r.boxes.xyxy.cpu().numpy(), r.boxes.cls.int().cpu().tolist(), r.boxes.conf.cpu().tolist()):
                salida.append(Aparato(self.nombres.get(c, str(c)), (float(caja[0]) + x1, float(caja[1]) + y1, float(caja[2]) + x1, float(caja[3]) + y1), float(s)))
        return salida

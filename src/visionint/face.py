"""Reconocimiento facial con YuNet (detección) + SFace (embedding de 128-D), ambos nativos de OpenCV.

Privacidad (Ley 29733): solo se guardan embeddings, nunca imágenes. Para no reconocer en cada frame,
la identidad se cachea por `track_id` (el tracker aporta la continuidad temporal)."""

from __future__ import annotations

import os
import time
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

UNKNOWN = "desconocido"


def _unit(v: np.ndarray) -> np.ndarray:
    v = np.asarray(v, np.float32).ravel()
    n = float(np.linalg.norm(v))
    return v / n if n > 0 else v


class Gallery:
    """Base de embeddings de personas autorizadas. Coincidencia por similitud coseno."""

    def __init__(self) -> None:
        self.names: list[str] = []
        self.embs: list[np.ndarray] = []
        self._mtime: int | None = None

    def remove(self, name: str) -> None:
        keep = [i for i, n in enumerate(self.names) if n != name]
        self.names[:] = [self.names[i] for i in keep]
        self.embs[:] = [self.embs[i] for i in keep]

    def reload_if_changed(self, path: Path) -> bool:
        """Vuelve a leer la galería si otro proceso (el registro web) la modificó."""
        path = Path(path)
        mtime = path.stat().st_mtime_ns if path.exists() else None
        if mtime == self._mtime:
            return False
        new = Gallery.load(path)
        self.names[:], self.embs[:], self._mtime = new.names, new.embs, mtime
        return True

    def add(self, name: str, emb: np.ndarray) -> None:
        self.names.append(name)
        self.embs.append(_unit(emb))

    def match(self, emb: np.ndarray, threshold: float) -> tuple[str | None, float]:
        if not self.embs:
            return None, 0.0
        sims = np.stack(self.embs) @ _unit(emb)
        i = int(np.argmax(sims))
        score = float(sims[i])
        return (self.names[i] if score >= threshold else None), score

    def puntajes(self, emb: np.ndarray, top: int = 3) -> dict[str, float]:
        """Parecido con cada persona: media de sus `top` mejores vectores. Con el máximo de 15 vectores por persona bastaba un golpe de
        suerte; así hace falta que se parezca a varias de sus tomas."""
        sims = np.stack(self.embs) @ _unit(emb)
        nombres = np.array(self.names)
        return {n: float(np.sort(sims[nombres == n])[::-1][:top].mean()) for n in dict.fromkeys(self.names)}

    def match_robusto(self, emb: np.ndarray, umbral: float, margen: float = 0.06, top: int = 3) -> tuple[str | None, float, bool]:
        """(código | None, puntaje, dudoso). Si se parece a dos personas casi igual (menos de `margen` de diferencia) NO se decide:
        mejor no asignar un código que asignar el de otra persona."""
        if not self.embs:
            return None, 0.0, False
        orden = sorted(self.puntajes(emb, top).items(), key=lambda kv: -kv[1])
        mejor, s1 = orden[0]
        s2 = orden[1][1] if len(orden) > 1 else -1.0
        if s1 < umbral:
            return None, s1, False
        if s1 - s2 < margen:
            return None, s1, True
        return mejor, s1, False

    def save(self, path: Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.stem + ".tmp.npz")  # se escribe aparte: el lector nunca ve medio archivo
        np.savez(tmp, names=np.array(self.names), embs=np.stack(self.embs) if self.embs else np.empty((0, 0)))
        for _ in range(20):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:  # Windows: otro proceso lo está leyendo en este instante
                time.sleep(0.05)
        os.replace(tmp, path)

    @classmethod
    def load(cls, path: Path) -> "Gallery":
        g = cls()
        path = Path(path)
        if path.exists():
            with np.load(path, allow_pickle=False) as d:
                for n, e in zip(d["names"].tolist(), d["embs"]):
                    g.add(n, e)
        return g

    def __len__(self) -> int:
        return len(self.names)


def assign_faces_to_tracks(face_boxes, tracks, person_class: int = 0) -> dict[int, int]:
    """Asocia cada rostro (x,y,w,h) a la persona (track) que lo contiene.

    El centro del rostro debe caer dentro de la caja de la persona; si hay varias candidatas gana la de
    menor área (la más ajustada). Cada rostro se asigna una sola vez. Devuelve {track_id: índice_de_rostro}."""
    out: dict[int, int] = {}
    persons = [t for t in tracks if t.cls == person_class]
    for fi, (fx, fy, fw, fh) in enumerate(face_boxes):
        cx, cy = fx + fw / 2.0, fy + fh / 2.0
        best, best_area = None, float("inf")
        for t in persons:
            x1, y1, x2, y2 = t.box
            if x1 <= cx <= x2 and y1 <= cy <= y2 and t.id not in out:
                area = (x2 - x1) * (y2 - y1)
                if area < best_area:
                    best, best_area = t, area
        if best is not None:
            out[best.id] = fi
    return out


@dataclass
class Identity:
    name: str | None      # None = ya intentado y no coincide (desconocido)
    score: float
    last_try: int


class IdentityCache:
    def __init__(self, retry_frames: int = 15) -> None:
        self.retry_frames = retry_frames
        self._d: dict[int, Identity] = {}

    def needs_identification(self, track_id: int, frame_idx: int) -> bool:
        ident = self._d.get(track_id)
        if ident is None:
            return True
        if ident.name is not None:
            return False
        return frame_idx - ident.last_try >= self.retry_frames

    def set(self, track_id: int, name: str | None, score: float, frame_idx: int) -> None:
        self._d[track_id] = Identity(name, score, frame_idx)

    def get(self, track_id: int) -> Identity | None:
        return self._d.get(track_id)

    def prune(self, active_ids) -> None:
        active = set(active_ids)
        for k in [k for k in self._d if k not in active]:
            del self._d[k]


ANCHOS_LEJOS = (36, 48, 64, 90)  # px de cara: cómo se ve alguien sentado lejos


def plantillas(motor, img: np.ndarray, fila: np.ndarray) -> list[np.ndarray]:
    """Vectores de una foto de registro: el original y copias reducidas, para reconocer de lejos.
    Medido (simulación): la similitud mediana sube de 0,57-0,70 a 0,66-0,77 entre 32 y 75 px."""
    import cv2
    vectores = [motor.embed(img, fila)]
    for ancho in ANCHOS_LEJOS:
        k = ancho / float(fila[2])
        if k < 0.9:
            chica = cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
            escalada = np.array(fila, np.float32)
            escalada[:14] *= k
            vectores.append(motor.embed(chica, escalada))
    return vectores


NITIDEZ_BUENA = 30.0  # varianza del Laplaciano de la cara a 96x96 que se considera una toma nítida
NITIDEZ_MIN = 7.0     # por debajo, la toma es tan borrosa que no sirve para acusar a nadie


def nitidez_cara(frame_bgr: np.ndarray, fila: np.ndarray) -> float:
    """Qué tan nítida salió la cara en esta toma (varianza del Laplaciano de su recorte a 96x96)."""
    import cv2
    x, y, w, h = (int(v) for v in fila[:4])
    recorte = frame_bgr[max(y, 0):max(y, 0) + h, max(x, 0):max(x, 0) + w]
    if recorte.size == 0:
        return 0.0
    gris = cv2.cvtColor(cv2.resize(recorte, (96, 96), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
    return float(cv2.Laplacian(gris, cv2.CV_64F).var())


def calidad_toma(nitidez: float) -> float:
    """0,1 (casi inservible) a 1 (nítida): el peso de esta toma al promediar."""
    return float(min(max((nitidez - 4.0) / (NITIDEZ_BUENA - 4.0), 0.1), 1.0))


class FaceEngine:
    """Envoltura de cv2.FaceDetectorYN + cv2.FaceRecognizerSF."""

    def __init__(self, detector_path: Path, recognizer_path: Path, score: float = 0.8) -> None:
        import cv2
        self._cv2 = cv2
        self._det = cv2.FaceDetectorYN.create(str(detector_path), "", (320, 320), score, 0.3, 5000)
        self._rec = cv2.FaceRecognizerSF.create(str(recognizer_path), "")

    def detect(self, frame_bgr: np.ndarray, ancho_max: int = 0) -> np.ndarray:
        """Filas de YuNet: x, y, w, h, 5 puntos (x, y), puntaje. Con ancho_max se busca sobre una copia reducida (a 4K el detector tarda
        segundos) y las coordenadas se devuelven en la imagen original, para reconocer con todos sus píxeles."""
        h, w = frame_bgr.shape[:2]
        k = ancho_max / w if ancho_max and w > ancho_max else 1.0
        img = cv2.resize(frame_bgr, None, fx=k, fy=k, interpolation=cv2.INTER_AREA) if k < 1 else frame_bgr
        self._det.setInputSize((img.shape[1], img.shape[0]))
        _, faces = self._det.detect(img)
        if faces is None:
            return np.empty((0, 15), np.float32)
        if k < 1:
            faces = faces.copy()
            faces[:, :14] /= k  # la columna 14 es el puntaje y no se escala
        return faces

    def embed_vivo(self, frame_bgr: np.ndarray, face_row: np.ndarray, ancho_chico: float = 56.0) -> np.ndarray:
        """Como embed, pero a una cara chica se le amplía el recorte x2 con Lanczos antes de alinearla (+0,02 de parecido medido a 32 px).
        Solo para reconocer en vivo: las plantillas del registro se siguen haciendo con embed."""
        if float(face_row[2]) >= ancho_chico:
            return self.embed(frame_bgr, face_row)
        import cv2
        alto, ancho = frame_bgr.shape[:2]
        m = float(face_row[2])
        x0, y0 = int(max(face_row[0] - m, 0)), int(max(face_row[1] - m, 0))
        x1, y1 = int(min(face_row[0] + face_row[2] + m, ancho)), int(min(face_row[1] + face_row[3] + m, alto))
        grande = cv2.resize(frame_bgr[y0:y1, x0:x1], None, fx=2, fy=2, interpolation=cv2.INTER_LANCZOS4)
        fila = np.array(face_row, np.float32)
        fila[[0, 4, 6, 8, 10, 12]] -= x0
        fila[[1, 5, 7, 9, 11, 13]] -= y0
        fila[:14] *= 2
        return self.embed(grande, fila)

    def embed(self, frame_bgr: np.ndarray, face_row: np.ndarray) -> np.ndarray:
        aligned = self._rec.alignCrop(frame_bgr, face_row)
        return _unit(self._rec.feature(aligned))


class FaceIdentifier:
    """Orquesta detección de rostros + identificación, ejecutándose solo cuando hace falta."""

    def __init__(self, engine: FaceEngine, gallery: Gallery, threshold: float = 0.363,
                 every: int = 3, retry: int = 15, person_class: int = 0) -> None:
        self.engine, self.gallery, self.threshold = engine, gallery, threshold
        self.every, self.person_class = every, person_class
        self.cache = IdentityCache(retry)

    def update(self, frame_bgr: np.ndarray, tracks, frame_idx: int) -> dict[int, Identity]:
        persons = [t for t in tracks if t.cls == self.person_class]
        self.cache.prune(t.id for t in persons)
        pending = [t for t in persons if self.cache.needs_identification(t.id, frame_idx)]
        if pending and frame_idx % self.every == 0:
            faces = self.engine.detect(frame_bgr)
            amap = assign_faces_to_tracks([f[:4] for f in faces], pending, self.person_class)
            for tid, fi in amap.items():
                name, score = self.gallery.match(self.engine.embed(frame_bgr, faces[fi]), self.threshold)
                self.cache.set(tid, name, score, frame_idx)
        return {t.id: ident for t in persons if (ident := self.cache.get(t.id)) is not None}

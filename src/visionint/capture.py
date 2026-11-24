"""Captura de video. Cámaras/streams se leen en un hilo y se entrega siempre el frame más reciente
(evita acumular latencia cuando el procesamiento es más lento que la cámara). Los archivos se leen
de forma síncrona, sin descartar frames, para que los benchmarks sean reproducibles."""

from __future__ import annotations

import threading

import cv2
import numpy as np


class VideoSource:
    def __init__(self, source: str, width: int = 640, height: int = 480) -> None:
        self.width, self.height = width, height
        s = str(source)
        if s.isdigit():
            self.live = True
            self._cap = cv2.VideoCapture(int(s), cv2.CAP_DSHOW)  # DSHOW arranca más rápido que MSMF en Windows
            self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
            self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
            self._cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        else:
            self.live = s.lower().startswith(("rtsp://", "http://", "https://"))
            self._cap = cv2.VideoCapture(s)
        if not self._cap.isOpened():
            raise RuntimeError(f"No se pudo abrir la fuente de video: {source!r}")

        self._lock = threading.Condition()
        self._frame: np.ndarray | None = None
        self._fresh = False
        self._stopped = False
        self._eof = False
        self._thread: threading.Thread | None = None
        if self.live:
            self._thread = threading.Thread(target=self._reader, daemon=True)
            self._thread.start()

    def _reader(self) -> None:
        while not self._stopped:
            ok, frame = self._cap.read()
            with self._lock:
                if not ok:
                    self._eof = True
                    self._lock.notify_all()
                    return
                self._frame, self._fresh = frame, True
                self._lock.notify_all()

    def read(self, timeout: float = 2.0) -> tuple[bool, np.ndarray | None]:
        if not self.live:
            ok, frame = self._cap.read()
            return ok, (frame if ok else None)
        with self._lock:
            self._lock.wait_for(lambda: self._fresh or self._eof, timeout=timeout)
            if not self._fresh:
                return False, None
            self._fresh = False
            return True, self._frame

    def release(self) -> None:
        self._stopped = True
        if self._thread is not None:
            self._thread.join(timeout=1.0)
        self._cap.release()

    def __enter__(self) -> "VideoSource":
        return self

    def __exit__(self, *exc) -> None:
        self.release()

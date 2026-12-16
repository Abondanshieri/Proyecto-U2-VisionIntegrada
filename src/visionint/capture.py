"""Captura de video. Cámaras/streams se leen en un hilo y se entrega siempre el frame más reciente
(evita acumular latencia cuando el procesamiento es más lento que la cámara). Los archivos se leen
de forma síncrona, sin descartar frames, para que los benchmarks sean reproducibles."""

from __future__ import annotations

import os
import threading
import time

import cv2
import numpy as np


class _MjpegHttp:
    """Lector MJPEG por HTTP sin FFmpeg: se cuelga menos con celulares (IP Camera, etc.) y se reconecta solo.
    Imita lo mínimo de cv2.VideoCapture: isOpened, read, release, set."""

    def __init__(self, url: str, espera_max: float = 20.0, pausa_max: float = 20.0) -> None:
        import urllib.parse
        u = urllib.parse.urlsplit(url)
        self._cab = {}
        if u.username is not None:
            import base64
            self._cab["Authorization"] = "Basic " + base64.b64encode(f"{urllib.parse.unquote(u.username)}:{urllib.parse.unquote(u.password or '')}".encode()).decode()
        self._url = urllib.parse.urlunsplit((u.scheme, u.hostname + (f":{u.port}" if u.port else ""), u.path or "/", u.query, ""))
        self._resp = None
        self._buf = b""
        self._parar = False
        self._espera_max = espera_max
        self._pausa_max = pausa_max  # s sin datos antes de dar el flujo por cortado
        self._conn = None
        self._abrir(intentos=1)

    def _abrir(self, intentos: int = 1) -> None:
        """Conecta con 5 s de plazo, pero una vez abierto tolera hasta 20 s sin datos: cortar y reabrir a la primera pausa
        deja a las apps de celular (un solo cliente) atendiendo la conexión muerta y alarga el corte."""
        import http.client
        import urllib.parse
        u = urllib.parse.urlsplit(self._url)
        ultimo = None
        for _ in range(intentos):
            try:
                conn = http.client.HTTPConnection(u.hostname, u.port or 80, timeout=5)
                conn.request("GET", (u.path or "/") + (f"?{u.query}" if u.query else ""), headers=self._cab)
                resp = conn.getresponse()
                if resp.status != 200:
                    conn.close()
                    raise OSError(f"HTTP {resp.status}")
                sock = conn.sock or getattr(getattr(resp.fp, "raw", None), "_sock", None)  # con respuestas HTTP/1.0 la conexión le entrega el socket a la respuesta
                if sock is not None:
                    sock.settimeout(self._pausa_max)
                self._conn, self._resp = conn, resp
                self._buf = b""
                return
            except Exception as e:  # noqa: BLE001
                ultimo = e
                time.sleep(1.0)
        self._resp = None
        self._error = ultimo

    def isOpened(self) -> bool:
        return self._resp is not None

    def set(self, *_a) -> bool:
        return False

    def _siguiente_jpeg(self) -> bytes | None:
        while True:
            ini = self._buf.find(b"\xff\xd8")
            if ini >= 0:
                fin = self._buf.find(b"\xff\xd9", ini + 2)
                if fin >= 0:
                    jpg, self._buf = self._buf[ini:fin + 2], self._buf[fin + 2:]
                    return jpg
                if ini > 0:
                    self._buf = self._buf[ini:]
            elif len(self._buf) > 4:
                self._buf = self._buf[-4:]
            trozo = self._resp.read1(65536)
            if not trozo:
                return None
            self._buf += trozo
            if len(self._buf) > 8_000_000:  # imagen imposible: empezar de cero
                self._buf = b""

    def read(self):
        limite = time.time() + self._espera_max
        while not self._parar:
            try:
                if self._resp is None:
                    self._abrir()
                jpg = self._siguiente_jpeg() if self._resp is not None else None
                if jpg is not None:
                    img = cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_COLOR)
                    if img is not None:
                        return True, img
                    continue
                raise OSError("flujo cortado")
            except Exception:  # noqa: BLE001
                self._cerrar()
                if time.time() > limite:
                    return False, None
                time.sleep(0.5)
        return False, None

    def _cerrar(self) -> None:
        for o in (self._resp, self._conn):
            try:
                if o is not None:
                    o.close()
            except Exception:  # noqa: BLE001
                pass
        self._resp = self._conn = None

    def release(self) -> None:
        self._parar = True
        self._cerrar()


class VideoSource:
    def __init__(self, source: str, width: int = 640, height: int = 480, rotar: int = 0, tapar=(), recortar=None) -> None:
        self.width, self.height = width, height
        self._recorte = tuple(recortar) if recortar else None  # (x1, y1, x2, y2) en fracciones 0..1: se descarta lo de fuera (techo, telón) antes de procesar
        self._tapar = tuple(tapar)  # rectángulos (x1, y1, x2, y2) en fracciones 0..1 que se pintan de negro: recuadros y textos que ponen las apps de cámara
        self._rotacion = {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180, 270: cv2.ROTATE_90_COUNTERCLOCKWISE}.get(int(rotar) % 360)  # para celulares que mandan la imagen girada
        s = str(source)
        if s == "env":  # el enlace (con usuario y clave) viene de VEEDOR_CAMARA: así no queda en la línea de comandos
            s = os.environ["VEEDOR_CAMARA"]
        if s.isdigit():
            self.live = True
            self._cap = cv2.VideoCapture(int(s), cv2.CAP_DSHOW)  # DSHOW arranca más rápido que MSMF en Windows
            self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
            self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
            self._cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        else:
            self.live = s.lower().startswith(("rtsp://", "http://", "https://"))
            self._cap = _MjpegHttp(s) if s.lower().startswith(("http://", "https://")) else cv2.VideoCapture(s)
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
            return ok, (self._preparar(frame) if ok else None)
        with self._lock:
            self._lock.wait_for(lambda: self._fresh or self._eof, timeout=timeout)
            if not self._fresh:
                return False, None
            self._fresh = False
            return True, self._preparar(self._frame)

    def _preparar(self, frame: np.ndarray) -> np.ndarray:
        if self._rotacion is not None:
            frame = cv2.rotate(frame, self._rotacion)
        if self._recorte:
            alto, ancho = frame.shape[:2]
            x1, y1, x2, y2 = self._recorte
            frame = frame[int(y1 * alto):int(y2 * alto), int(x1 * ancho):int(x2 * ancho)]
        if self._tapar:
            frame = frame.copy()  # el cuadro guardado lo comparten los hilos: no se toca
            alto, ancho = frame.shape[:2]
            for x1, y1, x2, y2 in self._tapar:
                frame[int(y1 * alto):int(y2 * alto), int(x1 * ancho):int(x2 * ancho)] = 0
        return frame

    def release(self) -> None:
        self._stopped = True
        if self._thread is not None:
            self._thread.join(timeout=1.0)
        self._cap.release()

    def __enter__(self) -> "VideoSource":
        return self

    def __exit__(self, *exc) -> None:
        self.release()

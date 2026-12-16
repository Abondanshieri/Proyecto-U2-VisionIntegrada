"""El lector MJPEG propio (celulares como cámara fija): con y sin Content-Length, con clave y reconectando."""
import http.server
import threading

import cv2
import numpy as np

from visionint.capture import VideoSource


def _jpeg(v: int) -> bytes:
    img = np.full((48, 64, 3), v, np.uint8)
    return cv2.imencode(".jpg", img)[1].tobytes()


def _servidor(con_largo: bool, pedir_clave: bool = False, cortar_primero: bool = False):
    estado = {"n": 0}

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a): pass

        def do_GET(self):
            estado["n"] += 1
            if pedir_clave and self.headers.get("Authorization") is None:
                self.send_response(401); self.end_headers(); return
            self.send_response(200); self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=--B"); self.end_headers()
            for i in range(40):
                j = _jpeg(40 + i * 4)
                cab = b"--B\r\nContent-Type: image/jpeg\r\n" + (f"Content-Length: {len(j)}\r\n".encode() if con_largo else b"") + b"\r\n"
                try:
                    self.wfile.write(cab + j + b"\r\n"); self.wfile.flush()
                except OSError:
                    return
                if cortar_primero and estado["n"] == 1 and i == 2:
                    return  # primera conexión: se corta a los 3 cuadros

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, estado


def _leer(url: str, n: int = 5):
    fuente = VideoSource(url)
    try:
        ok, imgs = True, []
        for _ in range(n):
            ok, img = fuente.read(timeout=5.0)
            if not ok: break
            imgs.append(img)
        return imgs
    finally:
        fuente.release()


def test_lee_cuadros_con_content_length():
    srv, _ = _servidor(True)
    imgs = _leer(f"http://127.0.0.1:{srv.server_port}/video")
    srv.shutdown()
    assert len(imgs) == 5 and imgs[0].shape == (48, 64, 3)


def test_lee_cuadros_sin_content_length():
    srv, _ = _servidor(False)
    imgs = _leer(f"http://127.0.0.1:{srv.server_port}/video")
    srv.shutdown()
    assert len(imgs) == 5


def test_manda_usuario_y_clave_del_enlace():
    srv, _ = _servidor(True, pedir_clave=True)
    imgs = _leer(f"http://admin:clave@127.0.0.1:{srv.server_port}/video", 3)
    srv.shutdown()
    assert len(imgs) == 3


def test_se_reconecta_si_se_corta_el_flujo():
    srv, estado = _servidor(True, cortar_primero=True)
    imgs = _leer(f"http://127.0.0.1:{srv.server_port}/video", 8)
    srv.shutdown()
    assert len(imgs) == 8 and estado["n"] >= 2


def test_gira_la_imagen():
    srv, _ = _servidor(True)
    f = VideoSource(f"http://127.0.0.1:{srv.server_port}/video", rotar=90)
    try:
        ok, img = f.read(timeout=5.0)
    finally:
        f.release(); srv.shutdown()
    assert ok and img.shape == (64, 48, 3)


def test_tapa_las_zonas_pedidas_sin_tocar_el_resto():
    srv, _ = _servidor(True)
    f = VideoSource(f"http://127.0.0.1:{srv.server_port}/video", tapar=[(0.5, 0.0, 1.0, 0.5)])
    try:
        ok, img = f.read(timeout=5.0)
    finally:
        f.release(); srv.shutdown()
    assert ok and img[:24, 32:].max() == 0 and img[24:, :].min() > 0 and img[:, :32].min() > 0


def test_una_pausa_corta_no_corta_ni_reabre_la_conexion():
    """Las apps de celular atienden a un solo cliente: reabrir ante cada pausa las deja atendiendo la conexión muerta."""
    import time
    estado = {"n": 0}

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a): pass

        def do_GET(self):
            estado["n"] += 1
            self.send_response(200); self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=--B"); self.end_headers()
            for i in range(6):
                j = _jpeg(60 + i * 20)
                try:
                    self.wfile.write(b"--B\r\nContent-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n" % len(j) + j + b"\r\n"); self.wfile.flush()
                except OSError:
                    return
                if i == 2:
                    time.sleep(1.5)  # pausa más larga que el plazo viejo de conexión, más corta que el nuevo

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        from visionint.capture import _MjpegHttp
        m = _MjpegHttp(f"http://127.0.0.1:{srv.server_port}/video", pausa_max=4.0)
        n = 0
        while n < 6:
            ok, _ = m.read()
            assert ok
            n += 1
        m.release()
    finally:
        srv.shutdown()
    assert estado["n"] == 1  # una sola conexión, sin reabrir


def test_recorta_la_imagen_y_el_resto_del_programa_ya_ve_solo_esa_parte():
    srv, _ = _servidor(True)
    f = VideoSource(f"http://127.0.0.1:{srv.server_port}/video", recortar=(0.0, 0.25, 1.0, 1.0))
    try:
        ok, img = f.read(timeout=5.0)
    finally:
        f.release(); srv.shutdown()
    assert ok and img.shape == (36, 64, 3)  # la imagen de prueba mide 48x64: queda el 75 % de la altura

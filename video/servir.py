"""Servidor estático mínimo para la carpeta video/ (sin registro en consola)."""
import functools, http.server, threading
from pathlib import Path

RAIZ = Path(__file__).resolve().parent


class _Silencioso(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k):
        pass


def servir(puerto: int = 8790):
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", puerto), functools.partial(_Silencioso, directory=str(RAIZ)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv

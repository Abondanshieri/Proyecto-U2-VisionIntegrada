"""Chrome por su protocolo de depuración (sin Playwright): abre una página, evalúa JS y captura cuadros."""
from __future__ import annotations

import base64
import json
import subprocess
import time
import urllib.request
from pathlib import Path

from websockets.sync.client import connect

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"


class Navegador:
    def __init__(self, puerto: int, perfil: Path, ancho=1920, alto=1080, gpu=True, extra=()):
        self.ancho, self.alto, self._id = ancho, alto, 0
        args = [CHROME, "--headless=new", f"--remote-debugging-port={puerto}", f"--user-data-dir={perfil}",
                f"--window-size={ancho},{alto}", "--hide-scrollbars", "--mute-audio", "--no-first-run",
                "--disable-background-timer-throttling", "--disable-renderer-backgrounding", "--force-device-scale-factor=1",
                "--ignore-gpu-blocklist"] + (["--use-angle=d3d11"] if gpu else ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        args += list(extra) + ["about:blank"]  # sin una página inicial, un perfil nuevo no crea ninguna pestaña a la que conectarse
        self.proceso = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(160):
            try:
                paginas = json.load(urllib.request.urlopen(f"http://127.0.0.1:{puerto}/json", timeout=1))
                self.ws = connect(next(p for p in paginas if p["type"] == "page")["webSocketDebuggerUrl"], max_size=None, ping_interval=None, ping_timeout=None, close_timeout=5)  # Chrome puede tardar en contestar con el equipo ocupado: no cortar por eso
                break
            except (OSError, StopIteration):
                time.sleep(0.25)
        else:
            raise RuntimeError("Chrome no abrió")
        self.cmd("Emulation.setDeviceMetricsOverride", width=ancho, height=alto, deviceScaleFactor=1, mobile=False)
        self.cmd("Page.enable")

    def cmd(self, metodo: str, **params):
        self._id += 1; mio = self._id  # los cuadros de la grabación también gastan números de mensaje
        self.ws.send(json.dumps({"id": mio, "method": metodo, "params": params}))
        while True:
            m = json.loads(self.ws.recv())
            self._evento(m)
            if m.get("id") == mio:
                if "error" in m:
                    raise RuntimeError(f"{metodo}: {m['error']}")
                return m["result"]

    _cuadros = None  # mientras graba: lista de (segundos, jpeg)
    _t0 = 0.0

    def _evento(self, m: dict) -> None:
        """Guarda y confirma los cuadros de la grabación aunque lleguen mientras se espera otra respuesta."""
        if self._cuadros is not None and m.get("method") == "Page.screencastFrame":
            p = m["params"]; self._cuadros.append((time.time() - self._t0, base64.b64decode(p["data"])))
            self._id += 1; self.ws.send(json.dumps({"id": self._id, "method": "Page.screencastFrameAck", "params": {"sessionId": p["sessionId"]}}))

    def ir(self, url: str) -> None:
        self.cmd("Page.navigate", url=url)
        for _ in range(200):
            if self.js("document.readyState") == "complete":
                return
            time.sleep(0.1)

    def js(self, expresion: str, esperar=True):
        r = self.cmd("Runtime.evaluate", expression=expresion, awaitPromise=esperar, returnByValue=True)
        if "exceptionDetails" in r:
            raise RuntimeError(r["exceptionDetails"].get("exception", {}).get("description", str(r["exceptionDetails"])))
        return r["result"].get("value")

    def captura(self, ruta: Path, jpeg=True, calidad=92) -> None:
        r = self.cmd("Page.captureScreenshot", format="jpeg" if jpeg else "png", **({"quality": calidad} if jpeg else {}))
        Path(ruta).write_bytes(base64.b64decode(r["data"]))

    def cerrar(self) -> None:
        try:
            self.cmd("Browser.close")
        except Exception:
            pass
        self.proceso.terminate()

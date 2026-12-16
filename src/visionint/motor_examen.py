"""Une cámara y modelos con las reglas. Tres hilos para que el video no espere a la IA:
leer la cámara, rostros (resolución completa, lo que da alcance) y personas/celulares (YOLO a 640)."""

from __future__ import annotations

import threading
import time

import cv2
import numpy as np

from .config import MODELS, Config
from .detector import MAX_RECORTES, Aparato, BuscadorRecortes, DetectorTracker, _sin_espera_activa, regiones_de_cabezas, regiones_de_rostros
from .examen import DUDOSO, Cara, Examen, de_frente, giro
from .face import NITIDEZ_MIN, FaceEngine, Gallery, calidad_toma, nitidez_cara
from .ronda import MIN_CARA_CONOCIDA, Ronda, clave_de

PERSONA, LAPTOP, CELULAR = 0, 63, 67
APARATOS = {CELULAR: "Celular", LAPTOP: "Laptop"}
PUNTAJE_TOP = 1       # vectores por persona que se promedian al puntuar: 1 = el mejor (como siempre). Con 3 el parecido en vivo cae a ~0,33 (medido 15/12): subir solo tras calibrar el umbral con scripts/calibrar_reconocimiento.py
MARGEN = 0.08         # diferencia mínima entre el mejor inscrito y el segundo para asignar un código
OTRA_PERSONA = 0.3    # parecido entre miradas por debajo del cual se olvida lo acumulado
PAUSA_ROSTROS = 0.15  # s  (≈6 pasadas/s: la gente está sentada)
PAUSA_OBJETOS = 0.2   # s  (5/s basta para un celular)
PAUSA_RECORTES = 0.05  # s entre pasadas de la segunda mirada (cada pasada mira hasta MAX_RECORTES zonas)
CADA_CABEZAS = 4        # cada cuántas pasadas de recortes se buscan audífonos (el modelo de Open Images tarda ~100 ms por recorte)
VENTANA_CABEZAS = 12.0  # s: los audífonos se quedan puestos, así que dos vistas en este tiempo bastan
OIV7 = {244: "Audífonos", 516: "Tableta"}  # clases de Open Images que se usan: Headphones, Tablet computer
VIGENCIA_RECORTE = 1.5  # s que un aparato visto en un recorte sigue dibujándose en la pizarra


def _iou(a, b) -> float:
    """Solapamiento de dos cajas x, y, ancho, alto."""
    ax2, ay2, bx2, by2 = a[0] + a[2], a[1] + a[3], b[0] + b[2], b[1] + b[3]
    w, h = min(ax2, bx2) - max(a[0], b[0]), min(ay2, by2) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.0
    return w * h / (a[2] * a[3] + b[2] * b[3] - w * h)


class MotorExamen:
    def __init__(self, cfg: Config, abrir_fuente, abrir_respaldo=None, paciencia: float = 10.0, volver: float = 30.0) -> None:
        cv2.setNumThreads(8)  # medido: deja núcleos libres para YOLO mientras se buscan rostros
        self.cfg = cfg
        self.abrir_fuente = abrir_fuente
        self.abrir_respaldo = abrir_respaldo  # cámara de reserva (p. ej. la webcam) si la principal se cae
        self.paciencia, self.volver = paciencia, volver  # s sin imagen antes de pasar al respaldo / s en respaldo antes de probar la principal
        self.camara = "principal"
        self.rostros = FaceEngine(cfg.face_detector, cfg.face_recognizer, cfg.face_score)
        self.galeria = Gallery()
        self.galeria.reload_if_changed(cfg.gallery_path)
        self.objetos = DetectorTracker(cfg)
        self.recortes = BuscadorRecortes(cfg)  # segunda mirada: aparatos en un recorte ampliado alrededor de cada persona
        pesos = MODELS / "yolov8n-oiv7.onnx"
        self.auriculares = BuscadorRecortes(cfg, clases=tuple(OIV7), conf=0.35, pesos=pesos, nombres=OIV7) if pesos.exists() else None  # sin el archivo no se buscan audífonos
        self.aparatos_recorte: list[tuple[float, Aparato]] = []
        self._vuelta = self._vuelta_cabezas = self._pasadas = 0
        self.examen = Examen(lambda: set(self.galeria.names))
        self.evidencias: dict[int, bytes] = {}
        self.token = clave_de(cfg.gallery_path.with_name("ronda.clave"))  # clave del enlace de la ronda (gallery/ no va a git)
        # la ronda usa sus propios modelos: YuNet/SFace/ONNX no admiten llamadas simultáneas desde otro hilo
        self.rostros_ronda = FaceEngine(cfg.face_detector, cfg.face_recognizer, cfg.face_score)
        onnx = MODELS / "yolo11n-320.onnx"
        from ultralytics import YOLO
        self._yolo_ronda = YOLO(str(onnx if onnx.exists() else MODELS / "yolo11n.pt"), task="detect")
        with _sin_espera_activa(3):
            self._objetos_ronda(np.zeros((320, 320, 3), np.uint8))
        self.ronda = Ronda(self._objetos_ronda, self._dueno_del_celular, self._avisar_ronda,
                           caras=self._caras_ronda, avisar_persona=self._avisar_persona_ronda,
                           pendientes=self._pendientes_ronda, resolver=self._resolver_verificacion)
        self.tracks: list = []
        self.ritmo = {"video": 0.0, "rostros": 0.0, "objetos": 0.0, "recortes": 0.0}
        self.error: str | None = None
        self._frame: np.ndarray | None = None
        self._evi_nitidez: dict[int, float] = {}  # nitidez de la evidencia guardada y hasta cuándo se puede mejorar
        self._evi_hasta: dict[int, float] = {}
        self._t_frame = time.monotonic()  # cuándo llegó el último cuadro: si pasa mucho, la cámara dejó de enviar
        self._vivo = threading.Event()

    def arrancar(self) -> None:
        self._vivo.set()
        for f in (self._leer, self._mirar_rostros, self._mirar_objetos, self._mirar_recortes):
            threading.Thread(target=f, daemon=True).start()

    def parar(self) -> None:
        self._vivo.clear()

    def iniciar(self) -> None:
        self.evidencias.clear()
        self._evi_nitidez.clear()
        self._evi_hasta.clear()
        self.examen.iniciar(time.monotonic())

    def terminar(self) -> None:
        self.examen.terminar()  # las alertas quedan a la vista hasta iniciar otro examen

    def estado(self) -> dict:
        frame = self._frame
        cajas = [(t.cls, t.id, [t.box[0], t.box[1], t.box[2] - t.box[0], t.box[3] - t.box[1]]) for t in self.tracks]
        base = self.examen.estado(time.monotonic())
        for a in base["alertas"]:
            a["zona"] = self._zona(a["caja"]) if a["origen"] == "fija" else ""
        return {**base, "inscritos": len(set(self.galeria.names)),
                "ronda": self.ronda.estado(),
                "tamano": [frame.shape[1], frame.shape[0]] if frame is not None else None,
                "celulares": [c for cls, _, c in cajas if cls == CELULAR],
                "aparatos": self._aparatos_visibles(cajas),
                "personas": [{"id": i, "caja": c} for cls, i, c in cajas if cls == PERSONA],
                "ritmo": {k: round(v, 1) for k, v in self.ritmo.items()}, "error": self._aviso_camara(), "camara": self.camara}

    def _aparatos_visibles(self, cajas) -> list[dict]:
        """Celulares y laptops a la vista (pasada completa + segunda mirada), sin repetir el mismo aparato."""
        salida = [{"nombre": APARATOS[cls], "caja": c} for cls, _, c in cajas if cls in APARATOS]
        ahora = time.monotonic()
        for t, a in list(self.aparatos_recorte):
            if ahora - t > VIGENCIA_RECORTE:
                continue
            caja = [a.box[0], a.box[1], a.box[2] - a.box[0], a.box[3] - a.box[1]]
            if not any(s["nombre"] == a.nombre and _iou(s["caja"], caja) > 0.3 for s in salida):
                salida.append({"nombre": a.nombre, "caja": caja})
        return salida

    def _aviso_camara(self) -> str | None:
        """Si la cámara se calla, el panel se quedaría con el último cuadro sin decir nada: se avisa."""
        if self.error or self._frame is None:
            return self.error
        quieto = time.monotonic() - self._t_frame
        return f"La cámara dejó de enviar imagen hace {quieto:.0f} s" if quieto > 4 else None

    # --- ronda del vigilante ---
    def _objetos_ronda(self, frame: np.ndarray):
        r = self._yolo_ronda.predict(frame, imgsz=320, conf=0.3, classes=[PERSONA, CELULAR], device="cpu", verbose=False)[0]
        cajas = [(c, b) for c, b in zip(r.boxes.cls.int().tolist(), r.boxes.xyxy.cpu().numpy().tolist())]
        return [b for c, b in cajas if c == PERSONA], [b for c, b in cajas if c == CELULAR]

    def _dueno_del_celular(self, frame: np.ndarray, caja) -> str | None:
        """De cerca el rostro es grande: se reconoce al que sostiene el celular (el rostro más cercano por encima)."""
        cx, cy = (caja[0] + caja[2]) / 2, (caja[1] + caja[3]) / 2
        candidatos = [f for f in self.rostros_ronda.detect(frame)
                      if abs(f[0] + f[2] / 2 - cx) < 3 * f[2] and cy > f[1] + f[3] / 2 - f[3]]
        if not candidatos:
            return None
        cara = min(candidatos, key=lambda f: (f[0] + f[2] / 2 - cx) ** 2 + (f[1] + f[3] / 2 - cy) ** 2)
        return self.galeria.match(self.rostros_ronda.embed(frame, cara), self.cfg.face_threshold)[0]

    def _caras_ronda(self, frame: np.ndarray) -> list[dict]:
        """Rostros de cerca: inscrito (con su código), claramente nadie inscrito ("claro") o dudoso (puntaje cercano al umbral:
        mejor no acusar que acusar a un inscrito borroso). Los de menos de MIN_CARA_CONOCIDA px ni se intentan reconocer."""
        salida = []
        for f in self.rostros_ronda.detect(frame):
            caja = tuple(float(v) for v in f[:4])
            if caja[2] < MIN_CARA_CONOCIDA:
                salida.append({"caja": caja, "codigo": None, "claro": False})
                continue
            nombre, puntaje, dudoso = self.galeria.match_robusto(self.rostros_ronda.embed_vivo(frame, f), self.cfg.face_threshold, MARGEN, top=PUNTAJE_TOP)
            salida.append({"caja": caja, "codigo": nombre, "claro": not dudoso and (bool(nombre) or puntaje < 0.85 * self.cfg.face_threshold)})
        return salida

    def _zona(self, caja) -> str:
        """Dónde está ese asiento, visto desde la pizarra, para que quien recorre lo encuentre: izquierda/centro/derecha y al frente/medio/fondo."""
        frame = self._frame
        if frame is None or not caja:
            return ""
        alto, ancho = frame.shape[:2]
        cx = (caja[0] + caja[2] / 2) / ancho
        lado = "a la izquierda" if cx < 0.34 else "a la derecha" if cx > 0.66 else "al centro"
        grande = caja[2] / ancho  # un rostro grande está cerca de la cámara
        fila = "al frente" if grande >= 0.10 else "en el medio" if grande >= 0.045 else "al fondo"
        return f"{fila}, {lado}"

    def _pendientes_ronda(self) -> list[dict]:
        return [{"n": a.n, "motivo": a.motivo, "esperado": a.esperado, "zona": self._zona(a.caja), "hora": a.hora} for a in self.examen.pendientes()]

    def _resolver_verificacion(self, n: int, estado: str, quien, nota: str, frame: np.ndarray, caja) -> None:
        """El vigilante comparó de cerca: la alerta queda resuelta y su foto de cerca reemplaza a la de la cámara fija."""
        a = self.examen.resolver(n, estado, nota)
        if a is not None and frame is not None:  # la revisión manual no trae imagen
            self._guardar_evidencia(a, frame, caja)

    def _avisar_persona_ronda(self, t: float, caja, frame: np.ndarray) -> None:
        alerta = self.examen.avisar_ronda_persona(t, caja, extra=len(self.ronda.mapa.marcas))
        if alerta is not None:
            self._guardar_evidencia(alerta, frame, caja)

    def _avisar_ronda(self, t: float, codigo: str | None, caja, frame: np.ndarray) -> None:
        alerta = self.examen.avisar_ronda(t, codigo, caja, extra=len(self.ronda.mapa.marcas))
        if alerta is None:
            return
        self._guardar_evidencia(alerta, frame, caja)

    def _guardar_evidencia(self, alerta, frame: np.ndarray, caja) -> None:
        alto, ancho = frame.shape[:2]
        x, y, w, h = caja
        m = 1.2 * max(w, h)
        recorte = frame[int(max(y - m, 0)):int(min(y + h + m, alto)), int(max(x - m, 0)):int(min(x + w + m, ancho))]
        ok, jpg = cv2.imencode(".jpg", recorte, [cv2.IMWRITE_JPEG_QUALITY, 85])
        if ok:
            self.evidencias[alerta.n] = jpg.tobytes()

    # --- hilos ---
    def _marcar(self, nombre: str, antes: float) -> float:
        ahora = time.monotonic()
        self.ritmo[nombre] = 0.9 * self.ritmo[nombre] + 0.1 / max(ahora - antes, 1e-3)
        return ahora

    def _leer(self) -> None:
        """Lee la cámara. Una pausa no la cierra: se espera hasta `paciencia` s (reabrir ante cada tropiezo confunde a las apps de
        celular, que atienden a un solo cliente). Si la principal falla dos veces seguidas, pasa a la de respaldo y cada `volver` s
        prueba otra vez la principal."""
        antes = time.monotonic()
        respaldo_desde: float | None = None
        fallos = 0
        while self._vivo.is_set():
            en_respaldo = respaldo_desde is not None
            self.camara = "respaldo" if en_respaldo else "principal"
            abrir = self.abrir_respaldo if en_respaldo else self.abrir_fuente
            probar_principal = False
            try:
                with abrir() as fuente:
                    while self._vivo.is_set():
                        if en_respaldo and time.monotonic() - respaldo_desde > self.volver:
                            probar_principal = True
                            break
                        ok, frame = fuente.read(timeout=self.paciencia if fuente.live else 2.0)
                        if not ok:
                            break
                        if not en_respaldo:
                            fallos = 0
                        self._frame, self.error, self._t_frame = frame, None, time.monotonic()
                        antes = self._marcar("video", antes)
                        if not fuente.live:
                            time.sleep(1 / 30)
            except Exception as e:  # cámara desconectada: se avisa en pantalla y se reintenta
                self.error = f"Sin cámara: {e}"
            if probar_principal:
                respaldo_desde, fallos = None, 0
            elif self._vivo.is_set() and not en_respaldo:
                fallos += 1
                if fallos >= 2 and self.abrir_respaldo is not None:
                    respaldo_desde = time.monotonic()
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

            def identificar(memoria, fila, calidad, frame=frame):
                v = self.rostros.embed_vivo(frame, fila)
                if memoria and float(v @ memoria.unitario()) < OTRA_PERSONA:
                    memoria.clear()  # ahora hay otra persona en el sitio
                memoria.agregar(v, calidad)  # las tomas borrosas pesan menos
                codigo, puntaje, dudoso = self.galeria.match_robusto(memoria.vector(), self.cfg.face_threshold, MARGEN, top=PUNTAJE_TOP)
                return (DUDOSO if dudoso else codigo), puntaje

            def toma(f):
                nitidez = nitidez_cara(frame, f)
                return calidad_toma(nitidez), de_frente(f) and nitidez >= NITIDEZ_MIN  # una toma muy borrosa no sirve para acusar

            caras = []
            for f in self.rostros.detect(frame, ancho_max=1920):
                calidad, apta = toma(f)
                caras.append(Cara(tuple(float(x) for x in f[:4]), lambda m, f=f, q=calidad: identificar(m, f, q), apta, giro(f)))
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
            for cls, nombre in APARATOS.items():
                self.examen.aparatos(inicio, nombre, [t.box for t in self.tracks if t.cls == cls])
            self._guardar_evidencias(frame)
            antes = self._marcar("objetos", antes)
            time.sleep(max(PAUSA_OBJETOS - (time.monotonic() - inicio), 0.01))

    def _mirar_recortes(self) -> None:
        """Segunda mirada: en un recorte ampliado alrededor de cada rostro se ven celulares y laptops que la pasada completa pierde."""
        antes = time.monotonic()
        while self._vivo.is_set():
            inicio, frame = time.monotonic(), self._frame
            with self.examen.candado:
                cajas = [l.caja for l in self.examen.lugares]
            zonas = regiones_de_rostros(cajas, frame.shape[:2], MAX_RECORTES, self._vuelta) if frame is not None else []
            if not zonas:
                time.sleep(0.15)
                continue
            self._vuelta += MAX_RECORTES
            hallados = self.recortes.buscar(frame, zonas)
            for nombre in {a.nombre for a in hallados}:
                self.examen.aparatos(inicio, nombre, [a.box for a in hallados if a.nombre == nombre])
            self.aparatos_recorte = [(t, a) for t, a in self.aparatos_recorte if inicio - t <= VIGENCIA_RECORTE] + [(inicio, a) for a in hallados]
            self._pasadas += 1
            if self.auriculares is not None and self._pasadas % CADA_CABEZAS == 0:
                cabezas = regiones_de_cabezas(cajas, frame.shape[:2], 2, self._vuelta_cabezas)
                self._vuelta_cabezas += 2
                puestos = self.auriculares.buscar(frame, cabezas) if cabezas else []
                for nombre in {a.nombre for a in puestos}:
                    self.examen.aparatos(inicio, nombre, [a.box for a in puestos if a.nombre == nombre], VENTANA_CABEZAS)
                self.aparatos_recorte += [(inicio, a) for a in puestos]
            antes = self._marcar("recortes", antes)
            time.sleep(PAUSA_RECORTES)

    def _guardar_evidencias(self, frame: np.ndarray) -> None:
        """Recorte del momento de cada alerta. Solo en memoria: se borra al iniciar otro examen o al cerrar."""
        ahora = time.monotonic()
        with self.examen.candado:
            alertas = [a for a in self.examen.alertas if a.origen == "fija"]
        alto, ancho = frame.shape[:2]
        for a in alertas:
            nueva = a.n not in self.evidencias
            if not nueva and ahora > self._evi_hasta.get(a.n, 0.0):
                continue  # ya está guardada y pasó el segundo de gracia
            x, y, w, h = a.caja or (0, 0, ancho, alto)
            margen = 1.5 * max(w, h)
            x1, y1 = int(max(x - margen, 0)), int(max(y - margen, 0))
            x2, y2 = int(min(x + w + margen, ancho)), int(min(y + h + margen, alto))
            recorte = frame[y1:y2, x1:x2]
            if recorte.size == 0:
                continue
            # segunda toma: durante 1,5 s después de la alerta se queda la imagen más nítida, no la primera que salió
            nitidez = float(cv2.Laplacian(cv2.cvtColor(recorte, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var())
            if not nueva and nitidez <= 1.1 * self._evi_nitidez.get(a.n, 0.0):
                continue
            ok, jpg = cv2.imencode(".jpg", recorte, [cv2.IMWRITE_JPEG_QUALITY, 85])
            if ok:
                self.evidencias[a.n] = jpg.tobytes()
                self._evi_nitidez[a.n] = nitidez
                if nueva:
                    self._evi_hasta[a.n] = ahora + 1.5

    # --- imagen para la pantalla ---
    def cuadro(self, ancho: int = 1920) -> bytes | None:
        """El video sale limpio: los recuadros los dibuja el panel, nítidos a cualquier tamaño."""
        frame = self._frame
        if frame is None:
            return None
        k = ancho / frame.shape[1]
        img = cv2.resize(frame, None, fx=k, fy=k) if k < 1 else frame
        return cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 80])[1].tobytes()

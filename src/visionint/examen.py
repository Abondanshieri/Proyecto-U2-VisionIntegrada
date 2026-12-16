"""Reglas del examen. Sin cámara ni modelos: recibe rostros y celulares ya detectados y decide.

Los asientos son libres: cada persona vista crea un "lugar" y, al iniciar, se fija quién está en cada uno."""

from __future__ import annotations

import threading
import time
from collections import Counter, deque
from dataclasses import dataclass, field
from typing import Callable

from .memoria import MemoriaRostro

# alertas sobre QUIÉN está en un asiento: la ronda las puede verificar de cerca (comparando el rostro con el titular que se fijó al iniciar)
VERIFICABLES = {"Cambio de sitio", "Otra persona en este sitio", "Persona no registrada", "Llegó después del inicio",
                "Mira a los lados con frecuencia", "Se mueve mucho"}
MANUALES = {"Mira a los lados con frecuencia", "Se mueve mucho"}  # conducta: el vigilante la revisa de cerca y decide él (no se compara un rostro)
DISPOSITIVOS = ("Celular", "Laptop", "Audífonos", "Tableta")  # aparatos que se buscan en la mesa y las manos
# señal de conducta (no es una acusación: es una razón para que quien recorre vaya a mirar). Umbrales conservadores.
VENTANA_CONDUCTA = 60.0   # s que se miran hacia atrás
GIRO_LADO = 0.30          # cuánto hay que girar la cabeza para contar como «mira a un lado» (0,5 = la nariz sobre un ojo)
GIRO_FRENTE = 0.15        # y cuánto volver al frente para poder contar otro giro
GIROS_ALERTA = 8          # giros a los lados en la ventana para avisar
MOVER_ALERTA = 0.6        # anchos de cara por segundo, sostenido: se mueve mucho (un rostro quieto, con el ruido del detector, anda en ~0,1)
REPOSO_CONDUCTA = 120.0   # s antes de volver a avisar lo mismo del mismo sitio
DUDOSO = "?"       # lo devuelve `identificar` cuando el rostro se parece a dos inscritos casi igual: ni se asigna ni se acusa
MIN_ROSTRO = 50      # px: por debajo no se acusa a nadie (en simulación reconoce desde 32 px; ajustar en el aula)
REVERIFICAR = 1.5    # s sin volver a identificar a quien ya está confirmado (ahorra CPU)
SIN_ROSTRO = 20.0    # s sin ver la cara antes de marcar ámbar (escribir con la cabeza baja es normal)
OLVIDO = 3.0         # s: antes de iniciar, un lugar vacío desaparece
DUDA = 4.0           # s sin coincidir antes de decir "no registrada" (girar la cabeza no basta)


def giro(fila) -> float:
    """Cuánto está girada la cabeza: posición de la nariz respecto al centro de los ojos, en anchos entre ojos. Su signo dice el lado."""
    ojo_a, ojo_b = sorted((float(fila[4]), float(fila[6])))
    return 0.0 if ojo_b - ojo_a < 1 else (float(fila[8]) - (ojo_a + ojo_b) / 2) / (ojo_b - ojo_a)


def contar_giros(muestras: list[tuple]) -> int:
    """Giros sostenidos a un lado (de frente -> de lado -> de frente). muestras: (t, giro, ...) en orden; hace falta 2 muestras seguidas de lado."""
    eventos, lado, seguidas = 0, False, 0
    for m in muestras:
        g = abs(m[1])
        if g >= GIRO_LADO:
            seguidas += 1
            if seguidas >= 2 and not lado:
                eventos, lado = eventos + 1, True
        else:
            seguidas = 0
            if g <= GIRO_FRENTE:
                lado = False
    return eventos


def velocidad_movimiento(muestras: list[tuple]) -> float:
    """Cuánto se mueve el rostro, en anchos de cara por segundo. muestras: (t, giro, cx, cy, ancho)."""
    if len(muestras) < 2 or muestras[-1][0] - muestras[0][0] <= 0:
        return 0.0
    recorrido = sum(((b[2] - a[2]) ** 2 + (b[3] - a[3]) ** 2) ** 0.5 / max(b[4], 1.0) for a, b in zip(muestras, muestras[1:]))
    return recorrido / (muestras[-1][0] - muestras[0][0])


def de_frente(fila) -> bool:
    """Con los puntos de YuNet (ojos, nariz, boca): si está girado o agachado, un "no coincide" no cuenta."""
    ancho = fila[2]
    ojo_a, ojo_b = sorted((fila[4], fila[6]))
    ojos_y, boca_y = (fila[5] + fila[7]) / 2, (fila[11] + fila[13]) / 2
    if ojo_b - ojo_a < 0.25 * ancho or boca_y <= ojos_y:
        return False
    return 0.2 <= (fila[8] - ojo_a) / (ojo_b - ojo_a) <= 0.8 and 0.25 <= (fila[9] - ojos_y) / (boca_y - ojos_y) <= 0.8


@dataclass
class Cara:
    caja: tuple[float, float, float, float]  # x, y, ancho, alto
    identificar: Callable[[MemoriaRostro], tuple[str | None, float]]  # (código, parecido); solo si hace falta (es lo caro)
    frontal: bool = True
    giro: float | None = None  # hacia dónde mira (ver giro()); None si no se midió


@dataclass
class Lugar:
    n: int
    caja: tuple[float, float, float, float]
    visto: float
    verificado: float = -1e9
    votos: deque = field(default_factory=lambda: deque(maxlen=5))
    titular: str | None = None
    tarde: bool = False
    motivo: str | None = None
    duda_desde: float | None = None
    puntaje: float = 0.0
    muestras: deque = field(default_factory=lambda: deque(maxlen=900))  # (t, giro, cx, cy, ancho): para la señal de conducta
    senal: str | None = None  # conducta que se está avisando en este sitio (ámbar, no rojo)
    senal_hasta: float = 0.0
    memoria: MemoriaRostro = field(default_factory=MemoriaRostro)  # las mejores miradas recientes, para promediar

    @property
    def centro(self):
        x, y, w, h = self.caja
        return x + w / 2, y + h / 2

    def identidad(self) -> str | None:
        """Código con al menos 2 coincidencias entre las últimas 5 miradas."""
        cuenta = Counter(v for v in self.votos if v)
        return cuenta.most_common(1)[0][0] if cuenta and cuenta.most_common(1)[0][1] >= 2 else None

    def desconocido(self) -> bool:
        return sum(v is None for v in self.votos) >= 4


@dataclass
class Alerta:
    n: int
    hora: str
    lugar: int | None
    codigo: str | None
    motivo: str
    caja: tuple[float, float, float, float] | None = None
    origen: str = "fija"  # "fija": cámara de la pizarra; "ronda": celular del vigilante (otra imagen y otras coordenadas)
    esperado: str | None = None  # quién debía estar en ese asiento (el titular fijado al iniciar)
    verificacion: str | None = None  # None: no se verifica; "pendiente" | "descartada" (falsa alarma) | "confirmada"
    nota: str = ""  # el resultado de la verificación, en palabras


class Examen:
    def __init__(self, inscritos: Callable[[], set[str]]) -> None:
        self.inscritos = inscritos
        self.lugares: list[Lugar] = []
        self.alertas: list[Alerta] = []
        self.inicio: float | None = None
        self.candado = threading.RLock()
        self._siguiente = 1
        self._activas: set[tuple] = set()
        self._telefonos: dict[tuple[str, int | None], list[float]] = {}  # (aparato, sitio) -> cuándo se vio

    # --- control ---
    def iniciar(self, t: float) -> None:
        with self.candado:
            self.inicio = t
            self.alertas.clear()
            self._activas.clear()
            self._telefonos.clear()
            for l in self.lugares:
                l.titular, l.tarde, l.motivo = l.identidad(), False, None
                l.visto = t
                l.muestras.clear(); l.senal = None

    def terminar(self) -> None:
        with self.candado:
            self.inicio = None
            self.lugares.clear()

    # --- entradas ---
    def observar(self, t: float, caras: list[Cara]) -> None:
        with self.candado:
            libres = list(self.lugares)
            for c in sorted(caras, key=lambda c: -c.caja[2]):
                l = self._cercano(c.caja, libres)
                if l is None:
                    l = Lugar(self._siguiente, c.caja, t, tarde=self.inicio is not None)
                    self._siguiente += 1
                    self.lugares.append(l)
                else:
                    libres.remove(l)
                l.caja, l.visto = c.caja, t
                if c.giro is not None and c.caja[2] >= MIN_ROSTRO:
                    l.muestras.append((t, c.giro, c.caja[0] + c.caja[2] / 2, c.caja[1] + c.caja[3] / 2, c.caja[2]))
                    if self.inicio is not None:
                        self._vigilar_conducta(t, l)
                confirmado = l.identidad()
                if confirmado and l.votos[-1] == confirmado and t - l.verificado < REVERIFICAR:
                    continue
                codigo, puntaje = c.identificar(l.memoria)
                l.verificado = t
                if codigo == DUDOSO:
                    self._evaluar(t, l)  # sin voto: no se le asigna un código a la ligera ni se le acusa de no estar inscrito
                    continue
                if codigo is not None:
                    l.votos.append(codigo)
                    l.puntaje = puntaje
                    l.duda_desde = None
                elif c.caja[2] >= MIN_ROSTRO and c.frontal:
                    l.votos.append(None)
                    l.duda_desde = t if l.duda_desde is None else l.duda_desde
                self._evaluar(t, l)
            if self.inicio is None:
                self.lugares = [l for l in self.lugares if t - l.visto <= OLVIDO]

    def celulares(self, t: float, cajas: list[tuple[float, float, float, float]]) -> None:
        """cajas en formato x1, y1, x2, y2."""
        self.aparatos(t, "Celular", cajas)

    def aparatos(self, t: float, nombre: str, cajas: list[tuple[float, float, float, float]], ventana: float = 3.0) -> None:
        """Un aparato (Celular, Laptop, Audífonos...) visto cerca de alguien; se avisa al verlo dos veces dentro de `ventana` s. cajas: x1, y1, x2, y2."""
        with self.candado:
            if self.inicio is None:
                return
            for x1, y1, x2, y2 in cajas:
                cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
                # el celular es de quien está encima: cerca en horizontal y con la cara más arriba
                cerca = [l for l in self.lugares if abs(l.centro[0] - cx) < 2.5 * l.caja[2]
                         and -l.caja[3] < cy - l.centro[1] < 6 * l.caja[3]]
                l = min(cerca, key=lambda l: abs(l.centro[0] - cx) / l.caja[2] + abs(cy - l.centro[1]) / l.caja[3],
                        default=None)
                clave = (nombre, l.n if l else None)
                vistas = [v for v in self._telefonos.get(clave, []) if t - v <= ventana] + [t]
                self._telefonos[clave] = vistas
                if len(vistas) >= 2:
                    self._alertar(t, l, nombre, (x1, y1, x2 - x1, y2 - y1), reposo=30.0)

    def _vigilar_conducta(self, t: float, l: Lugar) -> None:
        """Muchos giros a los lados o mucho movimiento: una señal ámbar para que la ronda vaya a mirar, nunca una acusación."""
        m = [x for x in l.muestras if t - x[0] <= VENTANA_CONDUCTA]
        if contar_giros(m) >= GIROS_ALERTA:
            motivo = "Mira a los lados con frecuencia"
        elif len(m) >= 30 and velocidad_movimiento([x for x in m if t - x[0] <= 15.0]) >= MOVER_ALERTA:
            motivo = "Se mueve mucho"
        else:
            return
        if self._alertar(t, l, motivo, l.caja, reposo=REPOSO_CONDUCTA) is not None:
            l.senal, l.senal_hasta = motivo, t + REPOSO_CONDUCTA

    # --- reglas ---
    def _cercano(self, caja, libres):
        x, y, w, h = caja
        cx, cy = x + w / 2, y + h / 2
        def dist(l):
            return ((l.centro[0] - cx) ** 2 + (l.centro[1] - cy) ** 2) ** 0.5
        l = min(libres, key=dist, default=None)
        return l if l is not None and dist(l) <= 1.2 * max(w, l.caja[2]) else None

    def _evaluar(self, t: float, l: Lugar) -> None:
        if self.inicio is None:
            return
        quien, motivo = l.identidad(), None
        if quien and self._disputado(t, l, quien):
            l.motivo = None
            return  # otro sitio se parece más a ese código: aquí no hay certeza
        otros = {o.titular for o in self.lugares if o is not l and o.titular}
        if quien:
            if quien == l.titular:
                motivo = None
            elif quien in otros:
                motivo = "Cambio de sitio"
            elif l.titular:
                motivo = "Otra persona en este sitio"
            elif l.tarde:
                motivo = "Llegó después del inicio"
            else:
                l.titular = quien  # se le reconoció recién después de iniciar
        elif l.desconocido() and l.duda_desde is not None and t - l.duda_desde >= DUDA:
            motivo = "Persona no registrada"
        else:
            return  # sin certeza todavía: se conserva lo anterior
        l.motivo = motivo
        if motivo:
            self._alertar(t, l, motivo, l.caja)

    def _disputado(self, t: float, l: Lugar, quien: str) -> bool:
        """Un código solo puede estar en un sitio: entre dos a la vista, se queda el de mayor parecido."""
        return t - l.visto <= 1.0 and any(o is not l and t - o.visto <= 1.0 and o.identidad() == quien and o.puntaje > l.puntaje
                   for o in self.lugares)

    def _alertar(self, t, l, motivo, caja, reposo: float | None = None, codigo: str | None = None,
                 extra=None, origen: str = "fija") -> Alerta | None:
        quien = ((l.identidad() or l.titular) if l else None) or codigo
        clave = (l.n if l else None, motivo, quien)
        if reposo:
            clave += (int((t - self.inicio) // reposo),)
        if extra is not None:
            clave += (extra,)
        if clave in self._activas:
            return None
        self._activas.add(clave)
        alerta = Alerta(len(self.alertas) + 1, time.strftime("%H:%M:%S"), l.n if l else None, quien, motivo,
                        caja, origen)
        if motivo in VERIFICABLES and origen == "fija":
            alerta.verificacion, alerta.esperado = "pendiente", (l.titular if l else None)
        self.alertas.append(alerta)
        return alerta

    # --- verificación por la ronda ---
    def pendientes(self) -> list[Alerta]:
        with self.candado:
            return [a for a in self.alertas if a.verificacion == "pendiente"]

    def resolver(self, n: int, estado: str, nota: str) -> Alerta | None:
        """estado: \"descartada\" (era quien debía: falsa alarma) o \"confirmada\" (otra persona o no inscrita)."""
        with self.candado:
            a = next((x for x in self.alertas if x.n == n and x.verificacion == "pendiente"), None)
            if a is not None:
                a.verificacion, a.nota = estado, nota
            return a

    def avisar_ronda(self, t: float, codigo: str | None, caja, extra=None) -> Alerta | None:
        """Celular visto de cerca por quien recorre el salón; si se reconoció a su dueño, se une a su sitio."""
        with self.candado:
            if self.inicio is None:
                return None
            l = next((o for o in self.lugares if codigo and codigo in (o.identidad(), o.titular)), None)
            return self._alertar(t, l, "Celular visto en la ronda", caja, reposo=30.0, codigo=codigo,
                                 extra=extra, origen="ronda")

    def avisar_ronda_persona(self, t: float, caja, extra=None) -> Alerta | None:
        """Un rostro que no coincide con nadie inscrito, visto de cerca por quien recorre el salón."""
        with self.candado:
            if self.inicio is None:
                return None
            return self._alertar(t, None, "Persona no registrada (ronda)", caja, reposo=30.0, extra=extra, origen="ronda")

    # --- salida ---
    def estado(self, t: float) -> dict:
        with self.candado:
            lugares = []
            for l in self.lugares:
                quien = l.identidad()
                aparato = next((nom for nom in DISPOSITIVOS if self.inicio is not None and len(self._telefonos.get((nom, l.n), [])) >= 2
                                and t - self._telefonos[(nom, l.n)][-1] <= 4.0), None)
                if aparato:
                    color, motivo = "rojo", aparato
                elif l.motivo:
                    color, motivo = "rojo", l.motivo
                elif l.senal and t <= l.senal_hasta:
                    color, motivo = "ambar", l.senal
                elif self.inicio is not None and t - l.visto > SIN_ROSTRO:
                    color, motivo = "ambar", "No se ve su rostro"
                elif quien and t - l.visto > OLVIDO and any(
                        o is not l and o.identidad() == quien and t - o.visto <= OLVIDO for o in self.lugares):
                    color, motivo = "ambar", "Dejó este sitio"
                elif quien and self._disputado(t, l, quien):
                    color, motivo, quien = "ambar", "Identificando", None
                elif quien:
                    color, motivo = "verde", None
                else:
                    color, motivo = "ambar", "Muy lejos" if l.caja[2] < MIN_ROSTRO else "Identificando"
                lugares.append({"n": l.n, "codigo": quien or (l.titular if motivo is None else None),
                                "estado": color, "motivo": motivo, "caja": l.caja})
            presentes = {l.titular for l in self.lugares} | {l.identidad() for l in self.lugares}
            return {
                "iniciado": self.inicio is not None,
                "segundos": int(t - self.inicio) if self.inicio is not None else 0,
                "lugares": sorted(lugares, key=lambda d: d["caja"][0]),
                "ausentes": sorted(self.inscritos() - presentes),
                "alertas": [{"n": a.n, "hora": a.hora, "codigo": a.codigo, "motivo": a.motivo, "esperado": a.esperado,
                             "verificacion": a.verificacion, "nota": a.nota, "caja": a.caja, "origen": a.origen}
                            for a in reversed(self.alertas)],
            }

"""Reglas del examen. Sin cámara ni modelos: recibe rostros y celulares ya detectados y decide.

Los asientos son libres: cada persona vista crea un "lugar" y, al iniciar, se fija quién está en cada uno."""

from __future__ import annotations

import threading
import time
from collections import Counter, deque
from dataclasses import dataclass, field
from typing import Callable

MIN_ROSTRO = 50      # px: por debajo no se acusa a nadie (en simulación reconoce desde 32 px; ajustar en el aula)
REVERIFICAR = 1.5    # s sin volver a identificar a quien ya está confirmado (ahorra CPU)
SIN_ROSTRO = 20.0    # s sin ver la cara antes de marcar ámbar (escribir con la cabeza baja es normal)
OLVIDO = 3.0         # s: antes de iniciar, un lugar vacío desaparece
DUDA = 4.0           # s sin coincidir antes de decir "no registrada" (girar la cabeza no basta)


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
    identificar: Callable[[deque], tuple[str | None, float]]  # (código, parecido); solo si hace falta (es lo caro)
    frontal: bool = True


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
    memoria: deque = field(default_factory=lambda: deque(maxlen=5))  # miradas recientes, para promediar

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


class Examen:
    def __init__(self, inscritos: Callable[[], set[str]]) -> None:
        self.inscritos = inscritos
        self.lugares: list[Lugar] = []
        self.alertas: list[Alerta] = []
        self.inicio: float | None = None
        self.candado = threading.RLock()
        self._siguiente = 1
        self._activas: set[tuple] = set()
        self._telefonos: dict[int | None, list[float]] = {}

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
                confirmado = l.identidad()
                if confirmado and l.votos[-1] == confirmado and t - l.verificado < REVERIFICAR:
                    continue
                codigo, puntaje = c.identificar(l.memoria)
                l.verificado = t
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
                clave = l.n if l else None
                vistas = [v for v in self._telefonos.get(clave, []) if t - v <= 3.0] + [t]
                self._telefonos[clave] = vistas
                if len(vistas) >= 2:
                    self._alertar(t, l, "Celular", (x1, y1, x2 - x1, y2 - y1), reposo=30.0)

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

    def _alertar(self, t, l, motivo, caja, reposo: float | None = None) -> None:
        quien = (l.identidad() or l.titular) if l else None
        clave = (l.n if l else None, motivo, quien)
        if reposo:
            clave += (int((t - self.inicio) // reposo),)
        if clave in self._activas:
            return
        self._activas.add(clave)
        self.alertas.append(Alerta(len(self.alertas) + 1, time.strftime("%H:%M:%S"),
                                   l.n if l else None, quien, motivo, caja))

    # --- salida ---
    def estado(self, t: float) -> dict:
        with self.candado:
            lugares = []
            for l in self.lugares:
                quien = l.identidad()
                celular = self.inicio is not None and any(
                    t - v <= 4.0 for v in self._telefonos.get(l.n, [])[-1:]) and len(self._telefonos.get(l.n, [])) >= 2
                if celular:
                    color, motivo = "rojo", "Celular"
                elif l.motivo:
                    color, motivo = "rojo", l.motivo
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
                "alertas": [{"n": a.n, "hora": a.hora, "codigo": a.codigo, "motivo": a.motivo}
                            for a in reversed(self.alertas)],
            }

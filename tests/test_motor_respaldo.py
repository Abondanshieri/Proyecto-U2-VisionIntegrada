"""Cámara principal que falla: pasa sola a la de respaldo, no reabre ante cada pausa y vuelve cuando la principal regresa."""
import threading
import time

import numpy as np

from visionint.motor_examen import MotorExamen


class Fuente:
    live = True

    def __init__(self, cuadros, pausa=0.0):
        self.cuadros, self.pausa, self.abierta = cuadros, pausa, True

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.abierta = False

    def read(self, timeout=2.0):
        time.sleep(self.pausa)
        if self.cuadros == 0:
            time.sleep(min(timeout, 0.3))
            return False, None
        if self.cuadros > 0:
            self.cuadros -= 1
        return True, np.zeros((4, 4, 3), np.uint8)


def _motor(principal, respaldo, paciencia=0.2, volver=60.0):
    m = object.__new__(MotorExamen)
    m.abrir_fuente, m.abrir_respaldo, m.paciencia, m.volver, m.camara = principal, respaldo, paciencia, volver, "principal"
    m.error, m._frame, m._t_frame = None, None, time.monotonic()
    m.ritmo = {"video": 0.0, "rostros": 0.0, "objetos": 0.0}
    m._vivo = threading.Event(); m._vivo.set()
    return m


def _correr(m, segundos):
    t = threading.Thread(target=m._leer, daemon=True); t.start(); time.sleep(segundos); m._vivo.clear(); t.join(3)


def test_si_la_principal_no_abre_pasa_al_respaldo():
    def principal():
        raise RuntimeError("sin red")
    m = _motor(principal, lambda: Fuente(-1))
    _correr(m, 2.5)
    assert m.camara == "respaldo" and m._frame is not None


def test_sin_respaldo_sigue_reintentando_la_principal():
    intentos = []

    def principal():
        intentos.append(1)
        raise RuntimeError("sin red")
    m = _motor(principal, None)
    _correr(m, 2.0)
    assert m.camara == "principal" and len(intentos) >= 2 and "Sin cámara" in m.error


def test_una_pausa_menor_que_la_paciencia_no_cierra_la_camara():
    f = Fuente(-1, pausa=0.1)
    abiertas = []

    def principal():
        abiertas.append(1)
        return f
    m = _motor(principal, lambda: Fuente(-1), paciencia=1.0)
    _correr(m, 1.5)
    assert len(abiertas) == 1 and m.camara == "principal"


def test_si_la_principal_se_calla_pasa_al_respaldo_y_luego_vuelve():
    estado = {"n": 0}

    def principal():
        estado["n"] += 1
        return Fuente(0) if estado["n"] <= 2 else Fuente(-1)  # callada dos veces, luego sana
    m = _motor(principal, lambda: Fuente(-1), paciencia=0.2, volver=1.0)
    _correr(m, 4.5)
    assert estado["n"] >= 3  # se reintentó la principal después del respaldo
    assert m.camara == "principal" and m._frame is not None

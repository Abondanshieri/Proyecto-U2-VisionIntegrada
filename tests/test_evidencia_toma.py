"""Segunda toma de la evidencia: en el segundo y medio después de la alerta se conserva la imagen más nítida."""
import threading
import time
from types import SimpleNamespace

import cv2
import numpy as np

from visionint.motor_examen import MotorExamen


def _motor(alertas):
    m = object.__new__(MotorExamen)
    m.examen = SimpleNamespace(candado=threading.Lock(), alertas=alertas)
    m.evidencias, m._evi_nitidez, m._evi_hasta = {}, {}, {}
    return m


def _imagen(borrosa: bool):
    r = np.random.default_rng(1)
    im = cv2.cvtColor((r.random((200, 200)) * 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)
    return cv2.GaussianBlur(im, (0, 0), 3) if borrosa else im


A = SimpleNamespace(n=1, caja=(60, 60, 40, 40), origen="fija")


def _nit(jpg):
    return cv2.Laplacian(cv2.cvtColor(cv2.imdecode(np.frombuffer(jpg, np.uint8), 1), cv2.COLOR_BGR2GRAY), cv2.CV_64F).var()


def test_la_primera_toma_se_guarda():
    m = _motor([A])
    m._guardar_evidencias(_imagen(True))
    assert 1 in m.evidencias


def test_una_toma_mas_nitida_dentro_de_la_gracia_reemplaza_a_la_borrosa():
    m = _motor([A])
    m._guardar_evidencias(_imagen(True))
    borrosa = _nit(m.evidencias[1])
    m._guardar_evidencias(_imagen(False))
    assert _nit(m.evidencias[1]) > 3 * borrosa


def test_una_toma_peor_no_reemplaza_a_la_buena():
    m = _motor([A])
    m._guardar_evidencias(_imagen(False))
    buena = m.evidencias[1]
    m._guardar_evidencias(_imagen(True))
    assert m.evidencias[1] == buena


def test_pasada_la_gracia_la_evidencia_ya_no_cambia():
    m = _motor([A])
    m._guardar_evidencias(_imagen(True))
    m._evi_hasta[1] = time.monotonic() - 1.0
    antes = m.evidencias[1]
    m._guardar_evidencias(_imagen(False))
    assert m.evidencias[1] == antes


def test_las_alertas_de_la_ronda_no_se_tocan():
    m = _motor([SimpleNamespace(n=2, caja=(1, 1, 5, 5), origen="ronda")])
    m._guardar_evidencias(_imagen(False))
    assert not m.evidencias

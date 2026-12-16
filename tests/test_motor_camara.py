"""Si la cámara deja de enviar, el panel lo dice en vez de quedarse con el último cuadro."""
import time

import numpy as np

from visionint.motor_examen import MotorExamen


def _motor(frame, hace: float, error=None):
    m = object.__new__(MotorExamen)  # sin cargar modelos
    m.error, m._frame, m._t_frame = error, frame, time.monotonic() - hace
    return m


def test_sin_cuadros_todavia_no_avisa_de_nada():
    assert _motor(None, 100)._aviso_camara() is None


def test_imagen_reciente_no_avisa():
    assert _motor(np.zeros((4, 4, 3), np.uint8), 1.0)._aviso_camara() is None


def test_imagen_vieja_avisa_cuanto_hace():
    aviso = _motor(np.zeros((4, 4, 3), np.uint8), 9.0)._aviso_camara()
    assert aviso and "9 s" in aviso


def test_un_error_de_camara_ya_conocido_se_conserva():
    assert _motor(np.zeros((4, 4, 3), np.uint8), 30.0, error="Sin cámara: x")._aviso_camara() == "Sin cámara: x"

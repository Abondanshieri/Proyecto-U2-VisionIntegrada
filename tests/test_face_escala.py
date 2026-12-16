"""Detectar rostros sobre una copia reducida y devolver las coordenadas de la imagen original."""
import numpy as np

from visionint.face import FaceEngine


class DetectorFalso:
    def __init__(self):
        self.tam = None
        self.visto = None

    def setInputSize(self, tam):
        self.tam = tam

    def detect(self, img):
        self.visto = img.shape[:2]
        fila = np.array([[100, 50, 40, 40, 110, 60, 130, 60, 120, 70, 112, 80, 128, 80, 0.9]], np.float32)
        return 1, fila


def _motor():
    m = object.__new__(FaceEngine)
    m._det = DetectorFalso()
    return m


def test_a_4k_detecta_en_una_copia_de_1920_y_devuelve_coordenadas_de_4k():
    m = _motor()
    filas = m.detect(np.zeros((2160, 3840, 3), np.uint8), ancho_max=1920)
    assert m._det.visto == (1080, 1920) and m._det.tam == (1920, 1080)
    assert np.allclose(filas[0][:4], [200, 100, 80, 80]) and abs(filas[0][14] - 0.9) < 1e-6  # x2 y el puntaje intacto
    assert np.allclose(filas[0][4:6], [220, 120])


def test_si_la_imagen_ya_es_chica_no_se_toca():
    m = _motor()
    filas = m.detect(np.zeros((720, 1280, 3), np.uint8), ancho_max=1920)
    assert m._det.visto == (720, 1280) and np.allclose(filas[0][:4], [100, 50, 40, 40])


def test_sin_limite_se_comporta_como_antes():
    m = _motor()
    filas = m.detect(np.zeros((2160, 3840, 3), np.uint8))
    assert m._det.visto == (2160, 3840) and np.allclose(filas[0][:4], [100, 50, 40, 40])

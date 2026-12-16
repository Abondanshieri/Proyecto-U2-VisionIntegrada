"""Segunda toma: las mejores miradas pesan más, las borrosas casi nada, y una cara chica se amplía antes de reconocer."""
import cv2
import numpy as np

from visionint.face import FaceEngine, NITIDEZ_BUENA, NITIDEZ_MIN, calidad_toma, nitidez_cara
from visionint.memoria import MemoriaRostro


def _textura(seed=0):
    r = np.random.default_rng(seed)
    base = (r.random((120, 120)) * 255).astype(np.uint8)
    return cv2.cvtColor(cv2.GaussianBlur(base, (0, 0), 0.8), cv2.COLOR_GRAY2BGR)


FILA = np.array([10, 10, 100, 100] + [0] * 11, np.float32)


def test_una_toma_borrosa_es_menos_nitida_y_pesa_menos():
    nitida = _textura()
    borrosa = cv2.GaussianBlur(nitida, (0, 0), 3)
    assert nitidez_cara(borrosa, FILA) < 0.3 * nitidez_cara(nitida, FILA)
    assert calidad_toma(nitidez_cara(borrosa, FILA)) < calidad_toma(nitidez_cara(nitida, FILA))


def test_la_calidad_va_de_0_1_a_1():
    assert calidad_toma(0.0) == 0.1 and calidad_toma(NITIDEZ_BUENA * 5) == 1.0
    assert 0.1 < calidad_toma(NITIDEZ_MIN) < 0.3


def test_la_memoria_promedia_las_mejores_tomas_y_no_las_ultimas():
    a, b = np.array([1.0, 0.0], np.float32), np.array([0.0, 1.0], np.float32)
    m = MemoriaRostro(guardar=10, usar=2)
    for _ in range(2):
        m.agregar(a, 1.0)  # dos tomas nítidas de A
    for _ in range(5):
        m.agregar(b, 0.1)  # las últimas cinco, borrosas, de B
    u = m.unitario()
    assert u[0] > 0.95  # gana lo nítido aunque lo último sea borroso


def test_limpiar_vacia_y_el_vector_ya_es_unitario():
    m = MemoriaRostro()
    m.agregar(np.array([3.0, 4.0], np.float32), 1.0)
    assert abs(float(np.linalg.norm(m.unitario())) - 1.0) < 1e-6 and len(m) == 1
    m.clear()
    assert not m and len(m) == 0


def test_la_memoria_no_guarda_infinitas_tomas():
    m = MemoriaRostro(guardar=4)
    for i in range(20):
        m.agregar(np.array([1.0, 0.0], np.float32), 0.5)
    assert len(m) == 4


class ReconocedorFalso:
    def __init__(self):
        self.visto = None

    def alignCrop(self, img, fila):
        self.visto = (img.shape[:2], np.array(fila))
        return np.zeros((112, 112, 3), np.uint8)

    def feature(self, alineada):
        return np.ones((1, 128), np.float32)


def _motor():
    m = object.__new__(FaceEngine)
    m._rec = ReconocedorFalso()
    return m


def test_una_cara_chica_se_amplia_x2_antes_de_alinear_y_sus_puntos_la_siguen():
    m = _motor()
    fila = np.array([100, 80, 40, 40, 110, 90, 130, 90, 120, 100, 112, 110, 128, 110, 0.9], np.float32)
    m.embed_vivo(np.zeros((400, 400, 3), np.uint8), fila)
    (alto, ancho), f2 = m._rec.visto
    assert (alto, ancho) == (2 * 120, 2 * 120)  # recorte de 3 caras de lado, ampliado x2
    assert np.allclose(f2[2:4], [80, 80])  # el ancho y el alto se duplican
    assert np.allclose(f2[4:6], [2 * (110 - 60), 2 * (90 - 40)])  # los puntos se mueven con el recorte


def test_una_cara_grande_no_se_toca():
    m = _motor()
    fila = np.array([100, 80, 90, 90] + [0] * 11, np.float32)
    m.embed_vivo(np.zeros((400, 400, 3), np.uint8), fila)
    assert m._rec.visto[0] == (400, 400) and np.allclose(m._rec.visto[1][:4], [100, 80, 90, 90])

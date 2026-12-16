"""Segunda mirada: aparatos en un recorte ampliado alrededor de cada rostro."""
import numpy as np

from visionint.detector import MAX_RECORTES, NOMBRES_APARATO, BuscadorRecortes, regiones_de_rostros
from visionint.motor_examen import MotorExamen, _iou

FORMA = (1080, 1920)


def test_cada_rostro_lejano_da_una_zona_de_busqueda_con_torso_manos_y_mesa():
    (z,) = regiones_de_rostros([(900, 400, 40, 52)], FORMA)
    x1, y1, x2, y2 = z
    assert x1 < 900 and x2 > 940 and y1 < 400 and y2 > 400 + 52 * 5  # cubre desde arriba de la cabeza hasta la mesa
    assert x2 - x1 == int(900 + 20 + 140) - int(900 + 20 - 140)


def test_quien_esta_muy_cerca_se_salta_porque_la_pasada_completa_ya_lo_ve_bien():
    assert regiones_de_rostros([(800, 100, 400, 520)], FORMA) == []


def test_las_zonas_se_reparten_entre_pasadas_sin_pasarse_del_maximo():
    cajas = [(100 + 150 * i, 400, 50, 65) for i in range(10)]
    a = regiones_de_rostros(cajas, FORMA, 4, 0)
    b = regiones_de_rostros(cajas, FORMA, 4, 4)
    assert len(a) == len(b) == 4 and set(a).isdisjoint(b)
    assert len(regiones_de_rostros(cajas, FORMA)) == MAX_RECORTES
    assert regiones_de_rostros([], FORMA) == []


def test_las_zonas_no_se_salen_de_la_imagen():
    for x1, y1, x2, y2 in regiones_de_rostros([(5, 5, 60, 78), (1880, 900, 30, 40)], FORMA):
        assert 0 <= x1 < x2 <= FORMA[1] and 0 <= y1 < y2 <= FORMA[0]


class Resultado:
    class Cajas:
        def __init__(self, filas):
            self._f = np.array(filas, np.float32).reshape(-1, 6)

        def __len__(self):
            return len(self._f)

        @property
        def xyxy(self): return _T(self._f[:, :4])

        @property
        def conf(self): return _T(self._f[:, 4])

        @property
        def cls(self): return _T(self._f[:, 5])

    def __init__(self, filas):
        self.boxes = Resultado.Cajas(filas)


class _T:
    def __init__(self, a): self.a = a
    def cpu(self): return self
    def numpy(self): return self.a
    def int(self): return self
    def tolist(self): return self.a.astype(int).tolist() if self.a.dtype.kind == "f" and False else self.a.tolist()


class ModeloFalso:
    def __init__(self, por_zona): self.por_zona, self.llamadas = por_zona, []

    def predict(self, recorte, **kw):
        self.llamadas.append((recorte.shape, kw["imgsz"], tuple(kw["classes"])))
        return [Resultado(self.por_zona.pop(0))]


def test_las_cajas_del_recorte_se_devuelven_en_coordenadas_de_la_imagen_completa():
    b = object.__new__(BuscadorRecortes)
    b.clases, b.conf, b.imgsz, b.nombres = [63, 67], 0.25, 640, NOMBRES_APARATO
    b.model = ModeloFalso([[[10, 20, 50, 60, 0.9, 67]], []])
    frame = np.zeros((1080, 1920, 3), np.uint8)
    r = b.buscar(frame, [(500, 300, 900, 700), (0, 0, 200, 200)])
    assert len(r) == 1 and r[0].nombre == "Celular" and r[0].box == (510.0, 320.0, 550.0, 360.0) and abs(r[0].conf - 0.9) < 1e-6
    assert b.model.llamadas[0] == ((400, 400, 3), 640, (63, 67))  # se detecta sobre el recorte, no sobre toda la imagen


def test_un_laptop_se_nombra_como_laptop():
    b = object.__new__(BuscadorRecortes)
    b.clases, b.conf, b.imgsz, b.nombres = [63, 67], 0.25, 640, NOMBRES_APARATO
    b.model = ModeloFalso([[[0, 0, 10, 10, 0.5, 63]]])
    assert b.buscar(np.zeros((300, 300, 3), np.uint8), [(0, 0, 300, 300)])[0].nombre == "Laptop"


def test_el_mismo_aparato_visto_dos_veces_no_se_dibuja_doble():
    assert _iou([100, 100, 50, 50], [105, 105, 50, 50]) > 0.6 and _iou([0, 0, 10, 10], [50, 50, 10, 10]) == 0.0

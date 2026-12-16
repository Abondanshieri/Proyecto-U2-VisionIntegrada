"""Audífonos y tabletas (modelo de Open Images): se buscan solo alrededor de la cabeza, de a pocas, y se avisan con calma."""
import numpy as np

from visionint.detector import BuscadorRecortes, regiones_de_cabezas
from visionint.examen import Cara, Examen

FORMA = (1080, 1920)


class _T:
    def __init__(self, a): self.a = a
    def cpu(self): return self
    def numpy(self): return self.a
    def int(self): return self
    def tolist(self): return self.a.tolist()


class _Resultado:
    def __init__(self, filas):
        f = np.array(filas, np.float32).reshape(-1, 6)
        self.boxes = type("B", (), {"__len__": lambda s: len(f), "xyxy": _T(f[:, :4]), "conf": _T(f[:, 4]), "cls": _T(f[:, 5].astype(int))})()


class ModeloFalso:
    def __init__(self, por_zona): self.por_zona = por_zona

    def predict(self, recorte, **kw): return [_Resultado(self.por_zona.pop(0))]


def test_la_zona_de_la_cabeza_es_mas_chica_que_la_del_cuerpo_y_cubre_los_lados():
    (x1, y1, x2, y2), = regiones_de_cabezas([(900, 400, 80, 104)], FORMA)
    assert x1 == int(940 - 1.8 * 80) and x2 == int(940 + 1.8 * 80)  # los audífonos de diadema quedan a los lados de la cara
    assert y1 < 400 and y2 > 400 + 104 and (y2 - y1) < 6 * 104


def test_una_cara_muy_chica_no_se_intenta():
    assert regiones_de_cabezas([(900, 400, 30, 39)], FORMA) == []


def test_las_cabezas_se_reparten_entre_pasadas():
    cajas = [(100 + 200 * i, 400, 60, 78) for i in range(6)]
    assert set(regiones_de_cabezas(cajas, FORMA, 2, 0)).isdisjoint(regiones_de_cabezas(cajas, FORMA, 2, 2))


def test_el_modelo_de_open_images_pone_nombres_en_espanol():
    b = object.__new__(BuscadorRecortes)
    b.clases, b.conf, b.imgsz, b.nombres = [244, 516], 0.35, 640, {244: "Audífonos", 516: "Tableta"}
    b.model = ModeloFalso([[[10, 10, 40, 40, 0.8, 244], [50, 50, 90, 90, 0.6, 516]]])
    r = b.buscar(np.zeros((400, 400, 3), np.uint8), [(0, 0, 400, 400)])
    assert [a.nombre for a in r] == ["Audífonos", "Tableta"]


def _sentado(ex):
    for k in range(6):
        ex.observar(k * 2.0, [Cara((100, 300, 120, 156), lambda mem: ("111111", 0.7), True, 0.0)])
    ex.iniciar(12.0)


def test_unos_audifonos_puestos_se_avisan_con_dos_vistas_aunque_pasen_unos_segundos():
    ex = Examen(lambda: {"111111"})
    _sentado(ex)
    cabeza = (60, 280, 220, 380)
    ex.aparatos(13.0, "Audífonos", [cabeza], ventana=12.0)
    assert not ex.alertas
    ex.aparatos(19.0, "Audífonos", [cabeza], ventana=12.0)  # 6 s después: con la ventana normal de 3 s no habría alerta
    assert [a.motivo for a in ex.alertas] == ["Audífonos"]
    assert ex.estado(19.5)["lugares"][0]["motivo"] == "Audífonos"


def test_con_la_ventana_normal_dos_vistas_lejanas_no_cuentan():
    ex = Examen(lambda: {"111111"})
    _sentado(ex)
    ex.aparatos(13.0, "Celular", [(60, 280, 220, 380)]); ex.aparatos(19.0, "Celular", [(60, 280, 220, 380)])
    assert not ex.alertas

"""Cada alerta de «otra persona» queda por verificar, con quién debía estar; la ronda la resuelve."""
from visionint.examen import Cara, Examen


def _sentados(ex, t0=0.0):
    for k in range(6):
        ex.observar(t0 + k * 2.0, [Cara((100, 300, 120, 156), lambda mem: ("111111", 0.7)), Cara((400, 300, 120, 156), lambda mem: ("222222", 0.7))])


def _con_cambio():
    ex = Examen(lambda: {"111111", "222222"})
    _sentados(ex)
    ex.iniciar(12.0)
    for k in range(6, 16):  # en el sitio de 111111 aparece alguien que se reconoce como 333333
        ex.observar(12.0 + k, [Cara((100, 300, 120, 156), lambda mem: ("333333", 0.7)), Cara((400, 300, 120, 156), lambda mem: ("222222", 0.7))])
    return ex


def test_un_cambio_de_persona_queda_por_verificar_con_el_titular_esperado():
    ex = _con_cambio()
    a = [x for x in ex.alertas if x.motivo == "Otra persona en este sitio"]
    assert a and a[0].verificacion == "pendiente" and a[0].esperado == "111111"
    assert ex.pendientes() == a


def test_una_alerta_de_celular_no_se_verifica_con_el_rostro():
    ex = Examen(lambda: {"111111"})
    _sentados(ex)
    ex.iniciar(12.0)
    ex.celulares(13.0, [(100, 450, 140, 520)])
    ex.celulares(14.0, [(100, 450, 140, 520)])
    celular = [x for x in ex.alertas if x.motivo == "Celular"]
    assert celular and celular[0].verificacion is None and not ex.pendientes()


def test_resolver_marca_la_alerta_y_sale_de_los_pendientes():
    ex = _con_cambio()
    n = ex.pendientes()[0].n
    a = ex.resolver(n, "confirmada", "No es 111111: es 333333")
    assert a.verificacion == "confirmada" and a.nota.startswith("No es") and not ex.pendientes()
    assert ex.resolver(n, "descartada", "otra vez") is None  # una verificación ya hecha no se pisa


def test_el_estado_expone_la_verificacion_para_la_pizarra():
    ex = _con_cambio()
    n = ex.pendientes()[0].n
    ex.resolver(n, "descartada", "Es 111111: falsa alarma")
    e = ex.estado(40.0)
    x = next(a for a in e["alertas"] if a["n"] == n)
    assert x["verificacion"] == "descartada" and x["esperado"] == "111111" and x["nota"].startswith("Es")

"""Aparatos con nombre (celular, laptop...) y señal de conducta (giros a los lados, movimiento), con verificación manual."""
from visionint.examen import GIROS_ALERTA, Cara, Examen, contar_giros, velocidad_movimiento
from visionint.ronda import Ronda, rutas_ronda  # noqa: F401


def _caras(ex, t, giro=0.0, x=100, ancho=120):
    ex.observar(t, [Cara((x, 300, ancho, ancho * 1.3), lambda mem: ("111111", 0.7), True, giro)])


def _sentado(ex):
    for k in range(6):
        _caras(ex, k * 2.0)
    ex.iniciar(12.0)


# ---------------- aparatos ----------------
def test_un_laptop_cerca_de_alguien_se_avisa_como_laptop_y_el_celular_como_celular():
    ex = Examen(lambda: {"111111"})
    _sentado(ex)
    ex.aparatos(13.0, "Laptop", [(100, 450, 260, 540)])
    ex.aparatos(14.0, "Laptop", [(100, 450, 260, 540)])
    ex.aparatos(14.5, "Celular", [(100, 450, 140, 520)])
    assert [a.motivo for a in ex.alertas] == ["Laptop"]  # el celular se vio una sola vez
    ex.aparatos(15.0, "Celular", [(100, 450, 140, 520)])
    assert sorted(a.motivo for a in ex.alertas) == ["Celular", "Laptop"]


def test_el_estado_muestra_el_aparato_en_el_sitio():
    ex = Examen(lambda: {"111111"})
    _sentado(ex)
    ex.aparatos(13.0, "Laptop", [(100, 450, 260, 540)])
    ex.aparatos(14.0, "Laptop", [(100, 450, 260, 540)])
    l = ex.estado(14.5)["lugares"][0]
    assert (l["estado"], l["motivo"]) == ("rojo", "Laptop")


def test_celulares_sigue_funcionando_como_antes():
    ex = Examen(lambda: {"111111"})
    _sentado(ex)
    ex.celulares(13.0, [(100, 450, 140, 520)]); ex.celulares(14.0, [(100, 450, 140, 520)])
    assert ex.alertas[0].motivo == "Celular" and ex.alertas[0].verificacion is None


# ---------------- conducta ----------------
def test_se_cuentan_los_giros_sostenidos_y_no_el_ruido():
    quieto = [(i * 0.17, 0.02) for i in range(100)]
    assert contar_giros(quieto) == 0
    una_mirada = [(0.0, 0.0), (0.2, 0.4), (0.4, 0.42), (0.6, 0.41), (0.8, 0.05), (1.0, 0.0)]
    assert contar_giros(una_mirada) == 1
    parpadeo = [(0.0, 0.0), (0.2, 0.5), (0.4, 0.0), (0.6, 0.5), (0.8, 0.0)]  # una sola muestra de lado: ruido del detector
    assert contar_giros(parpadeo) == 0
    sin_volver = [(0.0, 0.0)] + [(0.2 * i, 0.4) for i in range(1, 30)]  # mira un lado mucho rato: es UN giro
    assert contar_giros(sin_volver) == 1


def test_el_movimiento_se_mide_en_anchos_de_cara_por_segundo():
    quieto = [(i * 0.17, 0.0, 200 + (i % 2), 300, 100) for i in range(60)]
    assert velocidad_movimiento(quieto) < 0.1
    inquieto = [(i * 0.17, 0.0, 200 + (60 if i % 2 else 0), 300, 100) for i in range(60)]
    assert velocidad_movimiento(inquieto) > 0.6


def _mirar_a_los_lados(ex, veces, t0=13.0):
    t = t0
    for _ in range(veces):
        for g in (0.0, 0.4, 0.4, 0.0):
            _caras(ex, t, g); t += 0.17
    return t


def test_mirar_mucho_a_los_lados_da_una_senal_ambar_por_verificar():
    ex = Examen(lambda: {"111111"})
    _sentado(ex)
    _mirar_a_los_lados(ex, GIROS_ALERTA - 2)
    assert not ex.alertas
    t = _mirar_a_los_lados(ex, 3, t0=20.0)
    a = [x for x in ex.alertas if x.motivo == "Mira a los lados con frecuencia"]
    assert len(a) == 1 and a[0].verificacion == "pendiente" and a[0].esperado == "111111"
    l = ex.estado(t)["lugares"][0]
    assert (l["estado"], l["motivo"]) == ("ambar", "Mira a los lados con frecuencia")  # ámbar: es una señal, no una acusación
    _mirar_a_los_lados(ex, 5, t0=t)
    assert len([x for x in ex.alertas if x.motivo == "Mira a los lados con frecuencia"]) == 1  # no se repite enseguida


def test_sin_examen_iniciado_no_hay_senales():
    ex = Examen(lambda: {"111111"})
    _mirar_a_los_lados(ex, 15, t0=0.0)
    assert not ex.alertas


def test_moverse_de_mas_da_una_senal():
    ex = Examen(lambda: {"111111"})
    _sentado(ex)
    t = 13.0
    for i in range(120):
        _caras(ex, t, 0.0, x=100 + (50 if i % 2 else 0)); t += 0.17
    assert any(a.motivo == "Se mueve mucho" for a in ex.alertas)


def test_las_caras_chicas_no_cuentan_para_la_conducta():
    ex = Examen(lambda: {"111111"})
    _sentado(ex)
    t = 13.0
    for _ in range(15):
        for g in (0.0, 0.4, 0.4, 0.0):
            _caras(ex, t, g, ancho=30); t += 0.17  # menos de MIN_ROSTRO: la posición de la nariz es puro ruido
    assert not ex.alertas


# ---------------- la ronda: revisión manual ----------------
def _ronda_con(pendiente):
    res = []
    r = Ronda(lambda f: ([], []), lambda f, c: None, lambda *a: None, caras=lambda f: [], pendientes=lambda: [pendiente] if not res else [],
              resolver=lambda n, estado, quien, nota, frame, caja: res.append((n, estado, quien, nota)))
    r.iniciar()
    return r, res


CONDUCTA = {"n": 3, "motivo": "Mira a los lados con frecuencia", "esperado": "111111", "zona": "al fondo, al centro", "hora": "10:00:00"}


def test_una_senal_de_conducta_pide_decision_manual_y_no_mide_rostros():
    import cv2, numpy as np
    r, res = _ronda_con(CONDUCTA)
    r.fijar_tarea(3, t=0.0)
    jpg = cv2.imencode(".jpg", np.zeros((120, 160, 3), np.uint8))[1].tobytes()
    assert r.procesar(jpg, t=1.0)["tarea"]["estado"] == "manual" and not res


def test_el_vigilante_la_descarta_o_la_confirma():
    r, res = _ronda_con(CONDUCTA)
    assert r.cerrar_manual(3, "descartada") and res == [(3, "descartada", None, "Revisado de cerca: todo normal")]
    r2, res2 = _ronda_con(CONDUCTA)
    assert r2.cerrar_manual(3, "confirmada") and "confirmada" in res2[0][3]
    r3, _ = _ronda_con(CONDUCTA)
    assert not r3.cerrar_manual(3, "cualquier cosa") and not r3.cerrar_manual(99, "descartada")  # estado inválido o alerta que no existe


def test_una_alerta_de_identidad_no_se_cierra_a_ciegas_desde_el_celular():
    ident = {**CONDUCTA, "motivo": "Otra persona en este sitio"}
    r, res = _ronda_con(ident)
    assert not r.cerrar_manual(3, "descartada") and not res  # esas se resuelven comparando el rostro

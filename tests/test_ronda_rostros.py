"""La ronda también reconoce rostros: anota (tras verlo tres veces) a quien no está inscrito y recuerda a los inscritos."""
import numpy as np

from visionint.examen import Examen
from visionint.ronda import MIN_CARA, MIN_CARA_CONOCIDA, MapaRonda, Ronda


def _jpg_negro():
    import cv2
    return cv2.imencode(".jpg", np.zeros((120, 160, 3), np.uint8))[1].tobytes()


def _ronda(caras, avisos):
    r = Ronda(lambda f: ([], []), lambda f, c: None, lambda *a: None, caras=caras, avisar_persona=lambda t, caja, f: avisos.append(caja))
    r.iniciar()
    return r


def test_una_persona_sin_registrar_se_anota_al_verse_tres_veces():
    m = MapaRonda()
    assert not m.persona(0.0, (0, 0), (0, 0)) and not m.persona(1.0, (0, 0), (0, 0))
    assert m.persona(2.0, (0, 0), (1.0, 2.0))
    assert m.marcas[-1]["tipo"] == "persona" and m.marcas[-1]["codigo"] is None


def test_dos_miradas_lejanas_no_bastan_ni_se_repite_la_misma_zona():
    m = MapaRonda()
    m.persona(0.0, (0, 0), (0, 0)); m.persona(5.0, (0, 0), (0, 0))
    assert not m.persona(10.0, (0, 0), (0, 0)) and not m.marcas
    for t in (20.0, 20.5, 21.0):
        m.persona(t, (0, 0), (0, 0))
    assert len(m.marcas) == 1
    assert not any(m.persona(t, (0, 0), (0, 0)) for t in (22.0, 22.5, 23.0))  # reposo


def test_la_ronda_anota_al_desconocido_y_avisa_una_vez():
    avisos = []
    r = _ronda(lambda f: [{"caja": (10, 10, 60, 60), "codigo": None}], avisos)
    resp = [r.procesar(_jpg_negro(), t=float(i) * 0.5) for i in range(4)]
    assert [x["nuevo"] for x in resp] == [False, False, True, False] and len(avisos) == 1
    assert resp[-1]["rostros"]["conocidos"] == 0 and resp[-1]["rostros"]["sin_registrar"] == 1
    assert resp[-1]["celulares"] == 0  # el desconocido no cuenta como celular


def test_los_inscritos_no_se_acusan_pero_quedan_reconocidos():
    avisos = []
    r = _ronda(lambda f: [{"caja": (10, 10, 60, 60), "codigo": "201234"}], avisos)
    for i in range(5):
        resp = r.procesar(_jpg_negro(), t=float(i))
    assert not avisos and resp["rostros"]["conocidos"] == 1 and resp["rostros"]["sin_registrar"] == 0
    assert [v["codigo"] for v in r.estado()["vistos"]] == ["201234"] and not r.estado()["marcas"]


def test_los_rostros_muy_chicos_se_ignoran():
    avisos = []
    r = _ronda(lambda f: [{"caja": (10, 10, MIN_CARA - 1, MIN_CARA - 1), "codigo": None}], avisos)
    for i in range(6):
        resp = r.procesar(_jpg_negro(), t=float(i))
    assert not avisos and resp["rostros"]["sin_registrar"] == 0 and resp["rostros"]["lejos"] == 1  # se avisa que está lejos


def test_sin_reconocedor_la_ronda_funciona_como_antes():
    r = Ronda(lambda f: ([], []), lambda f, c: None, lambda *a: None)
    r.iniciar()
    resp = r.procesar(_jpg_negro(), t=0.0)
    assert resp["rostros"]["conocidos"] == 0 and resp["celulares"] == 0


def test_el_examen_registra_la_alerta_de_persona_sin_registrar_solo_con_examen_iniciado():
    ex = Examen(lambda: set())
    assert ex.avisar_ronda_persona(1.0, (0, 0, 50, 50)) is None
    ex.iniciar(2.0)
    a = ex.avisar_ronda_persona(3.0, (0, 0, 50, 50), extra=1)
    assert a.motivo == "Persona no registrada (ronda)" and a.codigo is None and a.origen == "ronda"
    assert ex.avisar_ronda_persona(4.0, (0, 0, 50, 50), extra=1) is None  # no se repite enseguida


def test_un_inscrito_chico_se_reconoce_pero_un_desconocido_chico_no_se_acusa():
    avisos = []
    r = _ronda(lambda f: [{"caja": (10, 10, MIN_CARA_CONOCIDA + 2, 40), "codigo": "201234", "claro": True},
                          {"caja": (80, 10, MIN_CARA - 5, 60), "codigo": None, "claro": True}], avisos)
    for i in range(5):
        resp = r.procesar(_jpg_negro(), t=float(i))
    assert resp["rostros"]["conocidos"] == 1 and resp["rostros"]["sin_registrar"] == 0 and resp["rostros"]["lejos"] == 1
    assert not avisos


def test_un_rostro_dudoso_no_se_acusa_aunque_sea_grande():
    avisos = []
    r = _ronda(lambda f: [{"caja": (10, 10, 90, 90), "codigo": None, "claro": False}], avisos)
    for i in range(6):
        resp = r.procesar(_jpg_negro(), t=float(i))
    assert not avisos and resp["rostros"]["sin_registrar"] == 0


def test_la_respuesta_dice_el_rostro_mas_grande_para_guiar_a_quien_recorre():
    r = _ronda(lambda f: [{"caja": (0, 0, 22, 22), "codigo": None, "claro": True}], [])
    assert r.procesar(_jpg_negro(), t=0.0)["rostros"]["mayor"] == 22


def test_la_respuesta_trae_cada_rostro_normalizado_para_dibujarlo_en_el_celular():
    r = _ronda(lambda f: [{"caja": (16, 12, 64, 36), "codigo": "201234", "claro": True},
                          {"caja": (96, 24, 56, 48), "codigo": None, "claro": True},
                          {"caja": (4, 4, 10, 10), "codigo": None, "claro": True}], [])
    resp = r.procesar(_jpg_negro(), t=0.0)  # imagen de 160 x 120
    tipos = {c["tipo"]: c for c in resp["caras"]}
    assert set(tipos) == {"ok", "sin", "lejos"}
    assert tipos["ok"]["codigo"] == "201234" and abs(tipos["ok"]["x"] - 0.1) < 1e-6 and abs(tipos["ok"]["w"] - 0.4) < 1e-6 and abs(tipos["ok"]["h"] - 0.3) < 1e-6
    assert all(0 <= c[k] <= 1 for c in resp["caras"] for k in ("x", "y", "w", "h"))

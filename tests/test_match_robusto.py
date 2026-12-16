"""Una persona que se parece a dos inscritos no recibe el código de ninguno; y no basta un vector con suerte."""
import numpy as np

from visionint.face import Gallery


def _galeria(personas: dict[str, list[list[float]]]) -> Gallery:
    g = Gallery()
    for nombre, vectores in personas.items():
        for v in vectores:
            g.add(nombre, np.array(v, np.float32))
    return g


def test_reconoce_a_quien_se_parece_claramente_a_una_sola_persona():
    g = _galeria({"A": [[1, 0, 0]] * 3, "B": [[0, 1, 0]] * 3})
    assert g.match_robusto(np.array([1, 0.1, 0], np.float32), 0.5) == ("A", g.puntajes(np.array([1, 0.1, 0], np.float32))["A"], False)


def test_si_se_parece_casi_igual_a_dos_personas_es_dudoso_y_no_asigna_codigo():
    g = _galeria({"A": [[1, 0.2, 0]] * 3, "B": [[1, -0.2, 0]] * 3})
    nombre, puntaje, dudoso = g.match_robusto(np.array([1, 0, 0], np.float32), 0.5, margen=0.08)
    assert nombre is None and dudoso and puntaje > 0.9


def test_bajo_el_umbral_no_es_dudoso_es_desconocido():
    g = _galeria({"A": [[1, 0, 0]] * 3})
    assert g.match_robusto(np.array([0, 1, 0], np.float32), 0.5) == (None, 0.0, False)


def test_un_solo_vector_con_suerte_no_alcanza():
    # la persona A tiene 1 vector parecido al rostro y 5 que no: con el máximo pasaba, con la media de los 3 mejores no
    g = _galeria({"A": [[1, 0, 0]] + [[0, 0, 1]] * 5, "B": [[0, 1, 0]] * 3})
    consulta = np.array([1, 0, 0], np.float32)
    assert g.match(consulta, 0.9)[0] == "A"                       # el método viejo (máximo) la aceptaba
    assert g.match_robusto(consulta, 0.9)[0] is None               # el nuevo pide que se parezca a varias de sus tomas


def test_sin_galeria_no_decide_nada():
    assert Gallery().match_robusto(np.array([1, 0, 0], np.float32), 0.3) == (None, 0.0, False)


def test_el_examen_no_vota_ni_acusa_a_un_dudoso():
    from visionint.examen import DUDOSO, Cara, Examen
    ex = Examen(lambda: {"111111"})
    for k in range(12):
        ex.observar(k * 1.0, [Cara((100, 100, 120, 156), lambda mem: (DUDOSO, 0.5), True)])
    ex.iniciar(12.0)
    for k in range(12, 40):
        ex.observar(k * 1.0, [Cara((100, 100, 120, 156), lambda mem: (DUDOSO, 0.5), True)])
    assert not [a for a in ex.alertas if a.motivo == "Persona no registrada"]
    assert all(l.identidad() is None for l in ex.lugares)

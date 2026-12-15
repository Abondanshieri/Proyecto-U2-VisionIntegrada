from visionint.examen import Cara, Examen, de_frente


def cara(x, codigo, ancho=120, y=300, llamadas=None, puntaje=0.6):
    def identificar(memoria):
        if llamadas is not None:
            llamadas.append(codigo)
        return codigo, puntaje
    return Cara((x, y, ancho, int(ancho * 1.3)), identificar)


def pasar(ex, caras_en, t0, n=6, paso=2.0):
    """n observaciones separadas `paso` segundos; devuelve el último instante."""
    t = t0
    for i in range(n):
        t = t0 + i * paso
        ex.observar(t, caras_en())
    return t


def ahora(ex):
    return max(l.visto for l in ex.lugares)


def estados(ex):
    return sorted(((l["codigo"], l["estado"]) for l in ex.estado(ahora(ex))["lugares"]), key=str)


def motivos(ex):
    return [a.motivo for a in ex.alertas]


def iniciado(inscritos=("111111", "222222")):
    ex = Examen(lambda: set(inscritos))
    t = pasar(ex, lambda: [cara(100, "111111"), cara(900, "222222")], 0)
    ex.iniciar(t)
    return ex, t


def test_identidad_requiere_dos_coincidencias():
    ex = Examen(lambda: {"111111"})
    ex.observar(0, [cara(100, "111111")])
    assert ex.estado(0)["lugares"][0]["codigo"] is None
    ex.observar(2, [cara(105, "111111")])
    assert ex.estado(2)["lugares"][0]["codigo"] == "111111"


def test_al_iniciar_los_correctos_quedan_en_verde_y_sin_alertas():
    ex, t = iniciado()
    pasar(ex, lambda: [cara(100, "111111"), cara(900, "222222")], t + 1)
    assert estados(ex) == [("111111", "verde"), ("222222", "verde")] and not ex.alertas


def test_cambio_de_sitio():
    ex, t = iniciado()
    pasar(ex, lambda: [cara(100, "222222"), cara(900, "111111")], t + 2)
    assert motivos(ex) == ["Cambio de sitio", "Cambio de sitio"]


def test_persona_no_registrada_en_un_sitio():
    ex, t = iniciado()
    pasar(ex, lambda: [cara(100, None), cara(900, "222222")], t + 2)
    assert motivos(ex) == ["Persona no registrada"]
    assert ("111111", "rojo") not in estados(ex)


def test_rostro_muy_pequeno_no_acusa_a_nadie():
    ex = Examen(lambda: {"111111"})
    t = pasar(ex, lambda: [cara(100, None, ancho=40)], 0)
    ex.iniciar(t)
    pasar(ex, lambda: [cara(100, None, ancho=40)], t + 2)
    assert not ex.alertas and ex.estado(ahora(ex))["lugares"][0]["estado"] == "ambar"


def test_quien_llega_despues_del_inicio_genera_alerta():
    ex, t = iniciado(("111111", "222222", "333333"))
    pasar(ex, lambda: [cara(100, "111111"), cara(900, "222222"), cara(1600, "333333")], t + 2)
    assert motivos(ex) == ["Llegó después del inicio"]


def test_bajar_la_cabeza_no_es_falta():
    ex, t = iniciado()
    ex.observar(t + 30, [cara(900, "222222")])
    assert ex.estado(t + 30)["lugares"][0]["estado"] == "ambar" and not ex.alertas


def test_celular_necesita_dos_detecciones_y_no_se_repite():
    ex, t = iniciado()
    telefono = [(110, 520, 170, 620)]
    ex.celulares(t + 1, telefono)
    assert not ex.alertas
    for i in range(2, 8):
        ex.celulares(t + i, telefono)
    assert motivos(ex) == ["Celular"] and ex.alertas[0].codigo == "111111"


def test_ausentes_son_los_inscritos_que_no_estan():
    ex, _ = iniciado(("111111", "222222", "444444"))
    assert ex.estado(99)["ausentes"] == ["444444"]


def test_no_vuelve_a_identificar_a_quien_acaba_de_verificar():
    llamadas = []
    ex = Examen(lambda: {"111111"})
    for i in range(20):  # 20 pasadas en 2 segundos
        ex.observar(i * 0.1, [cara(100, "111111", llamadas=llamadas)])
    assert len(llamadas) <= 4


def test_sin_iniciar_no_hay_alertas():
    ex = Examen(lambda: set())
    pasar(ex, lambda: [cara(100, None)], 0)
    ex.celulares(20, [(110, 520, 170, 620)])
    ex.celulares(21, [(110, 520, 170, 620)])
    assert not ex.alertas


def test_inscrito_que_gira_la_cabeza_no_es_acusado():
    ex, t = iniciado()
    for i in range(30):  # 15 s sin coincidir, pero de perfil
        girado = cara(100, None)
        girado.frontal = False
        ex.observar(t + 2 + i * 0.5, [girado, cara(900, "222222")])
    assert not ex.alertas


def test_un_segundo_sin_coincidir_no_basta():
    ex, t = iniciado()
    for i in range(6):
        ex.observar(t + 2 + i * 0.2, [cara(100, None), cara(900, "222222")])
    assert not ex.alertas


def test_el_sitio_que_dejo_no_sigue_en_verde():
    ex, t = iniciado()
    fin = pasar(ex, lambda: [cara(500, "111111", puntaje=0.9), cara(900, "222222")], t + 2)
    viejo = next(l for l in ex.estado(fin)["lugares"] if l["caja"][0] == 100)
    assert viejo["estado"] == "ambar" and viejo["motivo"] == "Dejó este sitio"


def test_celular_no_se_atribuye_a_quien_esta_mas_abajo():
    ex, t = iniciado()
    arriba = [(110, 0, 170, 60)]  # muy por encima de las caras (fila de atrás)
    ex.celulares(t + 1, arriba)
    ex.celulares(t + 2, arriba)
    assert ex.alertas[0].codigo is None


def test_de_frente():
    frente = [0, 0, 100, 130, 30, 50, 70, 50, 50, 75, 35, 100, 65, 100]
    perfil = [0, 0, 100, 130, 30, 50, 70, 50, 75, 75, 35, 100, 65, 100]
    agachado = [0, 0, 100, 130, 30, 50, 70, 50, 50, 95, 35, 100, 65, 100]
    assert de_frente(frente) and not de_frente(perfil) and not de_frente(agachado)


def test_un_parecido_no_le_quita_el_codigo_al_titular():
    ex, t = iniciado()
    pasar(ex, lambda: [cara(100, "111111", puntaje=0.7), cara(900, "222222"),
                       cara(1600, "111111", puntaje=0.38)], t + 0.5, paso=0.5)
    assert not ex.alertas
    ultimo = max(ex.estado(ahora(ex))["lugares"], key=lambda l: l["caja"][0])
    assert ultimo["estado"] == "ambar" and ultimo["codigo"] is None

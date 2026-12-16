import json

import cv2
import numpy as np
from fastapi import FastAPI
from fastapi.testclient import TestClient

from visionint.examen import Cara, Examen
from visionint.ronda import Caminante, LARGO_PASO, MapaRonda, Ronda, clave_de, rutas_ronda


def test_un_celular_necesita_verse_dos_veces_seguidas():
    m = MapaRonda()
    assert not m.celular(0.0, "111111", (1, 2))
    assert m.celular(1.0, "111111", (1, 2))
    assert [x["codigo"] for x in m.marcas] == ["111111"] and m.marcas[0]["x"] == 1


def test_dos_detecciones_lejanas_en_el_tiempo_no_cuentan():
    m = MapaRonda()
    m.celular(0.0, None, (0, 0))
    assert not m.celular(5.0, None, (0, 0)) and not m.marcas


def test_el_mismo_celular_no_se_marca_otra_vez_pero_otro_dueno_si():
    m = MapaRonda()
    m.celular(0, "111111", (0, 0)); m.celular(1, "111111", (0, 0))
    for t in range(2, 10):
        assert not m.celular(t, "111111", (0, 0))
    m.celular(10, "222222", (3, 0))
    assert m.celular(11, "222222", (3, 0)) and len(m.marcas) == 2


def test_el_camino_se_reduce_para_la_pantalla():
    m = MapaRonda()
    for i in range(2000):
        m.punto(i, 0)
    estado = m.estado()
    assert len(estado["camino"]) <= 320 and estado["camino"][-1] == [1999, 0]


def test_alerta_de_ronda_une_el_celular_con_su_dueno_sentado():
    ex = Examen(lambda: {"111111"})
    for k in range(6):
        ex.observar(k * 2.0, [Cara((100, 300, 120, 156), lambda mem: ("111111", 0.7))])
    ex.iniciar(12.0)
    a = ex.avisar_ronda(13.0, "111111", (10, 10, 50, 80))
    assert a.motivo == "Celular visto en la ronda" and a.codigo == "111111" and a.lugar == 1
    assert ex.avisar_ronda(14.0, "111111", (10, 10, 50, 80)) is None  # no se repite enseguida


def test_alerta_de_ronda_sin_examen_iniciado_no_hace_nada():
    assert Examen(lambda: set()).avisar_ronda(1.0, None, (0, 0, 5, 5)) is None


def test_dos_celulares_sin_dueno_conocido_son_dos_alertas():
    ex = Examen(lambda: set())
    ex.iniciar(0.0)
    assert ex.avisar_ronda(1.0, None, (0, 0, 5, 5), extra=1) and ex.avisar_ronda(2.0, None, (0, 0, 5, 5), extra=2)


def escena(dx):
    """Imagen con textura y desplazamiento horizontal: suficiente para que el flujo óptico siga puntos."""
    base = np.random.default_rng(7).integers(0, 255, (480, 900), np.uint8)
    base = cv2.GaussianBlur(base, (0, 0), 2)
    return cv2.cvtColor(base[:, dx:dx + 640].copy(), cv2.COLOR_GRAY2BGR)


def jpg(img):
    return cv2.imencode(".jpg", img)[1].tobytes()


def ronda_falsa(celulares=()):
    avisos = []
    r = Ronda(objetos=lambda frame: ([], list(celulares)), identificar=lambda frame, caja: "111111",
              avisar=lambda t, codigo, caja, frame: avisos.append((codigo, caja)))
    return r, avisos


def test_ronda_sigue_el_movimiento_y_avisa_de_un_celular():
    r, avisos = ronda_falsa([(100, 100, 160, 220)])
    r.iniciar()
    for i in range(6):
        out = r.procesar(jpg(escena(i * 6)), t=i * 0.3)
    assert out["activa"] and r.estado()["cuadros"] == 6 and len(r.estado()["camino"]) >= 2
    assert avisos and avisos[0][0] == "111111"
    assert len(r.estado()["marcas"]) == 1


def test_ronda_sin_iniciar_ignora_los_cuadros():
    r, avisos = ronda_falsa([(1, 1, 2, 2)])
    assert r.procesar(jpg(escena(0)))["activa"] is False and not avisos


def test_ronda_rechaza_basura():
    r, _ = ronda_falsa()
    r.iniciar()
    try:
        r.procesar(b"no es una imagen")
    except ValueError:
        return
    raise AssertionError("debía rechazar datos que no son una imagen")


def cliente():
    r, _ = ronda_falsa()
    app = FastAPI()
    rutas_ronda(app, r, "clave123")
    return TestClient(app), r


def test_las_rutas_exigen_la_clave():
    c, r = cliente()
    assert c.get("/ronda").status_code == 200  # la página no revela nada
    assert c.post("/ronda/api/iniciar").status_code == 403
    assert c.post("/ronda/api/iniciar?k=otra").status_code == 403
    assert c.post("/ronda/api/cuadro?k=otra", content=jpg(escena(0))).status_code == 403
    assert not r.activa
    assert c.post("/ronda/api/iniciar?k=clave123").json()["ok"] and r.activa
    assert c.post("/ronda/api/cuadro?k=clave123", content=jpg(escena(0))).json()["activa"]
    assert c.post("/ronda/api/terminar?k=clave123").json()["ok"] and not r.activa


def test_las_rutas_rechazan_cuadros_enormes_o_invalidos():
    c, r = cliente()
    c.post("/ronda/api/iniciar?k=clave123")
    assert c.post("/ronda/api/cuadro?k=clave123", content=b"x" * 700_000).status_code == 413
    assert c.post("/ronda/api/cuadro?k=clave123", content=b"no es imagen").status_code == 400


def test_websocket_envia_muchos_cuadros_en_una_sola_conexion():
    c, r = cliente()
    c.post("/ronda/api/iniciar?k=clave123")
    with c.websocket_connect("/ronda/ws?k=clave123") as ws:
        for i in range(4):
            ws.send_bytes(jpg(escena(i * 6)))
            assert ws.receive_json()["activa"] is True
        ws.send_bytes(b"no es imagen")
        assert ws.receive_json() == {"error": "cuadro"}
    assert r.estado()["cuadros"] == 4


def test_websocket_rechaza_la_clave_incorrecta():
    import pytest
    from starlette.websockets import WebSocketDisconnect
    c, _ = cliente()
    with pytest.raises(WebSocketDisconnect):
        with c.websocket_connect("/ronda/ws?k=otra") as ws:
            ws.receive_json()


def test_la_clave_se_guarda_y_se_reutiliza(tmp_path):
    ruta = tmp_path / "carpeta" / "ronda.clave"
    primera = clave_de(ruta)
    assert len(primera) >= 6 and clave_de(ruta) == primera
    ruta.unlink()
    assert clave_de(ruta) != primera


def caminar(c, segundos, rumbo, hz=50, paso_hz=1.8, amplitud=1.5, t0=0.0, avanzar=True):
    """Celular en la mano: la aceleración rebota una vez por paso. Devuelve el tiempo final."""
    n = int(segundos * hz)
    for i in range(n):
        t = t0 + i / hz
        c.muestra(t, 9.8 + amplitud * np.sin(2 * np.pi * paso_hz * t), rumbo(t) if callable(rumbo) else rumbo, avanzar)
    return t0 + n / hz


def test_caminando_en_linea_recta_da_metros_razonables():
    c = Caminante()
    caminar(c, 10, 0.0)
    assert 15 <= c.pasos <= 19  # 1,8 pasos/s durante 10 s
    x, z = c.pos
    assert abs(x) < 0.05 and abs(z - c.pasos * LARGO_PASO) < 0.01


def test_un_cuadrado_se_cierra_casi_en_el_punto_de_partida():
    c, t = Caminante(), 0.0
    for rumbo in (0, 90, 180, 270):  # cuatro lados girando a la derecha; el rumbo parte de uno cualquiera (ej. 130°)
        t = caminar(c, 5, 130 + rumbo, t0=t)
    assert c.pasos >= 30 and np.hypot(*c.pos) < 0.2 * c.pasos * LARGO_PASO


def test_el_rumbo_es_relativo_al_primero_y_cruza_360_sin_saltos():
    c = Caminante()
    c.muestra(0.0, 9.8, 350.0)
    for i in range(1, 60):
        c.muestra(i / 50, 9.8, 355.0 if i < 30 else 5.0)  # 350° → 355° → 5°: gira +15° en total
    assert 8 < c.rumbo < 15.5


def test_quieto_con_temblor_de_mano_no_da_pasos():
    c = Caminante()
    rng = np.random.default_rng(0)
    for i in range(500):
        c.muestra(i / 50, 9.8 + rng.normal(0, 0.12), 40.0 + rng.normal(0, 1.0))
    assert c.pasos == 0 and c.pos == (0.0, 0.0)


def test_girar_sobre_el_sitio_no_avanza():
    c = Caminante()
    for i in range(400):
        c.muestra(i / 50, 9.8, i * 0.9)  # gira sin rebote: la visión sola lo contaría como avance
    assert c.pasos == 0 and np.hypot(*c.pos) == 0


def test_si_la_camara_ve_que_no_te_mueves_no_se_cuentan_pasos():
    c = Caminante()
    caminar(c, 5, 0.0, avanzar=False)
    assert c.pasos == 0 and c.pos == (0.0, 0.0)


def test_las_muestras_atrasadas_o_con_saltos_no_rompen_el_filtro():
    c = Caminante()
    t = caminar(c, 3, 0.0)
    t = caminar(c, 3, 0.0, t0=t + 30.0)  # el celular estuvo 30 s sin mandar nada
    assert 8 <= c.pasos <= 13 and np.isfinite(c.pos).all()


def nueva_ronda():
    r = Ronda(lambda f: ([], []), lambda f, caja: None, lambda *a: None)
    r.iniciar()
    return r


def test_ronda_con_sensores_pasa_a_metros_y_descarta_el_garabato_visual():
    r = nueva_ronda()
    lote = [[int(i * 20), 9.8 + 1.5 * np.sin(2 * np.pi * 1.8 * i / 50), 0.0] for i in range(250)]
    r.sensores(lote, t=10.0)
    e = r.estado()
    assert e["modo"] == "pasos" and 7 <= e["pasos"] <= 10 and e["camino"][-1][1] > 4 and abs(e["camino"][-1][0]) < 0.1


def test_ronda_sin_ronda_activa_ignora_los_sensores():
    r = nueva_ronda(); r.terminar()
    r.sensores([[0, 9.8, 0.0], [20, 12.0, 0.0]])
    assert r.estado()["pasos"] == 0


def test_ronda_la_camara_quieta_veta_los_pasos():
    r = nueva_ronda()
    r._movimiento = [(9.0 + i * 0.4, 0.05, 200) for i in range(4)]  # 4 cuadros bien seguidos sin moverse
    lote = [[int(i * 20), 9.8 + 1.5 * np.sin(2 * np.pi * 1.8 * i / 50), 0.0] for i in range(250)]
    r.sensores(lote, t=10.0)
    assert r.estado()["pasos"] == 0


def test_ronda_si_la_camara_no_ve_bien_no_veta():
    r = nueva_ronda()
    r._movimiento = [(9.0 + i * 0.4, 0.05, 5) for i in range(4)]  # pared lisa: pocos puntos, no se puede opinar
    lote = [[int(i * 20), 9.8 + 1.5 * np.sin(2 * np.pi * 1.8 * i / 50), 0.0] for i in range(250)]
    r.sensores(lote, t=10.0)
    assert r.estado()["pasos"] >= 7


def test_el_websocket_acepta_lotes_de_sensores_sin_responder():
    c, r = cliente()
    c.post("/ronda/api/iniciar?k=clave123")
    lote = [[int(i * 20), 9.8 + 1.5 * np.sin(2 * np.pi * 1.8 * i / 50), 0.0] for i in range(120)]
    with c.websocket_connect("/ronda/ws?k=clave123") as ws:
        ws.send_text(json.dumps({"m": lote}))
        ws.send_text("basura")  # no tumba la conexión
        ws.send_bytes(jpg(escena(0)))
        d = ws.receive_json()  # la primera respuesta es la del cuadro, no la de los sensores
    assert d["activa"] is True and d["modo"] == "pasos" and d["pasos"] >= 3 and r.estado()["modo"] == "pasos"


def test_con_sensores_el_recorrido_visual_no_vuelve_a_entrar_aunque_callen():
    r = nueva_ronda()
    r.sensores([[int(i * 20), 9.8 + 1.5 * np.sin(2 * np.pi * 1.8 * i / 50), 0.0] for i in range(100)], t=10.0)
    antes = r.estado()["camino"]
    r.vo = type("V", (), {"update": lambda self, g, exclude_boxes=None: __import__("visionint.vo", fromlist=["VOState"]).VOState(
        position=np.array([99.0, 0.0, -99.0]), updated=True, n_tracked=200)})()
    r.procesar(jpg(escena(0)), t=60.0)  # 50 s después, sin sensores vivos
    assert r.estado()["camino"] == antes


def test_girar_el_celular_cambia_el_tamano_del_cuadro_y_no_tumba_la_ronda():
    r = nueva_ronda()
    ancho = escena(0); alto = cv2.rotate(escena(0), cv2.ROTATE_90_CLOCKWISE)  # vertical <-> horizontal
    for i, img in enumerate([ancho, ancho, alto, alto, ancho]):
        assert r.procesar(jpg(img), t=float(i))["activa"] is True
    assert r.estado()["cuadros"] == 5

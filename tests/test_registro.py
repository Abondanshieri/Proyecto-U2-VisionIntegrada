from visionint.face import plantillas
import base64

import cv2
import numpy as np
from fastapi.testclient import TestClient

from visionint.face import Gallery
from visionint.registro import crear_app, evaluar_rostro


def rostro(x=130, y=200, w=220, h=260, nariz_dx=0.0):
    """Fila de YuNet: caja, ojo der., ojo izq., nariz, comisuras y score."""
    cx, cy = x + w / 2, y + h / 2
    return np.array([x, y, w, h, cx - 50, cy - 40, cx + 50, cy - 40, cx + nariz_dx, cy,
                     cx - 35, cy + 50, cx + 35, cy + 50, 0.99], np.float32)


def nitida():
    return np.random.default_rng(0).integers(60, 220, (640, 480, 3), np.uint8)


def test_ignora_a_quien_esta_fuera_del_ovalo():
    fondo, yo = rostro(x=5, y=40, w=90, h=110), rostro()
    fila, ayuda = evaluar_rostro(nitida(), [fondo, yo])
    assert ayuda is None and fila is yo


def test_acepta_un_rostro_algo_pequeno_o_descentrado():
    assert evaluar_rostro(nitida(), [rostro(x=175, y=260, w=110, h=140)])[1] is None
    assert evaluar_rostro(nitida(), [rostro(x=190, y=250)])[1] is None


def test_mensajes_de_ayuda():
    img = nitida()
    assert evaluar_rostro(img, [])[1] == "No veo tu rostro"
    assert evaluar_rostro(img, [rostro(x=215, y=295, w=60, h=80)])[1] == "Acércate"
    assert evaluar_rostro(img, [rostro(x=5, y=200)])[1] == "Centra tu rostro"
    assert evaluar_rostro(img // 8, [rostro()])[1] == "Busca más luz"


def test_galeria_reemplaza_al_registrar_de_nuevo(tmp_path):
    g = Gallery()
    g.add("Ana", np.array([1, 0], np.float32))
    g.add("Luis", np.array([0, 1], np.float32))
    g.remove("Ana")
    assert g.names == ["Luis"]
    g.save(tmp_path / "g.npz")
    assert Gallery.load(tmp_path / "g.npz").names == ["Luis"]
    assert list(tmp_path.iterdir()) == [tmp_path / "g.npz"]  # no deja temporales


class MotorFalso:
    def __init__(self, filas):
        self.filas = filas

    def detect(self, img):
        return self.filas

    def embed(self, img, fila):
        return np.array([1, 0, 0, 0], np.float32)


def jpg_b64(img):
    return "data:image/jpeg;base64," + base64.b64encode(cv2.imencode(".jpg", img)[1].tobytes()).decode()


def test_registrar_guarda_solo_vectores_y_no_duplica(tmp_path):
    ruta = tmp_path / "gallery.npz"
    cliente = TestClient(crear_app(MotorFalso([rostro()]), ruta))
    foto = jpg_b64(nitida())
    cuerpo = {"codigo": " 201234 ", "acepto": True, "fotos": [foto, foto, foto]}
    for _ in range(2):
        r = cliente.post("/api/registrar", json=cuerpo)
        assert r.status_code == 200 and r.json()["ok"]
    g = Gallery.load(ruta)
    assert set(g.names) == {"201234"} and len(g.names) >= 3
    assert [p.name for p in tmp_path.iterdir()] == ["gallery.npz"]  # ninguna imagen en disco


def test_rechaza_sin_consentimiento_sin_codigo_numerico_o_sin_rostro(tmp_path):
    ruta = tmp_path / "gallery.npz"
    foto = jpg_b64(nitida())
    ok = TestClient(crear_app(MotorFalso([rostro()]), ruta))

    def enviar(cliente, codigo="201234", acepto=True, fotos=(foto,)):
        return cliente.post("/api/registrar", json={"codigo": codigo, "acepto": acepto, "fotos": list(fotos)})

    assert enviar(ok, acepto=False).status_code == 400
    for malo in ("", "Ana", "20 12a", "12345", "1234567"):
        assert enviar(ok, codigo=malo).status_code == 400
    assert enviar(ok, fotos=["basura"]).status_code == 400
    r = enviar(TestClient(crear_app(MotorFalso([]), ruta)))
    assert r.status_code == 400 and not ruta.exists()


def test_validar_devuelve_ayuda(tmp_path):
    c = TestClient(crear_app(MotorFalso([]), tmp_path / "g.npz"))
    r = c.post("/api/validar", json={"foto": jpg_b64(nitida())}).json()
    assert r["ok"] is False and r["ayuda"] == "No veo tu rostro" and r["giro"] is None


def test_pagina_y_qr(tmp_path):
    c = TestClient(crear_app(MotorFalso([]), tmp_path / "g.npz"))
    assert "Registro" in c.get("/").text
    q = c.get("/qr", headers={"host": "abc.ngrok-free.app", "x-forwarded-proto": "https"})
    assert q.status_code == 200 and "https://abc.ngrok-free.app/" in q.text


def test_el_programa_principal_recoge_registros_nuevos(tmp_path):
    ruta = tmp_path / "gallery.npz"
    principal = Gallery.load(ruta)
    assert not principal.reload_if_changed(ruta)
    otra = Gallery()
    otra.add("Ana", np.array([1, 0], np.float32))
    otra.save(ruta)
    assert principal.reload_if_changed(ruta) and principal.names == ["Ana"]
    assert not principal.reload_if_changed(ruta)


def test_total_cuenta_personas_no_fotos(tmp_path):
    c = TestClient(crear_app(MotorFalso([rostro()]), tmp_path / "g.npz"))
    assert c.get("/api/total").json() == {"total": 0}
    foto = jpg_b64(nitida())
    c.post("/api/registrar", json={"codigo": "201234", "acepto": True, "fotos": [foto] * 3})
    assert c.get("/api/total").json() == {"total": 1}


def test_plantillas_agregan_copias_reducidas():
    anchos = []

    class Motor:
        def embed(self, img, fila):
            anchos.append(round(float(fila[2])))
            return np.ones(4, np.float32)

    fila = np.zeros(15, np.float32)
    fila[2] = 200
    assert len(plantillas(Motor(), np.zeros((400, 400, 3), np.uint8), fila)) == 5
    assert anchos == [200, 36, 48, 64, 90] and fila[2] == 200
    fila[2], anchos[:] = 50, []
    plantillas(Motor(), np.zeros((100, 100, 3), np.uint8), fila)
    assert anchos == [50, 36]  # nunca se agranda una cara


def test_qr_abierto_en_localhost_usa_el_enlace_publico(monkeypatch, tmp_path):
    import visionint.panel as panel
    monkeypatch.setattr(panel, "url_registro", lambda: "https://ejemplo.ngrok-free.dev")
    c = TestClient(crear_app(MotorFalso([]), tmp_path / "g.npz"))
    assert "https://ejemplo.ngrok-free.dev/" in c.get("/qr", headers={"host": "127.0.0.1:8000"}).text
    assert "http://192.168.1.5:8000/" in c.get("/qr", headers={"host": "192.168.1.5:8000"}).text



# --- registro más seguro: no se pisa a otros, mejores tomas, cara de frente y nítida ---
class MotorConRostro:
    """Cada llamada a embed devuelve el vector de «la persona que está frente a la cámara» (se cambia con .persona)."""
    def __init__(self, fila):
        self.fila, self.persona, self.llamadas = fila, np.array([1, 0, 0, 0], np.float32), 0

    def detect(self, img):
        return [self.fila]

    def embed(self, img, fila):
        self.llamadas += 1
        return self.persona.copy()


def _registrar(cliente, codigo, n=1):
    foto = jpg_b64(nitida())
    return cliente.post("/api/registrar", json={"codigo": codigo, "acepto": True, "fotos": [foto] * n})


def test_el_mismo_rostro_no_se_inscribe_con_otro_codigo(tmp_path):
    motor = MotorConRostro(rostro())
    c = TestClient(crear_app(motor, tmp_path / "g.npz"))
    assert _registrar(c, "201234").status_code == 200
    r = _registrar(c, "999999")
    assert r.status_code == 409 and "201234" in r.json()["detail"]
    assert set(Gallery.load(tmp_path / "g.npz").names) == {"201234"}  # no quedó el código nuevo


def test_un_codigo_ya_inscrito_con_otro_rostro_no_se_pisa(tmp_path):
    motor = MotorConRostro(rostro())
    c = TestClient(crear_app(motor, tmp_path / "g.npz"))
    assert _registrar(c, "201234").status_code == 200
    motor.persona = np.array([0, 1, 0, 0], np.float32)  # llega otra persona
    r = _registrar(c, "201234")
    assert r.status_code == 409 and "otro rostro" in r.json()["detail"]
    motor.persona = np.array([1, 0, 0, 0], np.float32)  # vuelve la dueña: puede actualizar su registro
    assert _registrar(c, "201234").status_code == 200


def test_otra_persona_con_otro_codigo_si_se_inscribe(tmp_path):
    motor = MotorConRostro(rostro())
    c = TestClient(crear_app(motor, tmp_path / "g.npz"))
    assert _registrar(c, "201234").status_code == 200
    motor.persona = np.array([0, 1, 0, 0], np.float32)
    assert _registrar(c, "205678").status_code == 200
    assert set(Gallery.load(tmp_path / "g.npz").names) == {"201234", "205678"}


def test_de_las_tomas_que_llegan_se_usan_las_tres_mas_nitidas(tmp_path):
    motor = MotorConRostro(rostro())
    c = TestClient(crear_app(motor, tmp_path / "g.npz"))
    nit = nitida()
    borrosa = cv2.GaussianBlur(nit, (0, 0), 1.5)
    fotos = [jpg_b64(borrosa), jpg_b64(nit), jpg_b64(borrosa), jpg_b64(nit), jpg_b64(nit)]
    r = c.post("/api/registrar", json={"codigo": "201234", "acepto": True, "fotos": fotos})
    assert r.status_code == 200
    assert len(Gallery.load(tmp_path / "g.npz").names) == 3 * 5  # 3 tomas x 5 vectores (original + 4 reducidas)


def test_una_cara_de_lado_o_borrosa_recibe_ayuda_y_no_se_registra(tmp_path):
    img = nitida()
    assert evaluar_rostro(img, [rostro(nariz_dx=60)])[1] == "Mira de frente"
    plana = np.full((640, 480, 3), 120, np.uint8)
    assert evaluar_rostro(plana, [rostro()])[1] == "Quédate quieto: sale borrosa"
    c = TestClient(crear_app(MotorConRostro(rostro()), tmp_path / "g.npz"))
    r = c.post("/api/registrar", json={"codigo": "201234", "acepto": True, "fotos": [jpg_b64(plana)]})
    assert r.status_code == 400 and "borrosa" in r.json()["detail"] and not (tmp_path / "g.npz").exists()



# --- tres perspectivas: de frente y a cada lado ---
from visionint.registro import LADO_MIN, giro  # noqa: E402


class MotorSecuencia:
    """detect devuelve una fila distinta en cada llamada (así se simulan varias poses con la misma imagen)."""
    def __init__(self, filas):
        self.filas, self.i = list(filas), 0

    def detect(self, img):
        f = self.filas[self.i % len(self.filas)]
        self.i += 1
        return [f]

    def embed(self, img, fila):
        return np.array([1, 0, 0, 0], np.float32)


def test_el_giro_tiene_signo_segun_el_lado_y_cero_de_frente():
    assert abs(giro(rostro())) < 1e-6
    assert giro(rostro(nariz_dx=25)) > 0.2 and giro(rostro(nariz_dx=-25)) < -0.2


def test_validar_de_lado_pide_girar_y_devuelve_el_giro(tmp_path):
    c = TestClient(crear_app(MotorFalso([rostro(nariz_dx=25)]), tmp_path / "g.npz"))
    r = c.post("/api/validar", json={"foto": jpg_b64(nitida()), "pose": "lado"}).json()
    assert r["ok"] and r["giro"] > LADO_MIN
    muy = TestClient(crear_app(MotorFalso([rostro(nariz_dx=60)]), tmp_path / "h.npz"))
    assert muy.post("/api/validar", json={"foto": jpg_b64(nitida()), "pose": "lado"}).json()["ayuda"] == "No gires tanto"
    assert muy.post("/api/validar", json={"foto": jpg_b64(nitida()), "pose": "frente"}).json()["ayuda"] == "Mira de frente"


def test_el_registro_usa_tres_de_frente_y_dos_por_cada_lado(tmp_path):
    poses = [rostro()] * 5 + [rostro(nariz_dx=25)] * 3 + [rostro(nariz_dx=-25)] * 3  # el orden en que llegan las 11 fotos
    c = TestClient(crear_app(MotorSecuencia(poses), tmp_path / "g.npz"))
    foto = jpg_b64(nitida())
    r = c.post("/api/registrar", json={"codigo": "201234", "acepto": True, "fotos": [foto] * 11})
    assert r.status_code == 200
    assert len(Gallery.load(tmp_path / "g.npz").names) == (3 + 2 + 2) * 5  # 7 tomas x 5 vectores


def test_sin_toma_de_frente_no_se_registra_aunque_haya_de_lado(tmp_path):
    c = TestClient(crear_app(MotorSecuencia([rostro(nariz_dx=25)]), tmp_path / "g.npz"))
    r = c.post("/api/registrar", json={"codigo": "201234", "acepto": True, "fotos": [jpg_b64(nitida())] * 3})
    assert r.status_code == 400 and "de frente" in r.json()["detail"] and not (tmp_path / "g.npz").exists()


def test_si_no_logra_girar_se_registra_solo_con_la_de_frente(tmp_path):
    c = TestClient(crear_app(MotorSecuencia([rostro()]), tmp_path / "g.npz"))
    r = c.post("/api/registrar", json={"codigo": "201234", "acepto": True, "fotos": [jpg_b64(nitida())] * 5})
    assert r.status_code == 200 and len(Gallery.load(tmp_path / "g.npz").names) == 3 * 5

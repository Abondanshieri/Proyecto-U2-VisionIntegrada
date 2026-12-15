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
    assert c.post("/api/validar", json={"foto": jpg_b64(nitida())}).json() == {"ok": False, "ayuda": "No veo tu rostro"}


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

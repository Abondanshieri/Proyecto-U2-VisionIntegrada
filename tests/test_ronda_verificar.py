"""Verificación dirigida: la pizarra marca un cambio de persona y quien recorre va a comprobarlo de cerca."""
import json
import threading
import time

import cv2
import numpy as np
from fastapi import FastAPI
from fastapi.testclient import TestClient

from visionint.examen import Cara, Examen
from visionint.motor_examen import MotorExamen
from visionint.ronda import ESPERA_TAREA, LECTURAS_VEREDICTO, Ronda, rutas_ronda, veredicto


def L(codigo, claro=True):
    return {"codigo": codigo, "claro": claro}


# ---------------- el veredicto ----------------
def test_hace_falta_certeza_antes_de_dar_un_veredicto():
    assert veredicto("Otra persona en este sitio", "111111", [L("111111")] * (LECTURAS_VEREDICTO - 1)) is None
    assert veredicto("Otra persona en este sitio", "111111", [L("111111"), L("222222"), L("111111")]) is None  # no coinciden tres
    assert veredicto("Otra persona en este sitio", "111111", [L("111111", False)] * 5) is None  # lecturas dudosas no cuentan


def test_si_es_quien_debia_estar_es_falsa_alarma():
    e, quien, nota = veredicto("Cambio de sitio", "111111", [L("111111")] * 3)
    assert (e, quien) == ("descartada", "111111") and "falsa alarma" in nota


def test_si_es_otro_inscrito_o_nadie_se_confirma_y_se_dice_quien():
    e, quien, nota = veredicto("Otra persona en este sitio", "111111", [L("222222")] * 3)
    assert (e, quien) == ("confirmada", "222222") and "111111" in nota and "222222" in nota
    e, quien, nota = veredicto("Otra persona en este sitio", "111111", [L(None)] * 3)
    assert (e, quien) == ("confirmada", None) and "nadie inscrito" in nota


def test_persona_no_registrada_se_descarta_si_en_realidad_esta_inscrita():
    assert veredicto("Persona no registrada", None, [L("333333")] * 3)[0] == "descartada"
    assert veredicto("Persona no registrada", None, [L(None)] * 3)[0] == "confirmada"


def test_llego_despues_se_confirma_diciendo_quien_es():
    e, quien, nota = veredicto("Llegó después del inicio", None, [L("444444")] * 3)
    assert e == "confirmada" and quien == "444444" and "444444" in nota


# ---------------- la tarea en la ronda ----------------
def _jpg():
    return cv2.imencode(".jpg", np.zeros((120, 160, 3), np.uint8))[1].tobytes()


PENDIENTE = {"n": 7, "motivo": "Otra persona en este sitio", "esperado": "111111", "zona": "al fondo, a la derecha", "hora": "10:00:00"}


def _ronda(cara, pendientes):
    resueltas = []
    r = Ronda(lambda f: ([], []), lambda f, c: None, lambda *a: None, caras=lambda f: cara(), pendientes=lambda: list(pendientes),
              resolver=lambda n, estado, quien, nota, frame, caja: (resueltas.append((n, estado, quien, nota)), pendientes.clear()))
    r.iniciar()
    return r, resueltas


def test_la_ronda_lista_lo_pendiente_y_sin_tarea_no_decide_nada():
    r, res = _ronda(lambda: [{"caja": (10, 10, 60, 60), "codigo": "111111", "claro": True}], [PENDIENTE])
    resp = r.procesar(_jpg(), t=0.0)
    assert resp["pendientes"] == [PENDIENTE] and resp["tarea"] is None and not res


def test_elegida_la_alerta_mide_y_al_tercer_acierto_da_el_veredicto():
    r, res = _ronda(lambda: [{"caja": (10, 10, 60, 60), "codigo": "111111", "claro": True}], [PENDIENTE])
    r.fijar_tarea(7, t=0.0)
    estados = [r.procesar(_jpg(), t=float(i))["tarea"] for i in range(3)]
    assert [e["estado"] for e in estados] == ["midiendo", "midiendo", "resuelta"] and [e.get("lecturas") for e in estados[:2]] == [1, 2]
    assert estados[2]["veredicto"] == "descartada" and estados[2]["quien"] == "111111"
    assert res == [(7, "descartada", "111111", "Es 111111, quien debía estar: falsa alarma")]
    assert r.tarea is None  # la tarea se suelta sola
    assert r.procesar(_jpg(), t=4.0)["tarea"] is None


def test_un_rostro_distinto_confirma_el_cambio():
    r, res = _ronda(lambda: [{"caja": (10, 10, 60, 60), "codigo": "222222", "claro": True}], [dict(PENDIENTE)])
    r.fijar_tarea(7, t=0.0)
    for i in range(3):
        resp = r.procesar(_jpg(), t=float(i))
    assert resp["tarea"]["veredicto"] == "confirmada" and res[0][1:3] == ("confirmada", "222222")


def test_sin_rostro_busca_y_pasado_el_plazo_dice_que_no_hay_certeza():
    r, res = _ronda(lambda: [], [dict(PENDIENTE)])
    r.fijar_tarea(7, t=0.0)
    assert r.procesar(_jpg(), t=1.0)["tarea"]["estado"] == "buscando"
    assert r.procesar(_jpg(), t=ESPERA_TAREA + 1)["tarea"]["estado"] == "sin_certeza" and not res


def test_un_rostro_chico_o_dudoso_no_decide():
    r, res = _ronda(lambda: [{"caja": (10, 10, 60, 60), "codigo": None, "claro": False}], [dict(PENDIENTE)])
    r.fijar_tarea(7, t=0.0)
    for i in range(6):
        resp = r.procesar(_jpg(), t=float(i))
    assert not res and resp["tarea"]["estado"] == "midiendo" and resp["tarea"]["lecturas"] == 0


def test_si_otro_resolvio_la_alerta_la_tarea_se_cierra():
    pendientes = [dict(PENDIENTE)]
    r, res = _ronda(lambda: [], pendientes)
    r.fijar_tarea(7, t=0.0)
    pendientes.clear()
    assert r.procesar(_jpg(), t=1.0)["tarea"]["estado"] == "cerrada" and r.tarea is None


def test_el_celular_elige_la_alerta_por_el_websocket():
    r, res = _ronda(lambda: [{"caja": (10, 10, 60, 60), "codigo": "111111", "claro": True}], [dict(PENDIENTE)])
    app = FastAPI(); rutas_ronda(app, r, "clave")
    with TestClient(app).websocket_connect("/ronda/ws?k=clave") as ws:
        ws.send_text(json.dumps({"t": 7}))
        for _ in range(3):
            ws.send_bytes(_jpg()); resp = ws.receive_json()
    assert resp["tarea"]["estado"] == "resuelta" and res and res[0][0] == 7
    with TestClient(app).websocket_connect("/ronda/ws?k=clave") as ws:  # un mensaje basura no rompe la conexión
        ws.send_text("{no es json"); ws.send_text(json.dumps({"t": "x"})); ws.send_bytes(_jpg())
        assert ws.receive_json()["activa"] is True


# ---------------- el motor: zona del asiento y evidencia de cerca ----------------
def _motor(frame_shape=(1080, 1920, 3)):
    m = object.__new__(MotorExamen)
    m._frame = np.zeros(frame_shape, np.uint8)
    m.evidencias, m._evi_nitidez, m._evi_hasta = {}, {}, {}
    m.examen = Examen(lambda: {"111111"})
    return m


def test_la_zona_dice_donde_buscar_el_asiento_visto_desde_la_pizarra():
    m = _motor()
    assert m._zona((100, 400, 60, 60)) == "al fondo, a la izquierda"   # rostro chico = lejos de la cámara; x chico = izquierda
    assert m._zona((900, 400, 120, 120)) == "en el medio, al centro"
    assert m._zona((1500, 700, 260, 260)) == "al frente, a la derecha"
    assert _motor()._zona(None) == "" and not object.__new__(MotorExamen).__dict__.get("_frame")


def test_resolver_guarda_el_veredicto_y_la_foto_de_cerca_como_evidencia():
    m = _motor()
    for k in range(6):
        m.examen.observar(k * 2.0, [Cara((100, 300, 120, 156), lambda mem: ("111111", 0.7))])
    m.examen.iniciar(12.0)
    for k in range(6, 16):
        m.examen.observar(12.0 + k, [Cara((100, 300, 120, 156), lambda mem: ("222222", 0.7))])
    n = m.examen.pendientes()[0].n
    close = (np.random.default_rng(0).random((200, 300, 3)) * 255).astype(np.uint8)
    m._resolver_verificacion(n, "confirmada", "222222", "No es 111111: es 222222", close, (100, 50, 80, 80))
    assert m.examen.alertas[0].verificacion == "confirmada" and n in m.evidencias and m.evidencias[n][:2] == b"\xff\xd8"
    assert not m.examen.pendientes()

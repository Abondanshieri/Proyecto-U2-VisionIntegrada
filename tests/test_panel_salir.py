"""Cierre limpio del programa: suelta la cámara y recién después sale."""
import threading

from fastapi.testclient import TestClient

from visionint.panel import crear_panel


class MotorFalso:
    def __init__(self):
        self.paro = threading.Event()

    def parar(self):
        self.paro.set()


def test_salir_para_el_motor_y_despues_sale_el_proceso():
    motor, fin = MotorFalso(), threading.Event()
    cliente = TestClient(crear_panel(motor, salir=fin.set, espera_salida=0.05))
    assert cliente.post("/api/salir").json() == {"ok": True}
    assert motor.paro.is_set()
    assert fin.wait(2.0)


def test_el_proceso_no_sale_antes_de_la_espera():
    motor, fin = MotorFalso(), threading.Event()
    cliente = TestClient(crear_panel(motor, salir=fin.set, espera_salida=0.6))
    cliente.post("/api/salir")
    assert motor.paro.is_set() and not fin.wait(0.2)  # la cámara ya se soltó, el proceso todavía no sale
    assert fin.wait(2.0)

import base64
import json

from visionint.iphone import con_credenciales, decodificar_enlace, direccion_alcanzable, ocultar_clave


def _enlace(url="http://10.19.120.196:8081", user="admin", clave="admin"):
    carga = json.dumps({"url": url.replace("/", "\\/"), "title": "x", "user": user, "password": clave}, indent=1)
    return "ipcamera:///#" + base64.b64encode(carga.encode()).decode()


def test_decodifica_el_enlace_de_la_app_con_las_barras_escapadas():
    d = decodificar_enlace(_enlace())
    assert d == {"url": "http://10.19.120.196:8081", "user": "admin", "password": "admin"}


def test_acepta_solo_el_texto_en_base64_o_una_url():
    b64 = _enlace().split("#")[1]
    assert decodificar_enlace(b64)["url"] == "http://10.19.120.196:8081"
    assert decodificar_enlace("http://u:p@10.0.0.5:8081/video") == {"url": "http://10.0.0.5:8081", "user": "u", "password": "p"}


def test_en_el_hotspot_del_iphone_la_camara_es_la_puerta_de_enlace_aunque_la_app_diga_otra_ip():
    url, motivo = direccion_alcanzable("http://10.19.120.196:8081", "172.20.10.2", "172.20.10.1")
    assert url == "http://172.20.10.1:8081" and "hotspot" in motivo


def test_en_la_misma_red_se_usa_la_direccion_de_la_app():
    url, _ = direccion_alcanzable("http://10.140.215.158:8081", "10.140.215.162", "10.140.215.230")
    assert url == "http://10.140.215.158:8081"


def test_una_direccion_de_otra_red_se_usa_pero_con_advertencia():
    url, motivo = direccion_alcanzable("http://10.19.120.196:8081", "10.140.215.162", "10.140.215.230")
    assert url == "http://10.19.120.196:8081" and motivo.startswith("ADVERTENCIA")


def test_la_clave_no_se_imprime():
    u = con_credenciales("http://172.20.10.1:8081", "admin", "se/creta")
    assert "se%2Fcreta" in u and "se/creta" not in u and "secreta" not in ocultar_clave(u) and "***" in ocultar_clave(u)

"""El iPhone como cámara fija (app IP Camera Lite): decodifica el enlace que muestra la app y elige la dirección que SÍ ve la laptop.

El enlace `ipcamera:///#<base64>` lleva un JSON con url, usuario y clave. La url que muestra la app es la de su red móvil o la del wifi,
y no siempre es la que alcanza la laptop: si la laptop está en el hotspot del propio iPhone (172.20.10.x), el iPhone es la puerta de enlace.
No se prueba el puerto: la app atiende a un solo cliente y se traba con conexiones que no piden video."""

from __future__ import annotations

import base64
import ipaddress
import json
import re
import urllib.parse


def decodificar_enlace(texto: str) -> dict:
    """Devuelve {"url": "http://host:puerto", "user": ..., "password": ...}. Acepta el enlace completo, solo el texto en base64 o una url http."""
    t = texto.strip()
    if t.lower().startswith(("http://", "https://")):
        u = urllib.parse.urlsplit(t)
        return {"url": f"{u.scheme}://{u.hostname}:{u.port or 8081}", "user": u.username or "admin", "password": u.password or "admin"}
    b64 = t.split("#", 1)[1] if "#" in t else t
    datos = json.loads(base64.b64decode(b64 + "=" * (-len(b64) % 4)))
    url = str(datos["url"]).replace("\\/", "/")
    return {"url": url.rstrip("/"), "user": datos.get("user", "admin"), "password": datos.get("password", "admin")}


def direccion_alcanzable(url: str, ip_laptop: str | None, puerta: str | None) -> tuple[str, str]:
    """(url, motivo) con la dirección a usar desde esta laptop."""
    u = urllib.parse.urlsplit(url)
    host, puerto = u.hostname, u.port or 8081
    hotspot = ipaddress.ip_network("172.20.10.0/28")  # red que crea el punto de acceso personal de un iPhone
    if puerta and ipaddress.ip_address(puerta) in hotspot:
        return f"http://{puerta}:{puerto}", "la laptop está en el hotspot del iPhone: el iPhone es la puerta de enlace"
    if ip_laptop and host:
        if ipaddress.ip_address(host) in ipaddress.ip_network(f"{ip_laptop}/24", strict=False):
            return f"http://{host}:{puerto}", "el iPhone está en la misma red que la laptop"
        if ipaddress.ip_address(host) in ipaddress.ip_network(f"{ip_laptop}/16", strict=False):
            return f"http://{host}:{puerto}", "el iPhone está en la misma red amplia que la laptop (si no responde, la red aísla a los equipos)"
    return f"http://{host}:{puerto}", "ADVERTENCIA: la dirección del iPhone no parece estar en la red de la laptop (¿la app muestra la de datos móviles?)"


def con_credenciales(url: str, usuario: str, clave: str, ruta: str = "/video") -> str:
    u = urllib.parse.urlsplit(url)
    return f"http://{urllib.parse.quote(usuario, safe='')}:{urllib.parse.quote(clave, safe='')}@{u.hostname}:{u.port or 8081}{ruta}"


def ocultar_clave(url: str) -> str:
    return re.sub(r"//([^:/@]+):[^@]*@", r"//\1:***@", url)

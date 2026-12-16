"""Mide, con el programa del examen ya corriendo, a qué distancia reconoce de verdad a los inscritos.
Mira el estado del panel durante unos segundos y cuenta, por cada rostro, cuántas veces salió identificado y qué ancho tenía (px).
Uso:  python scripts/medir_reconocimiento.py --etiqueta 3m --segundos 8"""
import argparse
import json
import statistics
import time
import urllib.request

ap = argparse.ArgumentParser()
ap.add_argument("--etiqueta", default="")
ap.add_argument("--segundos", type=float, default=8)
ap.add_argument("--url", default="http://127.0.0.1:8100/api/estado")
a = ap.parse_args()

muestras, t0 = [], time.time()
while time.time() - t0 < a.segundos:
    try:
        e = json.load(urllib.request.urlopen(a.url, timeout=3))
    except Exception as ex:  # noqa: BLE001
        print("el panel no responde:", ex); break
    muestras.append([(l.get("codigo"), l.get("estado"), l.get("motivo"), float(l["caja"][2])) for l in e.get("lugares", [])])
    time.sleep(0.25)
n = len(muestras)
if not n:
    raise SystemExit("sin muestras")
con_rostro = [m for m in muestras if m]
anchos = [max(c[3] for c in m) for m in con_rostro]
ident = [m for m in con_rostro if any(c[0] for c in m)]
codigos = sorted({c[0] for m in ident for c in m if c[0]})
print(f"[{a.etiqueta}] muestras={n}  con rostro={len(con_rostro)} ({100 * len(con_rostro) // n}%)  identificado={len(ident)} ({100 * len(ident) // n}%)  códigos={codigos or 'ninguno'}")
if anchos:
    print(f"   ancho del rostro más grande (px): min {min(anchos):.0f} · mediana {statistics.median(anchos):.0f} · max {max(anchos):.0f}")
    estados = {}
    for m in con_rostro:
        for c in m:
            estados[f"{c[1]}/{c[2]}"] = estados.get(f"{c[1]}/{c[2]}", 0) + 1
    print("   estados vistos:", estados)

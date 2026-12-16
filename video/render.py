"""Dibuja todos los cuadros del video (30 por segundo) con varios navegadores en paralelo. Se puede interrumpir y repetir: salta los que ya existen.
Uso: python render.py [--procesos 3] [--desde 0] [--hasta N]"""
import json, sys, time
from multiprocessing import Process
from pathlib import Path

raiz = Path(__file__).resolve().parent
sys.path.insert(0, str(raiz))
FPS = 30
total = json.loads((raiz / "salida" / "tiempos.json").read_text(encoding="utf-8"))["total"]
N = int(total * FPS)
destino = raiz / "tmp" / "cuadros"


def trabajador(w: int, procesos: int, desde: int, hasta: int):
    from cdp import Navegador
    from servir import servir
    servir(8800 + w)
    n = Navegador(9400 + w, raiz / "tmp" / f"perfil_r{w}", gpu=False)
    n.ir(f"http://127.0.0.1:{8800 + w}/index.html")
    for _ in range(150):
        if n.js("window.listo === true"): break
        time.sleep(0.2)
    else:
        raise SystemExit(f"[{w}] la página no arrancó: {n.js('document.body.innerText')[:200]}")
    hechos, t0 = 0, time.time()
    for i in range(desde + w, hasta, procesos):
        ruta = destino / f"f{i + 1:05d}.jpg"
        if ruta.exists(): continue
        for intento in range(5):  # Chrome a veces no puede capturar un cuadro: se reintenta antes de rendirse
            try:
                n.js(f"render({i / FPS:.5f})"); n.captura(ruta, calidad=93); hechos += 1; break
            except RuntimeError as e:
                print(f"[{w}] cuadro {i + 1}, intento {intento + 1}: {str(e)[:70]}", flush=True); time.sleep(1.0 + intento)
        else:
            print(f"[{w}] cuadro {i + 1}: se salta (se completa en la siguiente vuelta)", flush=True)
        if hechos % 25 == 0: print(f"[{w}] {i + 1}/{N}  {(time.time() - t0) / hechos:.2f} s por cuadro", flush=True)
    n.cerrar()


if __name__ == "__main__":
    a = sys.argv
    procesos = int(a[a.index("--procesos") + 1]) if "--procesos" in a else 3
    desde = int(a[a.index("--desde") + 1]) if "--desde" in a else 0
    hasta = int(a[a.index("--hasta") + 1]) if "--hasta" in a else N
    destino.mkdir(parents=True, exist_ok=True)
    print(f"{hasta - desde} cuadros de {N}, {procesos} procesos", flush=True)
    for vuelta in range(4):  # si un proceso cae, se relanza y solo hace los cuadros que faltan
        ps = [Process(target=trabajador, args=(w, procesos, desde, hasta)) for w in range(procesos)]
        [p.start() for p in ps]; [p.join() for p in ps]
        faltan = [i for i in range(desde, hasta) if not (destino / f"f{i + 1:05d}.jpg").exists()]
        if not faltan: break
        print(f"faltan {len(faltan)} cuadros; vuelta {vuelta + 2}", flush=True); time.sleep(3)
    print("listo:", len(list(destino.glob("f*.jpg"))), "cuadros")

"""Mide cada frase de voz y reparte el tiempo: escribe salida/tiempos.json y salida/voz.wav (voz mezclada con sus pausas)."""
import json, subprocess, sys
from pathlib import Path

raiz = Path(__file__).resolve().parent
salida = raiz / "salida"
INICIO = 0.5  # s de silencio antes de la primera frase


def duracion(wav: Path) -> float:
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(wav)]).decode())


frases = json.loads((raiz / "guion.json").read_text(encoding="utf-8"))["frases"]
t, filas = INICIO, []
for f in frases:
    d = duracion(salida / "voz" / f"{f['id']}.wav")
    filas.append({**f, "inicio": round(t, 3), "fin": round(t + d, 3), "dur": round(d, 3)})
    t += d + f["pausa_despues"]
total = round(filas[-1]["fin"] + 1.8, 3)  # cola final: el logotipo se queda un momento
esc = {}
for f in filas:
    e = esc.setdefault(f["escena"], {"inicio": f["inicio"], "fin": f["fin"]}); e["fin"] = f["fin"]
(salida / "tiempos.json").write_text(json.dumps({"total": total, "frases": filas, "escenas": esc}, ensure_ascii=False, indent=1), encoding="utf-8")
entradas, filtros = [], []
for i, f in enumerate(filas):
    entradas += ["-i", str(salida / "voz" / f"{f['id']}.wav")]
    filtros.append(f"[{i}:a]aresample=44100,adelay={int(f['inicio'] * 1000)}|{int(f['inicio'] * 1000)}[a{i}]")
mezcla = "".join(f"[a{i}]" for i in range(len(filas))) + f"amix=inputs={len(filas)}:normalize=0,apad=whole_dur={total}[v]"
subprocess.run(["ffmpeg", "-y", "-v", "error", *entradas, "-filter_complex", ";".join(filtros + [mezcla]), "-map", "[v]", "-t", str(total), "-ac", "1", str(salida / "voz.wav")], check=True)
print(f"total {total} s")
for f in filas:
    print(f"{f['id']}  {f['inicio']:6.2f} - {f['fin']:6.2f}  ({f['dur']:.2f} s)  {f['texto']}")
print("escenas:", esc)

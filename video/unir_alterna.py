"""Misma imagen y música, otra voz: ajusta cada frase de la voz alterna a la duración de la principal (sin volver a renderizar).
Uso: python unir_alterna.py es-MX-JorgeNeural   ->  salida/veedor-comercial-v4-<voz>.mp4"""
import json, subprocess, sys
from pathlib import Path
raiz = Path(__file__).resolve().parent; s = raiz / "salida"
voz = sys.argv[1]
t = json.loads((s / "tiempos.json").read_text(encoding="utf-8")); total = t["total"]
dur = lambda w: float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(w)]).decode())
entradas, filtros = [], []
for i, f in enumerate(t["frases"]):
    w = s / "voz_alt" / voz / f"{f['id']}.wav"
    razon = min(max(dur(w) / f["dur"], 0.8), 1.25)  # <1: se alarga un poco para ocupar el mismo hueco
    entradas += ["-i", str(w)]
    ms = int(f["inicio"] * 1000)
    filtros.append(f"[{i}:a]atempo={razon:.4f},aresample=44100,adelay={ms}|{ms}[a{i}]")
    print(f"{f['id']}: {dur(w):.2f} s -> {f['dur']:.2f} s (atempo {razon:.3f})")
n = len(t["frases"])
filtros.append("".join(f"[a{i}]" for i in range(n)) + f"amix=inputs={n}:normalize=0,apad=whole_dur={total}[v]")
subprocess.run(["ffmpeg", "-y", "-v", "error", *entradas, "-filter_complex", ";".join(filtros), "-map", "[v]", "-t", str(total), "-ac", "1", str(s / f"voz_{voz}.wav")], check=True)
sal = s / f"veedor-comercial-v4-{voz}.mp4"
subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(s / "veedor-comercial-v4.mp4"), "-i", str(s / f"voz_{voz}.wav"), "-i", str(s / "musica.wav"),
                "-filter_complex", "[1:a][2:a]amix=inputs=2:normalize=0,alimiter=limit=0.95[a]", "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(sal)], check=True)
print(sal)

"""Voz neuronal de Edge (edge-tts) para cada frase de guion.json -> WAV mono 44,1 kHz con volumen parejo.
Usa los servidores de Microsoft (necesita internet; solo se envía el texto de las frases del video).
Uso: python voz_neural.py [--voz es-PE-AlexNeural] [--salida salida/voz] [--rate -3%] [--pitch +0Hz]"""
import argparse, asyncio, json, subprocess, tempfile
from pathlib import Path
import edge_tts

raiz = Path(__file__).resolve().parent
ap = argparse.ArgumentParser()
ap.add_argument("--voz", default="es-PE-AlexNeural")
ap.add_argument("--salida", default=str(raiz / "salida" / "voz"))
ap.add_argument("--rate", default="-3%")
ap.add_argument("--pitch", default="+0Hz")
a = ap.parse_args()
salida = Path(a.salida); salida.mkdir(parents=True, exist_ok=True)
frases = json.loads((raiz / "guion.json").read_text(encoding="utf-8"))["frases"]


async def hablar(f, mp3: Path):
    await edge_tts.Communicate(f["texto"], a.voz, rate=a.rate, pitch=a.pitch).save(str(mp3))


with tempfile.TemporaryDirectory() as tmp:
    for f in frases:
        mp3 = Path(tmp) / f"{f['id']}.mp3"
        asyncio.run(hablar(f, mp3))
        wav = salida / f"{f['id']}.wav"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(mp3), "-af", "silenceremove=start_periods=1:start_silence=0.04:start_threshold=-45dB,areverse,silenceremove=start_periods=1:start_silence=0.12:start_threshold=-45dB,areverse,loudnorm=I=-16:TP=-1.5:LRA=7", "-ar", "44100", "-ac", "1", str(wav)], check=True)
        d = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(wav)]).decode())
        print(f"{f['id']} ok  {d:.2f} s")

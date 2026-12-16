"""Música y efectos sintetizados con numpy (sin derechos): synthwave en La menor, con la voz por encima.
Escribe salida/musica.wav (ya con la bajada automática bajo la voz) usando los tiempos de salida/tiempos.json."""
import json, subprocess, wave
from pathlib import Path
import numpy as np
from scipy import signal

raiz = Path(__file__).resolve().parent
SR = 44100
T = json.loads((raiz / "salida" / "tiempos.json").read_text(encoding="utf-8"))
total = T["total"]; n = int(total * SR); t = np.arange(n) / SR
E, F = T["escenas"], {f["id"]: f for f in T["frases"]}
logo = F["c3"]["inicio"] - 0.1

BPM = 120; paso = 60 / BPM / 4  # semicorchea
midi = lambda m: 440 * 2 ** ((np.asarray(m) - 69) / 12)
prog = [(36, [60, 64, 67]), (31, [55, 59, 62]), (33, [57, 60, 64]), (29, [53, 57, 60])]  # C G Am F: más luminoso: (bajo, acorde)


def notas(frec, ini, dur, tipo="saw", vol=1.0, ataque=0.005, caida=8.0):
    i0, ln = int(ini * SR), int(dur * SR)
    if i0 >= n or ln <= 0: return
    ln = min(ln, n - i0); tt = np.arange(ln) / SR; ph = 2 * np.pi * frec * tt
    if tipo == "saw": w = 2 * ((frec * tt) % 1) - 1
    elif tipo == "pulso": w = np.sign(np.sin(ph) - 0.2)
    else: w = np.sin(ph)
    env = np.minimum(1, tt / ataque) * np.exp(-caida * tt)
    mus[i0:i0 + ln] += w * env * vol


def lp(x, corte): b, a = signal.butter(2, corte / (SR / 2)); return signal.lfilter(b, a, x)

mus = np.zeros(n)
rng = np.random.default_rng(3)
comp = int(round(60 / BPM * 4 * SR))  # un compás = 4 negras
nc = int(total / (60 / BPM * 4)) + 1
for c in range(nc):
    bajo, acorde = prog[c % 4]; t0 = c * 60 / BPM * 4
    for k in range(8):  # bajo en corcheas
        notas(midi(bajo + (12 if k % 4 == 3 else 0)), t0 + k * 2 * paso, 2 * paso * 0.9, "seno", 0.10, 0.01, 4.0)
    arp = [acorde[0], acorde[1], acorde[2], acorde[1] + 12]
    for k in range(16):  # arpegio en semicorcheas
        notas(midi(arp[k % 4] + 12), t0 + k * paso, paso * 0.95, "seno", 0.07 if k % 2 == 0 else 0.0, 0.004, 7.0)
    for k in range(4):  # pad suave
        pass
    for pt in acorde:
        notas(midi(pt), t0, 4 * 60 / BPM * 0.98, "seno", 0.09, 0.4, 0.15)
    for k in range(4):  # bombo
        i0 = int((t0 + k * 4 * paso) * SR)
        if i0 < n:
            ln = min(int(0.22 * SR), n - i0); tt = np.arange(ln) / SR
            mus[i0:i0 + ln] += np.sin(2 * np.pi * (45 * tt + 90 * (1 - np.exp(-tt * 30)) / 30)) * np.exp(-tt * 14) * 0.0
    for k in range(16):  # hi-hat en contratiempo
        if k % 2 == 1:
            i0 = int((t0 + k * paso) * SR)
            if i0 < n:
                ln = min(int(0.05 * SR), n - i0); mus[i0:i0 + ln] += rng.normal(0, 1, ln) * np.exp(-np.arange(ln) / SR * 70) * 0.0
    for k in (1, 3):  # caja suave
        i0 = int((t0 + k * 4 * paso) * SR)
        if i0 < n:
            ln = min(int(0.16 * SR), n - i0); mus[i0:i0 + ln] += rng.normal(0, 1, ln) * np.exp(-np.arange(ln) / SR * 22) * 0.0

mus = lp(mus, 5200)
mus *= np.clip(t / 1.2, 0, 1) * np.clip((total - t) / 1.4, 0, 1)  # entrada y salida suaves


def silbido(centro, dur, vol, sube=True):  # ruido filtrado que barre: el sonido del corte
    i0, ln = int((centro - dur / 2) * SR), int(dur * SR); i0 = max(i0, 0); ln = min(ln, n - i0)
    x = rng.normal(0, 1, ln); tt = np.linspace(0, 1, ln); frec = (300 + 5500 * tt ** 2) if sube else (5800 - 5300 * tt)
    ph = np.cumsum(2 * np.pi * frec / SR); y = x * np.sin(ph * 0.0 + 1) * 0.0 + np.sin(ph) * 0.4 + x * 0.6
    mus[i0:i0 + ln] += lp(y, 6000) * np.sin(np.pi * tt) ** 1.5 * vol


for c in [F[k]["inicio"] - 0.25 for k in ("b1", "b2", "b3", "c1")]: silbido(c, 0.5, 0.05)
i0 = int(logo * SR); ln = min(int(1.6 * SR), n - i0); tt = np.arange(ln) / SR  # golpe grave al aparecer el logotipo
mus[i0:i0 + ln] += np.sin(2 * np.pi * (38 * tt + 120 * (1 - np.exp(-tt * 9)) / 9)) * np.exp(-tt * 3.2) * 0.30 + lp(rng.normal(0, 1, ln), 3500) * np.exp(-tt * 5) * 0.05

# bajar la música mientras habla la voz (compresión por la envolvente de la voz)
with wave.open(str(raiz / "salida" / "voz.wav")) as w:
    voz = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(float) / 32768; vsr = w.getframerate()
voz = np.interp(np.arange(n) / SR, np.arange(len(voz)) / vsr, voz, right=0)
env = lp(np.abs(voz), 6.0); env = np.clip(env / (np.percentile(env, 95) + 1e-9), 0, 1)
mus *= 1 - 0.8 * env
mus = mus / (np.max(np.abs(mus)) + 1e-9) * 0.30
with wave.open(str(raiz / "salida" / "musica.wav"), "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((mus * 32767).astype(np.int16).tobytes())
print(f"musica.wav {total:.1f} s; golpe final en {logo:.2f}")

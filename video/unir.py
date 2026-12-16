"""Une los cuadros, la voz y la música en salida/veedor-comercial-v4.mp4 (1920x1080, 30 fps, H.264 + AAC)."""
import subprocess
from pathlib import Path

raiz = Path(__file__).resolve().parent
s = raiz / "salida"
subprocess.run(["ffmpeg", "-y", "-v", "error", "-framerate", "30", "-i", str(raiz / "tmp" / "cuadros" / "f%05d.jpg"),
                "-i", str(s / "voz.wav"), "-i", str(s / "musica.wav"),
                "-filter_complex", "[1:a][2:a]amix=inputs=2:normalize=0,alimiter=limit=0.95[a]",
                "-map", "0:v", "-map", "[a]", "-c:v", "libx264", "-crf", "27", "-preset", "slow", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(s / "veedor-comercial-v4.mp4")], check=True)
print(s / "veedor-comercial-v4.mp4")

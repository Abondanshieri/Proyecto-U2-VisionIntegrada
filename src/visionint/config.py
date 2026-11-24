"""Configuración central del pipeline. Los valores por defecto están pensados para CPU (sin GPU)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MODELS = ROOT / "models"

PERSON_CLASS = 0  # COCO: 0 = person


@dataclass
class Config:
    # --- captura ---
    source: str = "0"          # índice de cámara, URL (rtsp/http) o ruta de video
    width: int = 640
    height: int = 480

    # --- detección + tracking (Ultralytics) ---
    yolo_model: Path = MODELS / "yolo11n.pt"
    imgsz: int = 320           # 320 ≈ 18 ms en Ryzen 7 7730U; 640 ≈ 36 ms (yolo11n)
    conf: float = 0.35
    tracker: str = "bytetrack.yaml"   # rápido; "botsort.yaml" si la cámara se mueve mucho
    classes: tuple[int, ...] | None = None  # None = todas las clases COCO

    def resolve_yolo(self) -> Path:
        """Prefiere el ONNX exportado a este `imgsz` (≈2× más rápido en CPU que PyTorch: 16 vs 32 ms a 320);
        si no existe, usa el .pt. El ONNX tiene forma fija, por eso el tamaño va en el nombre."""
        onnx = self.yolo_model.with_name(f"{self.yolo_model.stem}-{self.imgsz}.onnx")
        return onnx if onnx.exists() else self.yolo_model

    # --- reconocimiento facial (OpenCV YuNet + SFace) ---
    face_enabled: bool = True
    face_detector: Path = MODELS / "face_detection_yunet_2023mar.onnx"
    face_recognizer: Path = MODELS / "face_recognition_sface_2021dec.onnx"
    face_every: int = 3        # detectar rostros cada N frames (solo si hay personas sin identificar)
    face_retry: int = 15       # reintentar identificar un track "desconocido" tras N frames
    face_threshold: float = 0.363  # umbral coseno recomendado para SFace
    face_score: float = 0.8    # confianza mínima de detección YuNet
    gallery_path: Path = ROOT / "gallery" / "gallery.npz"

    # --- odometría visual ---
    vo_enabled: bool = True
    hfov_deg: float = 60.0     # FOV horizontal supuesto si no hay calibración
    calib_file: Path | None = None   # .npz con "K" (3x3) generado por scripts/calibrate.py
    vo_scale: float = 1.0      # metros por unidad de traslación (monocular: sin escala absoluta)

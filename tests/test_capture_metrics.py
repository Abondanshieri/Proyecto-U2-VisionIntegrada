import time

import cv2
import numpy as np
import pytest

from visionint.capture import VideoSource
from visionint.metrics import StageTimer


def _make_video(path, n=10):
    w = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10, (64, 48))
    for i in range(n):
        w.write(np.full((48, 64, 3), i * 20, np.uint8))
    w.release()


def test_archivo_se_lee_completo_sin_descartar_frames(tmp_path):
    p = tmp_path / "v.avi"
    _make_video(p, 10)
    with VideoSource(str(p)) as src:
        assert not src.live
        frames = []
        while True:
            ok, f = src.read()
            if not ok:
                break
            frames.append(f)
    assert len(frames) == 10


def test_fuente_inexistente_lanza_error(tmp_path):
    with pytest.raises(RuntimeError):
        VideoSource(str(tmp_path / "no_existe.avi"))


def test_timer_mide_etapas_y_fps():
    t = StageTimer(alpha=1.0)
    with t.measure("x"):
        time.sleep(0.02)
    assert t.ms("x") >= 15
    assert t.ms("inexistente") == 0.0
    t.tick(); time.sleep(0.05); t.tick()
    assert 5 < t.fps < 25

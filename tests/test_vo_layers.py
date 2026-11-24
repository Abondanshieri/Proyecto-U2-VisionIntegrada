"""Prueba de extremo a extremo de la VO (LK + matriz esencial + recoverPose) sobre una escena sintética con
capas a distintas profundidades. Una imagen plana desplazada es una homografía 2D (degenerada para la matriz
esencial), por eso hace falta paralaje real: las capas cercanas se desplazan más que las lejanas."""

import cv2
import numpy as np

from visionint.vo import MonocularVO, intrinsics_from_fov

W, H = 640, 480
K = intrinsics_from_fov(W, H, 60.0)
F = K[0, 0]


def _texture(seed, w=W, h=H):
    rng = np.random.default_rng(seed)
    t = (rng.random((h, w)) * 255).astype(np.uint8)
    return cv2.GaussianBlur(t, (0, 0), 1.2)


# (textura, máscara, profundidad): de lejos a cerca
def _layers():
    bg = (_texture(0), np.full((H, W), 255, np.uint8), 10.0)
    specs = [((150, 100, 450, 380), 1, 6.0), ((30, 250, 230, 450), 2, 4.0), ((420, 60, 600, 260), 3, 4.5)]
    out = [bg]
    for (x1, y1, x2, y2), seed, z in specs:
        m = np.zeros((H, W), np.uint8)
        m[y1:y2, x1:x2] = 255
        out.append((_texture(seed), m, z))
    return out


def _render(layers, cam_x):
    img = np.zeros((H, W), np.uint8)
    for tex, mask, z in layers:  # de lejos a cerca: las cercanas tapan a las lejanas
        shift = -F * cam_x / z
        M = np.float32([[1, 0, shift], [0, 1, 0]])
        t = cv2.warpAffine(tex, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        m = cv2.warpAffine(mask, M, (W, H), flags=cv2.INTER_NEAREST)
        img[m > 0] = t[m > 0]
    return img


def test_vo_detecta_traslacion_lateral_con_paralaje_real():
    layers = _layers()
    vo = MonocularVO(K, scale=1.0)
    updated = 0
    for i in range(30):
        s = vo.update(_render(layers, cam_x=0.02 * i))  # la cámara se mueve hacia +x
        updated += s.updated
    p = vo.t_w
    assert updated >= 20                      # la VO debe actualizarse en la mayoría de frames
    assert p[0] > 5                           # avance acumulado hacia +x (unidades relativas)
    assert abs(p[2]) < 0.35 * p[0]            # y sin desvío grande en z
    assert abs(vo.R_w[0, 2]) < 0.1            # sin rotación espuria (yaw ~ 0)

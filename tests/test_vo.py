import numpy as np
import pytest

from visionint.vo import MonocularVO, estimate_relative_pose, integrate_pose, intrinsics_from_fov

K = intrinsics_from_fov(640, 480, 60.0)


def _project(X, R, t):
    """Proyecta puntos 3D (mundo) a una cámara con pose mundo-a-cámara x_c = R·X + t."""
    Xc = (R @ X.T).T + t
    uv = (K @ Xc.T).T
    return (uv[:, :2] / uv[:, 2:3]).astype(np.float32)


@pytest.fixture
def cloud():
    rng = np.random.default_rng(0)
    return np.column_stack([rng.uniform(-3, 3, 200), rng.uniform(-2, 2, 200), rng.uniform(4, 12, 200)])


def test_intrinsics_centro_y_focal():
    assert K[0, 2] == 320 and K[1, 2] == 240
    assert K[0, 0] == pytest.approx(320 / np.tan(np.radians(30)), rel=1e-6)


def test_pose_relativa_avance_hacia_adelante(cloud):
    # La cámara avanza 0.5 en +z: en su marco, los puntos se acercan => t_rel = (0,0,-0.5)
    p0 = _project(cloud, np.eye(3), np.zeros(3))
    p1 = _project(cloud, np.eye(3), np.array([0, 0, -0.5]))
    R, t, n = estimate_relative_pose(p0, p1, K)
    assert n > 100
    assert np.allclose(R, np.eye(3), atol=1e-2)
    assert abs(np.linalg.norm(t) - 1.0) < 1e-3          # t es unitario (sin escala)
    assert t[2] < -0.95                                   # dirección: hacia la escena


def test_integracion_acumula_avance_en_z_positivo(cloud):
    R_w, t_w = np.eye(3), np.zeros(3)
    for k in range(1, 4):
        p0 = _project(cloud, np.eye(3), np.array([0, 0, -0.5 * (k - 1)]))
        p1 = _project(cloud, np.eye(3), np.array([0, 0, -0.5 * k]))
        R, t, _ = estimate_relative_pose(p0, p1, K)
        R_w, t_w = integrate_pose(R_w, t_w, R, t, scale=0.5)
    assert t_w[2] == pytest.approx(1.5, abs=0.05)         # 3 pasos de 0.5 con escala conocida
    assert abs(t_w[0]) < 0.05 and abs(t_w[1]) < 0.05


def test_pocos_puntos_devuelve_none():
    assert estimate_relative_pose(np.zeros((3, 2), np.float32), np.zeros((3, 2), np.float32), K) is None


def test_vo_sin_movimiento_no_actualiza_pose():
    rng = np.random.default_rng(1)
    img = (rng.random((480, 640)) * 255).astype(np.uint8)
    vo = MonocularVO(K)
    vo.update(img)
    s = vo.update(img.copy())
    assert s.updated is False
    assert np.allclose(s.position, 0)


def test_vo_excluye_regiones_en_deteccion():
    rng = np.random.default_rng(2)
    img = (rng.random((480, 640)) * 255).astype(np.uint8)
    vo = MonocularVO(K)
    pts = vo._detect(img, exclude_boxes=[(0, 0, 640, 240)])
    assert len(pts) > 0 and (pts[:, 0, 1] >= 240).all()

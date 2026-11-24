import numpy as np
import pytest

from visionint.detector import Track
from visionint.face import Gallery, IdentityCache, assign_faces_to_tracks


def T(i, box, cls=0):
    return Track(i, box, cls, "person", 0.9)


def test_gallery_coincide_sobre_umbral_y_rechaza_bajo_umbral():
    g = Gallery()
    a = np.array([1, 0, 0, 0], np.float32)
    g.add("ana", a)
    g.add("luis", np.array([0, 1, 0, 0], np.float32))
    name, score = g.match(np.array([0.99, 0.05, 0, 0], np.float32), 0.363)
    assert name == "ana" and score > 0.9
    name, score = g.match(np.array([0, 0, 1, 0], np.float32), 0.363)
    assert name is None and score == pytest.approx(0.0)


def test_gallery_vacia():
    assert Gallery().match(np.ones(4, np.float32), 0.3) == (None, 0.0)


def test_gallery_guardar_y_cargar(tmp_path):
    g = Gallery()
    g.add("ana", np.array([1, 2, 3, 4], np.float32))
    g.save(tmp_path / "g" / "gallery.npz")
    g2 = Gallery.load(tmp_path / "g" / "gallery.npz")
    assert g2.names == ["ana"] and len(g2) == 1
    assert Gallery.load(tmp_path / "no-existe.npz").names == []


def test_asignacion_rostro_a_persona_que_lo_contiene():
    tracks = [T(1, (0, 0, 200, 400)), T(2, (300, 0, 500, 400))]
    out = assign_faces_to_tracks([(350, 40, 40, 40)], tracks)
    assert out == {2: 0}


def test_asignacion_prefiere_caja_mas_ajustada_y_ignora_no_personas():
    tracks = [T(1, (0, 0, 640, 480)), T(2, (100, 50, 300, 450)), T(3, (100, 50, 300, 450), cls=2)]
    out = assign_faces_to_tracks([(150, 80, 40, 40)], tracks)
    assert out == {2: 0}


def test_cache_identidad_reintenta_desconocidos_y_no_reconoce_conocidos():
    c = IdentityCache(retry_frames=15)
    assert c.needs_identification(7, 0)
    c.set(7, None, 0.1, frame_idx=0)
    assert not c.needs_identification(7, 10)
    assert c.needs_identification(7, 15)
    c.set(7, "ana", 0.8, frame_idx=15)
    assert not c.needs_identification(7, 1000)


def test_cache_prune_elimina_tracks_ausentes():
    c = IdentityCache()
    c.set(1, "ana", 0.9, 0)
    c.set(2, None, 0.1, 0)
    c.prune([2])
    assert c.get(1) is None and c.get(2) is not None

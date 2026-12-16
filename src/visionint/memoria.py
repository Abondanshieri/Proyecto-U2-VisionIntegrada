"""Memoria de miradas de un sitio: promedia las MEJORES tomas, no las últimas.

Medido (15/12, cara nítida degradada a propósito): a 32 px la misma persona se parece 0,92 a sí misma, pero con un desenfoque
moderado cae a 0,78 y con uno fuerte a 0,49. Una toma borrosa pesa mucho menos que una nítida, así que se le resta peso."""

from __future__ import annotations

from collections import deque

import numpy as np


class MemoriaRostro:
    def __init__(self, guardar: int = 10, usar: int = 5) -> None:
        self._tomas: deque = deque(maxlen=guardar)  # (vector, calidad)
        self.usar = usar

    def __len__(self) -> int:
        return len(self._tomas)

    def __bool__(self) -> bool:
        return bool(self._tomas)

    def clear(self) -> None:
        self._tomas.clear()

    def agregar(self, vector: np.ndarray, calidad: float) -> None:
        self._tomas.append((np.asarray(vector, np.float32), float(min(max(calidad, 0.05), 1.0))))

    def vector(self) -> np.ndarray:
        """Suma ponderada de las `usar` mejores tomas (la comparación con la galería normaliza)."""
        mejores = sorted(self._tomas, key=lambda t: -t[1])[: self.usar]
        return np.sum([v * q for v, q in mejores], axis=0)

    def unitario(self) -> np.ndarray:
        v = self.vector()
        n = float(np.linalg.norm(v))
        return v / n if n > 0 else v

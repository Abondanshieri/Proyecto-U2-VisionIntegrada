"""Medición de latencia por etapa (media móvil exponencial) y FPS global."""

from __future__ import annotations

import time
from contextlib import contextmanager


class StageTimer:
    def __init__(self, alpha: float = 0.1) -> None:
        self.alpha = alpha
        self._ms: dict[str, float] = {}
        self._last_tick: float | None = None
        self._frame_ms: float | None = None

    @contextmanager
    def measure(self, name: str):
        t0 = time.perf_counter()
        try:
            yield
        finally:
            self._update(name, (time.perf_counter() - t0) * 1000.0)

    def _update(self, name: str, value: float) -> None:
        prev = self._ms.get(name)
        self._ms[name] = value if prev is None else prev + self.alpha * (value - prev)

    def tick(self) -> None:
        """Llamar una vez por frame procesado para estimar FPS de extremo a extremo."""
        now = time.perf_counter()
        if self._last_tick is not None:
            dt = (now - self._last_tick) * 1000.0
            self._frame_ms = dt if self._frame_ms is None else self._frame_ms + self.alpha * (dt - self._frame_ms)
        self._last_tick = now

    def ms(self, name: str) -> float:
        return self._ms.get(name, 0.0)

    @property
    def fps(self) -> float:
        return 0.0 if not self._frame_ms else 1000.0 / self._frame_ms

    def summary(self) -> dict[str, float]:
        return dict(self._ms)

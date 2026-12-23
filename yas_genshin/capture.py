"""Screen capture using mss (GDI BitBlt on Windows).

Captures absolute screen rectangles and returns RGB uint8 numpy arrays (H, W, 3).
"""

from __future__ import annotations

import numpy as np
import mss

from .window_info import Pos, Rect


class Capturer:
    def __init__(self) -> None:
        self._sct = None

    def _grab(self, left: int, top: int, width: int, height: int) -> np.ndarray:
        width = int(width)
        height = int(height)
        if width <= 0 or height <= 0:
            raise ValueError(f"invalid capture rect: {width}x{height}")
        if self._sct is None:
            self._sct = mss.mss()
        shot = self._sct.grab(
            {"left": int(left), "top": int(top), "width": width, "height": height}
        )
        # mss returns BGRA
        bgra = np.frombuffer(shot.bgra, dtype=np.uint8).reshape(shot.height, shot.width, 4)
        return np.ascontiguousarray(bgra[:, :, 2::-1])

    def capture_rect(self, rect: Rect) -> np.ndarray:
        return self._grab(int(rect.left), int(rect.top), int(rect.width), int(rect.height))

    def capture_color(self, x: int, y: int) -> tuple[int, int, int]:
        pixel = self._grab(int(x), int(y), 1, 1)[0, 0]
        return (int(pixel[0]), int(pixel[1]), int(pixel[2]))

    def capture_relative_to(self, rect: Rect, origin: Pos) -> np.ndarray:
        return self._grab(
            int(rect.left + origin.x),
            int(rect.top + origin.y),
            int(rect.width),
            int(rect.height),
        )

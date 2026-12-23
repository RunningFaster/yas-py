"""Mouse control via Win32 (ctypes)."""

from __future__ import annotations


def is_rmb_down() -> bool:
    from . import win32

    return win32.is_rmb_down()


class SystemControl:
    def mouse_move_to(self, x: int, y: int) -> None:
        from . import win32

        win32.mouse_move_to(x, y)

    def mouse_click(self) -> None:
        from . import win32

        win32.mouse_click()

    def mouse_scroll(self, amount: int) -> None:
        """Scroll the wheel. Positive scrolls down."""
        from . import win32

        win32.mouse_scroll(amount)

"""Locate the Genshin Impact window and read its client rect.

Mirrors yas/src/game_info/os/winodws.rs and yas/src/game_info/resolution_family.rs.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

from . import win32
from .window_info import Rect


@dataclass(frozen=True)
class GameInfo:
    window: Rect  # client rect in screen coordinates
    resolution_family: str
    is_cloud: bool
    ui: str = "Desktop"
    platform: str = "Windows"

    @property
    def window_size(self) -> tuple[int, int]:
        return (int(self.window.width), int(self.window.height))


def resolution_family(width: int, height: int) -> str | None:
    if height * 43 == width * 18:
        return "Windows43x18"
    if height * 16 == width * 9:
        return "Windows16x9"
    if height * 8 == width * 5:
        return "Windows8x5"
    if height * 4 == width * 3:
        return "Windows4x3"
    if height * 7 == width * 3:
        return "Windows7x3"
    if abs(height * 8 - width * 5) < 20:
        return "MacOS8x5"
    return None


def find_window(window_names: list[str]) -> tuple[int, str]:
    viable: list[tuple[int, str]] = []
    for hwnd in win32.iter_window_handles():
        title = win32.get_window_title(hwnd)
        if not title:
            continue
        trimmed = title.strip()
        if trimmed in window_names:
            viable.append((hwnd, trimmed))

    if len(viable) == 1:
        return viable[0]
    if not viable:
        raise RuntimeError(f"未找到游戏窗口，请确认{window_names}已经开启")

    print("找到多个符合名称的窗口，请手动选择窗口：")
    for i, (_, title) in enumerate(viable):
        print(f"{i}: {title}")
    raw = input().strip()
    try:
        idx = int(raw)
    except ValueError as exc:
        raise RuntimeError(f"无效的索引: {raw!r}") from exc
    if 0 <= idx < len(viable):
        return viable[idx]
    raise RuntimeError(f"索引{idx}超出范围")


def get_game_info(window_names: list[str]) -> GameInfo:
    win32.set_dpi_awareness()
    hwnd, title = find_window(window_names)
    win32.show_window_and_set_foreground(hwnd)
    time.sleep(1.0)

    left, top, width, height = win32.get_client_rect(hwnd)
    family = resolution_family(width, height)
    if family is None:
        raise RuntimeError(f"Resolution not supported: {width}x{height}")

    return GameInfo(
        window=Rect(left, top, width, height),
        resolution_family=family,
        is_cloud=title.startswith("云"),
        ui="Desktop",
        platform="Windows",
    )

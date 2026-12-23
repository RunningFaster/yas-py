"""Window info repository: layout coordinates loaded from window_info/*.json.

Mirrors yas/src/window_info and the YasWindowInfo derive macro.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

_PACKAGE_DIR = Path(__file__).resolve().parent
WINDOW_INFO_DIR = _PACKAGE_DIR / "window_info"


@dataclass(frozen=True)
class Pos:
    x: float
    y: float

    def __add__(self, other: "Pos | Size") -> "Pos":
        if isinstance(other, Size):
            return Pos(self.x + other.width, self.y + other.height)
        return Pos(self.x + other.x, self.y + other.y)


@dataclass(frozen=True)
class Size:
    width: float
    height: float


@dataclass(frozen=True)
class Rect:
    left: float
    top: float
    width: float
    height: float

    def origin(self) -> Pos:
        return Pos(self.left, self.top)

    def size(self) -> Size:
        return Size(self.width, self.height)

    def translate(self, pos: Pos) -> "Rect":
        return Rect(self.left + pos.x, self.top + pos.y, self.width, self.height)

    def to_int(self) -> "Rect":
        return Rect(int(self.left), int(self.top), int(self.width), int(self.height))


class InvariantInt(int):
    """Integer that is not scaled when the window resolution changes."""


class InvariantFloat(float):
    """Float that is not scaled when the window resolution changes."""


class ScalableFloat(float):
    """Float that is scaled when the window resolution changes."""


def _parse_value(raw: dict[str, Any]):
    if "Rect" in raw:
        r = raw["Rect"]
        return Rect(float(r["left"]), float(r["top"]), float(r["width"]), float(r["height"]))
    if "Pos" in raw:
        p = raw["Pos"]
        return Pos(float(p["x"]), float(p["y"]))
    if "Size" in raw:
        s = raw["Size"]
        return Size(float(s["width"]), float(s["height"]))
    if "InvariantInt" in raw:
        return InvariantInt(int(raw["InvariantInt"]))
    if "InvariantFloat" in raw:
        return InvariantFloat(float(raw["InvariantFloat"]))
    if "Float" in raw:
        return ScalableFloat(float(raw["Float"]))
    raise ValueError(f"unknown window info value: {raw!r}")


def _scale_value(value, factor: float):
    if isinstance(value, Rect):
        return Rect(value.left * factor, value.top * factor, value.width * factor, value.height * factor)
    if isinstance(value, Pos):
        return Pos(value.x * factor, value.y * factor)
    if isinstance(value, Size):
        return Size(value.width * factor, value.height * factor)
    if isinstance(value, ScalableFloat):
        return ScalableFloat(value * factor)
    # InvariantInt / InvariantFloat are not scaled
    return value


@dataclass(frozen=True)
class _Entry:
    size: tuple[int, int]  # (width, height)
    ui: str
    platform: str
    value: Any


class WindowInfoRepository:
    def __init__(self) -> None:
        self._data: dict[str, list[_Entry]] = {}

    def add(self, name: str, size: tuple[int, int], ui: str, platform: str, value) -> None:
        self._data.setdefault(name, []).append(_Entry(size, ui, platform, value))

    def get_auto_scale(
        self,
        name: str,
        window_size: tuple[int, int],
        ui: str,
        platform: str,
    ) -> Optional[Any]:
        entries = self._data.get(name)
        if not entries:
            return None
        for e in entries:
            if e.size == window_size and e.ui == ui and e.platform == platform:
                return e.value
        # same aspect ratio -> scale
        for e in entries:
            w, h = e.size
            if w * window_size[1] == h * window_size[0] and e.ui == ui and e.platform == platform:
                factor = window_size[0] / w
                return _scale_value(e.value, factor)
        return None


def load_window_info_repository(directory: Path | str = WINDOW_INFO_DIR) -> WindowInfoRepository:
    repo = WindowInfoRepository()
    for path in sorted(Path(directory).glob("*.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        res = raw["current_resolution"]
        size = (int(res["width"]), int(res["height"]))
        ui = raw["ui"]
        platform = raw["platform"]
        for name, value in raw["data"].items():
            repo.add(name, size, ui, platform, _parse_value(value))
    return repo


def _get_required(repo: WindowInfoRepository, key: str, window_size, ui, platform):
    value = repo.get_auto_scale(key, window_size, ui, platform)
    if value is None:
        raise RuntimeError(f'cannot find window info key "{key}"')
    return value


@dataclass(frozen=True)
class ArtifactScannerWindowInfo:
    title_rect: Rect
    main_stat_name_rect: Rect
    main_stat_value_rect: Rect
    sub_stat_1: Rect
    sub_stat_2: Rect
    sub_stat_3: Rect
    sub_stat_4: Rect
    level_rect: Rect
    item_equip_rect: Rect
    item_count_rect: Rect
    star_pos: Pos
    panel_rect: Rect
    col: int
    row: int
    item_gap_size: Size
    item_size: Size
    scan_margin_pos: Pos
    lock_pos: Pos

    @classmethod
    def from_repository(
        cls,
        repo: WindowInfoRepository,
        window_size: tuple[int, int],
        ui: str,
        platform: str,
    ) -> "ArtifactScannerWindowInfo":
        def g(key):
            return _get_required(repo, key, window_size, ui, platform)

        return cls(
            title_rect=g("genshin_artifact_title_rect"),
            main_stat_name_rect=g("genshin_artifact_main_stat_name_rect"),
            main_stat_value_rect=g("genshin_artifact_main_stat_value_rect"),
            sub_stat_1=g("genshin_artifact_sub_stat1_rect"),
            sub_stat_2=g("genshin_artifact_sub_stat2_rect"),
            sub_stat_3=g("genshin_artifact_sub_stat3_rect"),
            sub_stat_4=g("genshin_artifact_sub_stat4_rect"),
            level_rect=g("genshin_artifact_level_rect"),
            item_equip_rect=g("genshin_artifact_item_equip_rect"),
            item_count_rect=g("genshin_artifact_item_count_rect"),
            star_pos=g("genshin_artifact_star_pos"),
            panel_rect=g("genshin_repository_panel_rect"),
            col=int(g("genshin_repository_item_col")),
            row=int(g("genshin_repository_item_row")),
            item_gap_size=g("genshin_repository_item_gap_size"),
            item_size=g("genshin_repository_item_size"),
            scan_margin_pos=g("genshin_repository_scan_margin_pos"),
            lock_pos=g("genshin_repository_lock_pos"),
        )


@dataclass(frozen=True)
class RepositoryScanControllerWindowInfo:
    panel_rect: Rect
    flag_pos: Pos
    item_gap_size: Size
    item_size: Size
    scan_margin_pos: Pos
    pool_rect: Rect
    artifact_panel_offset: Size
    item_row: int
    item_col: int

    @classmethod
    def from_repository(
        cls,
        repo: WindowInfoRepository,
        window_size: tuple[int, int],
        ui: str,
        platform: str,
    ) -> "RepositoryScanControllerWindowInfo":
        def g(key):
            return _get_required(repo, key, window_size, ui, platform)

        return cls(
            panel_rect=g("genshin_repository_panel_rect"),
            flag_pos=g("genshin_repository_flag_pos"),
            item_gap_size=g("genshin_repository_item_gap_size"),
            item_size=g("genshin_repository_item_size"),
            scan_margin_pos=g("genshin_repository_scan_margin_pos"),
            pool_rect=g("genshin_repository_pool_rect"),
            artifact_panel_offset=g("genshin_artifact_offset"),
            item_row=int(g("genshin_repository_item_row")),
            item_col=int(g("genshin_repository_item_col")),
        )

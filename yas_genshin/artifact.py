"""Artifact model and OCR-result parsing.

Mirrors yas-genshin/src/artifact/artifact.rs.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Optional

from .data import CHARACTER_NAMES, SET_NAMES_ZH, SLOT_NAMES_ZH, STAT_NAMES_ZH

log = logging.getLogger(__name__)

_PERCENT_OR_COMMA = re.compile(r"[%,]")


@dataclass
class ArtifactStat:
    name: str  # enum variant name, e.g. "CriticalDamage"
    value: float


@dataclass
class GenshinArtifact:
    set_name: str  # enum variant name, e.g. "ArchaicPetra"
    slot: str  # "Flower" | "Feather" | "Sand" | "Goblet" | "Head"
    star: int
    lock: bool
    level: int
    main_stat: ArtifactStat
    sub_stats: list[Optional[ArtifactStat]]  # always length 4
    equip: Optional[str]


def stat_name_from_zh(name: str, is_percentage: bool) -> Optional[str]:
    entry = STAT_NAMES_ZH.get(name)
    if entry is None:
        return None
    pct_variant, flat_variant = entry
    if is_percentage:
        return pct_variant or flat_variant
    return flat_variant


def stat_from_zh_raw(s: str) -> Optional[ArtifactStat]:
    """Parse strings like "生命值+4,123" or "暴击率+10%"."""
    parts = s.split("+")
    if len(parts) != 2:
        return None
    is_percentage = "%" in parts[1]
    stat_name = stat_name_from_zh(parts[0], is_percentage)
    if stat_name is None:
        return None
    num = _PERCENT_OR_COMMA.sub("", parts[1])
    try:
        value = float(num)
    except ValueError:
        log.error("stat `%s` parse error", s)
        return None
    if is_percentage:
        value /= 100.0
    return ArtifactStat(stat_name, value)


def parse_artifact(scan_result) -> Optional[GenshinArtifact]:
    """Convert a GenshinArtifactScanResult into a GenshinArtifact. Returns None if unparseable."""
    set_name = SET_NAMES_ZH.get(scan_result.name)
    slot = SLOT_NAMES_ZH.get(scan_result.name)
    if set_name is None or slot is None:
        return None

    main_stat = stat_from_zh_raw(scan_result.main_stat_name + "+" + scan_result.main_stat_value)
    if main_stat is None:
        return None

    sub_stats = [stat_from_zh_raw(s) for s in scan_result.sub_stat]

    equip = None
    if scan_result.equip.endswith("已装备"):
        equip_name = scan_result.equip[:-3]
        if equip_name in CHARACTER_NAMES:
            equip = equip_name

    return GenshinArtifact(
        set_name=set_name,
        slot=slot,
        star=scan_result.star,
        lock=scan_result.lock,
        level=scan_result.level,
        main_stat=main_stat,
        sub_stats=sub_stats,
        equip=equip,
    )

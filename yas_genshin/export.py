"""Export formats: mona, mingyu-lab, good, csv.

Mirrors yas-genshin/src/export/artifact/{mona_uranai,mingyu_lab,good,csv,exporter}.rs.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .artifact import ArtifactStat, GenshinArtifact
from .data import (
    EQUIP_GOOD,
    SET_GOOD,
    SET_MINGYU,
    SET_MONA,
    SLOT_GOOD,
    SLOT_MINGYU,
    SLOT_MONA,
    STAT_GOOD,
    STAT_MINGYU,
    STAT_MONA,
)

_FLAT_STATS = {"Atk", "ElementalMastery", "Hp", "Def"}
_MINGYU_UNSUPPORTED_SETS = {"Adventurer", "LuckyDog", "TravelingDoctor"}


def _fmt_num(v: float) -> str:
    """Format a float like Rust's f64 Display (no trailing .0)."""
    s = repr(float(v))
    if s.endswith(".0"):
        s = s[:-2]
    return s


# ---------------- Mona (莫娜占卜铺) ----------------

def _mona_stat(stat: ArtifactStat) -> dict:
    return {"name": STAT_MONA[stat.name], "value": stat.value}


def mona_format(artifacts: list[GenshinArtifact]) -> dict:
    def art_json(a: GenshinArtifact) -> dict:
        return {
            "setName": SET_MONA.get(a.set_name, a.set_name),
            "position": SLOT_MONA[a.slot],
            "mainTag": _mona_stat(a.main_stat),
            "normalTags": [_mona_stat(s) for s in a.sub_stats if s is not None],
            "omit": False,
            "level": a.level,
            "star": a.star,
            "equip": a.equip,
        }

    grouped = {"flower": [], "feather": [], "sand": [], "cup": [], "head": []}
    for a in artifacts:
        grouped[SLOT_MONA[a.slot]].append(art_json(a))
    return {
        "version": "1",
        "flower": grouped["flower"],
        "feather": grouped["feather"],
        "sand": grouped["sand"],
        "cup": grouped["cup"],
        "head": grouped["head"],
    }


# ---------------- GOOD ----------------

def _good_value(stat: ArtifactStat) -> float:
    if stat.name in _FLAT_STATS:
        return stat.value
    return stat.value * 100.0


def good_format(artifacts: list[GenshinArtifact]) -> dict:
    def art_json(a: GenshinArtifact) -> dict:
        return {
            "setKey": SET_GOOD[a.set_name],
            "slotKey": SLOT_GOOD[a.slot],
            "level": a.level,
            "rarity": a.star,
            "mainStatKey": STAT_GOOD[a.main_stat.name],
            "location": EQUIP_GOOD.get(a.equip or "", ""),
            "lock": a.lock,
            "substats": [
                {"key": STAT_GOOD[s.name], "value": _good_value(s)}
                for s in a.sub_stats
                if s is not None
            ],
        }

    return {
        "format": "GOOD",
        "version": 1,
        "source": "yas",
        "artifacts": [art_json(a) for a in artifacts],
    }


# ---------------- MingyuLab (原魔计算器) ----------------

def mingyu_lab_format(artifacts: list[GenshinArtifact]) -> list[dict]:
    def art_json(a: GenshinArtifact) -> dict:
        d: dict = {
            "asKey": SET_MINGYU[a.set_name],
            "rarity": a.star,
            "slot": SLOT_MINGYU[a.slot],
            "level": a.level,
            "mainStat": STAT_MINGYU[a.main_stat.name],
        }
        for i, s in enumerate(a.sub_stats, start=1):
            if s is None:
                d[f"subStat{i}Type"] = "flatATK"
                d[f"subStat{i}Value"] = 0.0
            else:
                d[f"subStat{i}Type"] = STAT_MINGYU[s.name]
                d[f"subStat{i}Value"] = _good_value(s)
        return d

    return [
        art_json(a)
        for a in artifacts
        if a.set_name not in _MINGYU_UNSUPPORTED_SETS
    ]


# ---------------- CSV ----------------

_CSV_HEADER = (
    "套装,部位,星级,等级,主词条名,主词条值,"
    "副词条名1,副词条值1,副词条名2,副词条值2,副词条名3,副词条值3,副词条名4,副词条值4,装备"
)


def csv_format(artifacts: list[GenshinArtifact]) -> str:
    lines = [_CSV_HEADER]
    for a in artifacts:
        parts = [
            a.set_name,
            a.slot,
            str(a.star),
            str(a.level),
            a.main_stat.name,
            _fmt_num(a.main_stat.value),
        ]
        for s in a.sub_stats:
            if s is None:
                parts.extend(["", ""])
            else:
                parts.extend([s.name, _fmt_num(s.value)])
        parts.append(a.equip or "")
        lines.append(",".join(parts))
    return "\n".join(lines) + "\n"


# ---------------- dispatcher ----------------

@dataclass
class ExportAsset:
    name: str
    description: str
    path: Path
    contents: str


def build_assets(
    artifacts: list[GenshinArtifact], fmt: str, output_dir: str | Path
) -> list[ExportAsset]:
    out_dir = Path(output_dir)
    assets: list[ExportAsset] = []

    def add_json(name: str, desc: str, filename: str, value) -> None:
        contents = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        assets.append(ExportAsset(name, desc, out_dir / filename, contents))

    def add_csv() -> None:
        assets.append(
            ExportAsset("csv", "CSV格式圣遗物", out_dir / "artifacts.csv", csv_format(artifacts))
        )

    fmt = fmt.lower()
    if fmt == "mona":
        add_json("artifacts", "莫娜圣遗物格式", "mona.json", mona_format(artifacts))
    elif fmt in ("mingyu-lab", "mingyulab"):
        add_json("artifacts", "原魔计算器圣遗物格式", "mingyulab.json", mingyu_lab_format(artifacts))
    elif fmt == "good":
        add_json("artifacts", "GOOD圣遗物格式", "good.json", good_format(artifacts))
    elif fmt == "csv":
        add_csv()
    elif fmt == "all":
        add_json("mona", "莫娜圣遗物格式", "mona.json", mona_format(artifacts))
        add_json("mingyulab", "原魔计算器圣遗物格式", "mingyulab.json", mingyu_lab_format(artifacts))
        add_json("GOOD", "GOOD圣遗物格式", "good.json", good_format(artifacts))
        add_csv()
    else:
        raise ValueError(f"unknown export format: {fmt}")

    return assets


def save_assets(assets: list[ExportAsset]) -> list[ExportAsset]:
    saved: list[ExportAsset] = []
    for asset in assets:
        os.makedirs(asset.path.parent, exist_ok=True)
        try:
            asset.path.write_text(asset.contents, encoding="utf-8")
            saved.append(asset)
        except OSError as exc:
            print(f"无法写入文件 {asset.path}: {exc}")
    return saved

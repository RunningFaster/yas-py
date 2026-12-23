"""Command line entry point for the Python Genshin artifact scanner."""

from __future__ import annotations

import argparse
import logging
import sys

from .artifact import parse_artifact
from .export import build_assets, save_assets
from .ocr import load_ocr_model
from .scanner import GenshinArtifactScanner, ScannerConfig, ScannerLogicConfig
from .window_info import load_window_info_repository

log = logging.getLogger("yas_genshin")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="yas_genshin",
        description="原神圣遗物扫描导出器 (Yas Python 版，仅支持 Windows)",
    )
    p.add_argument(
        "-f",
        "--format",
        default="mona",
        choices=["mona", "mingyu-lab", "good", "csv", "all"],
        help="输出格式 (默认 mona)",
    )
    p.add_argument("-o", "--output-dir", default=".", help="输出目录 (默认当前目录)")
    p.add_argument("--min-star", type=int, default=4, help="最小星级 (默认 4)")
    p.add_argument("--min-level", type=int, default=0, help="最小等级 (默认 0)")
    p.add_argument("--ignore-dup", action="store_true", help="忽略重复物品")
    p.add_argument("--verbose", action="store_true", help="显示详细信息")
    p.add_argument("--number", type=int, default=-1, help="指定圣遗物数量")
    p.add_argument("--max-row", type=int, default=-1, help="最大扫描行数")
    p.add_argument(
        "--scroll-delay",
        type=int,
        default=80,
        help="翻页时滚轮停顿时间（ms）（翻页不正确可以考虑加大该选项）",
    )
    p.add_argument(
        "--max-wait-switch-item",
        type=int,
        default=800,
        help="切换物品最大等待时间（ms）",
    )
    p.add_argument(
        "--cloud-wait-switch-item",
        type=int,
        default=300,
        help="云游戏切换物品等待时间（ms）",
    )
    p.add_argument("--model", default=None, help="model_training.onnx 路径（默认自动查找）")
    return p


def run(args: argparse.Namespace) -> None:
    # Imported lazily so that non-Windows machines can still import the pure logic.
    from . import win32
    from .game_info import get_game_info

    repo = load_window_info_repository()
    game_info = get_game_info(["原神", "Genshin Impact", "云·原神"])

    log.info("window: %s", game_info.window)
    log.info("ui: %s", game_info.ui)
    log.info("cloud: %s", game_info.is_cloud)
    log.info("resolution family: %s", game_info.resolution_family)

    if not win32.is_admin():
        raise RuntimeError("请使用管理员运行")

    model = load_ocr_model(args.model)
    scanner = GenshinArtifactScanner(
        repo,
        ScannerConfig(
            min_star=args.min_star,
            min_level=args.min_level,
            ignore_dup=args.ignore_dup,
            verbose=args.verbose,
            number=args.number,
        ),
        ScannerLogicConfig(
            max_row=args.max_row,
            scroll_delay=args.scroll_delay,
            max_wait_switch_item=args.max_wait_switch_item,
            cloud_wait_switch_item=args.cloud_wait_switch_item,
        ),
        game_info,
        model,
    )

    results = scanner.scan()
    artifacts = []
    for r in results:
        artifact = parse_artifact(r)
        if artifact is not None:
            artifacts.append(artifact)

    assets = build_assets(artifacts, args.format, args.output_dir)
    saved = save_assets(assets)

    log.info("保存结果：")
    for a in saved:
        log.info(
            "%s  %s  %s  %d bytes",
            a.name,
            a.description,
            a.path,
            len(a.contents.encode("utf-8")),
        )
    log.info("Yas 识别结束，共识别到 %d 件圣遗物。", len(results))


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    # Accept an optional leading "genshin" subcommand for compatibility with `yas genshin`.
    if argv and argv[0] == "genshin":
        argv = argv[1:]

    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.INFO,
        format="[%(asctime)s %(levelname)s] %(message)s",
        datefmt="%H:%M:%S",
    )

    try:
        run(args)
    except Exception as exc:
        log.error("error: %s", exc)
        return 1
    return 0

"""Artifact scanner: controller (mouse + scrolling), worker (OCR parsing), scanner.

Mirrors:
  yas-genshin/src/scanner/artifact_scanner/artifact_scanner.rs
  yas-genshin/src/scanner/artifact_scanner/artifact_scanner_worker.rs
  yas-genshin/src/scanner_controller/repository_layout/controller.rs
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Optional

import numpy as np

from .capture import Capturer
from .ocr import YasOCRModel
from .system_control import SystemControl, is_rmb_down
from .window_info import (
    ArtifactScannerWindowInfo,
    Pos,
    Rect,
    RepositoryScanControllerWindowInfo,
    WindowInfoRepository,
)

log = logging.getLogger(__name__)


def color_distance(c1, c2) -> int:
    dx = int(c1[0]) - int(c2[0])
    dy = int(c1[1]) - int(c2[1])
    dz = int(c1[2]) - int(c2[2])
    return dx * dx + dy * dy + dz * dz


def calc_pool(im: np.ndarray) -> float:
    """Sum of the red channel, used to detect when the detail panel changes."""
    return float(im[:, :, 0].sum())


@dataclass
class ScannerConfig:
    min_star: int = 4
    min_level: int = 0
    ignore_dup: bool = False
    verbose: bool = False
    number: int = -1


@dataclass
class ScannerLogicConfig:
    max_row: int = -1
    scroll_delay: int = 80
    max_wait_switch_item: int = 800
    cloud_wait_switch_item: int = 300


@dataclass
class ScanItem:
    panel_image: np.ndarray
    star: int
    list_image: Optional[np.ndarray]


@dataclass
class ScanResult:
    name: str
    main_stat_name: str
    main_stat_value: str
    sub_stat: list[str]
    equip: str
    level: int
    star: int
    lock: bool

    def dedupe_key(self) -> tuple:
        return (
            self.name,
            self.main_stat_name,
            self.main_stat_value,
            tuple(self.sub_stat),
            self.equip,
            self.level,
            self.star,
            self.lock,
        )


def parse_level(s: str) -> int:
    pos = s.find("+")
    if pos == -1:
        return int(s)
    return int(s[pos:])


# ---------------------------------------------------------------------------
# Controller: moves the mouse, clicks items, scrolls pages
# ---------------------------------------------------------------------------

class GenshinRepositoryScanController:
    def __init__(
        self,
        window_info_repo: WindowInfoRepository,
        config: ScannerLogicConfig,
        game_info,
        is_artifact: bool = True,
    ) -> None:
        self.window_info = RepositoryScanControllerWindowInfo.from_repository(
            window_info_repo, game_info.window_size, game_info.ui, game_info.platform
        )
        self.row = self.window_info.item_row
        self.col = self.window_info.item_col
        self.config = config
        self.game_info = game_info
        self.is_artifact = is_artifact

        self.pool = 0.0
        self.initial_color = (0, 0, 0)
        self.scrolled_rows = 0
        self.avg_scroll_one_row = 0.0
        self.avg_switch_time = 0.0
        self.scanned_count = 0

        self.capturer = Capturer()
        self.system_control = SystemControl()

    # -- helpers ------------------------------------------------------------

    def get_flag_color(self) -> tuple[int, int, int]:
        pos_x = self.window_info.flag_pos.x + self.game_info.window.left
        pos_y = self.window_info.flag_pos.y + self.game_info.window.top
        if self.is_artifact:
            pos_x += self.window_info.artifact_panel_offset.width
            pos_y += self.window_info.artifact_panel_offset.height
        return self.capturer.capture_color(int(pos_x), int(pos_y))

    def sample_initial_color(self) -> None:
        self.initial_color = self.get_flag_color()

    def align_row(self) -> None:
        for _ in range(10):
            try:
                color = self.get_flag_color()
            except Exception:
                return
            if color_distance(self.initial_color, color) > 10:
                self.mouse_scroll(1)
                time.sleep(self.config.scroll_delay / 1000.0)
            else:
                break

    def move_to(self, row: int, col: int) -> None:
        origin = self.game_info.window.origin()
        gap = self.window_info.item_gap_size
        margin_x = self.window_info.scan_margin_pos.x
        margin_y = self.window_info.scan_margin_pos.y
        size = self.window_info.item_size
        if self.is_artifact:
            margin_x += self.window_info.artifact_panel_offset.width
            margin_y += self.window_info.artifact_panel_offset.height

        left = (
            origin.x
            + margin_x
            + (gap.width + size.width) * col
            + size.width / 2.0
        )
        top = (
            origin.y
            + margin_y
            + (gap.height + size.height) * row
            + size.height / 4.0
        )
        self.system_control.mouse_move_to(int(left), int(top))

    def mouse_scroll(self, length: int) -> None:
        self.system_control.mouse_scroll(length)

    def update_avg_row(self, count: int) -> None:
        current = self.avg_scroll_one_row * self.scrolled_rows + count
        self.scrolled_rows += 1
        self.avg_scroll_one_row = current / self.scrolled_rows
        log.info("avg scroll one row: %s (%d)", self.avg_scroll_one_row, self.scrolled_rows)

    def estimate_scroll_length(self, count: int) -> int:
        return max(int(round(self.avg_scroll_one_row * count - 2.0)), 0)

    def scroll_one_row(self) -> str:
        state = 0
        count = 0
        max_scroll = 25

        while count < max_scroll:
            if is_rmb_down():
                return "interrupt"

            self.mouse_scroll(1)
            time.sleep(self.config.scroll_delay / 1000.0)
            count += 1

            try:
                color = self.get_flag_color()
            except Exception:
                return "failed"

            if state == 0 and color_distance(self.initial_color, color) > 10:
                state = 1
            elif state == 1 and color_distance(self.initial_color, color) <= 10:
                self.update_avg_row(count)
                return "success"

        return "time_limit_exceeded"

    def scroll_rows(self, count: int) -> str:
        if self.scrolled_rows >= 5:
            length = self.estimate_scroll_length(count)
            for _ in range(length):
                self.mouse_scroll(1)
            time.sleep(self.config.scroll_delay / 1000.0)
            self.align_row()
            return "skip"

        for _ in range(count):
            res = self.scroll_one_row()
            if res in ("success", "skip"):
                continue
            if res == "interrupt":
                return "interrupt"
            log.error("Scrolling failed: %s", res)
            return res
        return "success"

    def wait_until_switched(self) -> None:
        if self.game_info.is_cloud:
            time.sleep(self.config.cloud_wait_switch_item / 1000.0)
            return

        start = time.monotonic()
        consecutive_time = 0
        diff_flag = False
        while (time.monotonic() - start) * 1000.0 < self.config.max_wait_switch_item:
            im = self.capturer.capture_relative_to(
                self.window_info.pool_rect.to_int(), self.game_info.window.origin()
            )
            pool = calc_pool(im)

            if abs(pool - self.pool) > 0.000001:
                self.pool = pool
                diff_flag = True
                consecutive_time = 0
            elif diff_flag:
                consecutive_time += 1
                if consecutive_time == 1:
                    elapsed_ms = (time.monotonic() - start) * 1000.0
                    self.avg_switch_time = (
                        self.avg_switch_time * self.scanned_count + elapsed_ms
                    ) / (self.scanned_count + 1.0)
                    self.scanned_count += 1
                    return

        raise TimeoutError("Wait until switched failed")

    # -- generator ----------------------------------------------------------

    def scan_generator(self, item_count: int):
        """Yields once per scanned item. Return value ("finished"/"interrupted")."""
        scanned_row = 0
        scanned_count = 0
        start_row = 0

        total_row = (item_count + self.col - 1) // self.col
        last_row_col = self.col if item_count % self.col == 0 else item_count % self.col

        log.info(
            "扫描任务共 %d 个物品，共计 %d 行，尾行 %d 个",
            item_count,
            total_row,
            last_row_col,
        )

        self.move_to(0, 0)
        self.system_control.mouse_click()
        time.sleep(1.0)
        self.sample_initial_color()

        row = min(self.row, total_row)

        while scanned_count < item_count:
            stop = False
            for row_idx in range(start_row, row):
                row_item_count = (
                    last_row_col if scanned_row == total_row - 1 else self.col
                )

                for col_idx in range(row_item_count):
                    if is_rmb_down():
                        return "interrupted"
                    if scanned_count > item_count:
                        return "finished"

                    self.move_to(row_idx, col_idx)
                    self.system_control.mouse_click()
                    try:
                        self.wait_until_switched()
                    except Exception as exc:
                        log.debug("wait_until_switched: %s", exc)

                    yield

                    scanned_count += 1
                    self.scanned_count = scanned_count

                scanned_row += 1

                if self.config.max_row >= 0 and scanned_row >= self.config.max_row:
                    log.info("到达最大行数，准备退出……")
                    stop = True
                    break

            if stop:
                return "finished"

            remain = item_count - scanned_count
            remain_row = (remain + self.col - 1) // self.col
            scroll_row = min(remain_row, self.row)
            start_row = self.row - scroll_row

            res = self.scroll_rows(scroll_row)
            if res == "time_limit_exceeded":
                raise RuntimeError("翻页超时，扫描终止……")
            if res == "interrupt":
                return "interrupted"

            time.sleep(0.1)

        return "finished"


# ---------------------------------------------------------------------------
# Worker: crops the panel image and runs OCR on each region
# ---------------------------------------------------------------------------

class ArtifactScannerWorker:
    def __init__(
        self,
        window_info: ArtifactScannerWindowInfo,
        config: ScannerConfig,
        model: YasOCRModel,
    ) -> None:
        self.window_info = window_info
        self.config = config
        self.model = model

        self.results: list[ScanResult] = []
        self._seen: set[tuple] = set()
        self._consecutive_dup_count = 0
        self._locks: list[bool] = []
        self._artifact_index = 0
        self._stop = False

    def model_inference(self, rect: Rect, captured_img: np.ndarray) -> str:
        rel_left = int(rect.left - self.window_info.panel_rect.left)
        rel_top = int(rect.top - self.window_info.panel_rect.top)
        width = int(rect.width)
        height = int(rect.height)

        img_h, img_w = captured_img.shape[:2]
        x0 = max(0, min(rel_left, img_w))
        y0 = max(0, min(rel_top, img_h))
        x1 = max(x0, min(rel_left + width, img_w))
        y1 = max(y0, min(rel_top + height, img_h))

        return self.model.image_to_text(captured_img[y0:y1, x0:x1])

    def scan_item_image(self, item: ScanItem, lock: bool) -> ScanResult:
        image = item.panel_image
        wi = self.window_info

        name = self.model_inference(wi.title_rect, image)
        main_stat_name = self.model_inference(wi.main_stat_name_rect, image)
        main_stat_value = self.model_inference(wi.main_stat_value_rect, image)

        sub0 = self.model_inference(wi.sub_stat_1, image)
        sub1 = self.model_inference(wi.sub_stat_2, image)
        sub2 = self.model_inference(wi.sub_stat_3, image)
        sub3 = self.model_inference(wi.sub_stat_4, image)

        level = parse_level(self.model_inference(wi.level_rect, image))
        equip = self.model_inference(wi.item_equip_rect, image)

        return ScanResult(
            name=name,
            main_stat_name=main_stat_name,
            main_stat_value=main_stat_value,
            sub_stat=[sub0, sub1, sub2, sub3],
            equip=equip,
            level=level,
            star=item.star,
            lock=lock,
        )

    def get_page_locks(self, list_image: np.ndarray) -> list[bool]:
        result: list[bool] = []
        row = self.window_info.row
        col = self.window_info.col
        gap = self.window_info.item_gap_size
        size = self.window_info.item_size
        lock_pos = self.window_info.lock_pos

        img_h, img_w = list_image.shape[:2]

        for r in range(row):
            if int((gap.height + size.height) * r) > img_h:
                break
            for c in range(col):
                pos_x = int((gap.width + size.width) * c + lock_pos.x)
                pos_y = int((gap.height + size.height) * r + lock_pos.y)

                locked = False
                for dx in range(-1, 1):
                    for dy in range(-10, 10):
                        x = pos_x + dx
                        y = pos_y + dy
                        if y < 0 or y >= img_h or x < 0 or x >= img_w:
                            continue
                        color = list_image[y, x]
                        if color_distance(color, (255, 138, 117)) < 30:
                            locked = True
                            break
                    if locked:
                        break
                result.append(locked)
        return result

    def push(self, item: ScanItem) -> bool:
        """Process one captured item. Returns False when scanning should stop."""
        if self._stop:
            return False

        if item.list_image is not None:
            self._locks.extend(self.get_page_locks(item.list_image))

        self._artifact_index += 1
        idx = self._artifact_index - 1
        lock = self._locks[idx] if idx < len(self._locks) else False

        try:
            result = self.scan_item_image(item, lock)
        except Exception as exc:
            log.error("识别错误: %s", exc)
            return True

        if self.config.verbose:
            log.info("%s", result)

        if result.level < self.config.min_level:
            log.info(
                "找到满足最低等级要求 %d 的物品(%d)，准备退出……",
                self.config.min_level,
                result.level,
            )
            self._stop = True
            return False

        key = result.dedupe_key()
        if key in self._seen:
            self._consecutive_dup_count += 1
            log.warning("识别到重复物品: %s", result)
        else:
            self._consecutive_dup_count = 0
            self._seen.add(key)
            self.results.append(result)

        if (
            self._consecutive_dup_count >= self.window_info.col
            and not self.config.ignore_dup
        ):
            log.error("识别到连续多个重复物品，可能为翻页错误，或者为非背包顶部开始扫描")
            self._stop = True
            return False

        return True


# ---------------------------------------------------------------------------
# Scanner
# ---------------------------------------------------------------------------

class GenshinArtifactScanner:
    MAX_COUNT = 2100
    STAR_COLORS = [
        (113, 119, 139),
        (42, 143, 114),
        (81, 127, 203),
        (161, 86, 224),
        (188, 105, 50),
    ]

    def __init__(
        self,
        window_info_repo: WindowInfoRepository,
        scanner_config: ScannerConfig,
        controller_config: ScannerLogicConfig,
        game_info,
        model: YasOCRModel,
    ) -> None:
        self.scanner_config = scanner_config
        self.window_info = ArtifactScannerWindowInfo.from_repository(
            window_info_repo, game_info.window_size, game_info.ui, game_info.platform
        )
        self.game_info = game_info
        self.model = model
        self.capturer = Capturer()
        self.controller = GenshinRepositoryScanController(
            window_info_repo, controller_config, game_info, True
        )

    def capture_panel(self) -> np.ndarray:
        return self.capturer.capture_relative_to(
            self.window_info.panel_rect.to_int(), self.game_info.window.origin()
        )

    def get_star(self) -> int:
        pos_x = self.game_info.window.left + int(self.window_info.star_pos.x)
        pos_y = self.game_info.window.top + int(self.window_info.star_pos.y)
        color = self.capturer.capture_color(pos_x, pos_y)

        min_dis = 0xDEADBEEF
        ret = 1
        for i, match_color in enumerate(self.STAR_COLORS):
            dis = color_distance(match_color, color)
            if dis < min_dis:
                min_dis = dis
                ret = i + 1
        return ret

    def get_item_count(self) -> int:
        count = self.scanner_config.number
        if count > 0:
            return min(self.MAX_COUNT, count)

        im = self.capturer.capture_relative_to(
            self.window_info.item_count_rect.to_int(), self.game_info.window.origin()
        )
        s = self.model.image_to_text(im)
        log.info("物品信息: %s", s)

        if s.startswith("圣遗物") and len(s) >= 9:
            count_str = s[4 : len(s) - 5]
            if count_str.isdigit():
                return min(int(count_str), self.MAX_COUNT)
        return self.MAX_COUNT

    def is_page_first_artifact(self, cur_index: int) -> bool:
        page_size = self.window_info.col * self.window_info.row
        return cur_index % page_size == 0

    def get_start_row(self, max_count: int, cur_index: int) -> int:
        col = self.window_info.col
        row = self.window_info.row
        page_size = col * row
        if max_count - cur_index >= page_size:
            return 0
        remain = max_count - cur_index
        remain_row = (remain + col - 1) // col
        scroll_row = min(remain_row, row)
        return row - scroll_row

    def scan(self) -> list[ScanResult]:
        log.info("开始扫描，使用鼠标右键中断扫描")
        start_time = time.monotonic()

        count = self.get_item_count()
        worker = ArtifactScannerWorker(self.window_info, self.scanner_config, self.model)
        gen = self.controller.scan_generator(count)
        artifact_index = 0

        try:
            while True:
                try:
                    next(gen)
                except StopIteration as stop:
                    ret = stop.value
                    if ret == "interrupted":
                        log.info("用户中断")
                    break
                except Exception as exc:
                    log.error("扫描发生错误：%s", exc)
                    break

                try:
                    image = self.capture_panel()
                    star = self.get_star()
                except Exception as exc:
                    log.error("capture failed: %s", exc)
                    break

                list_image = None
                if self.is_page_first_artifact(artifact_index):
                    origin = self.game_info.window
                    margin = self.window_info.scan_margin_pos
                    gap = self.window_info.item_gap_size
                    size = self.window_info.item_size
                    start_row = self.get_start_row(count, artifact_index)

                    left = int(origin.left + margin.x)
                    top = int(origin.top + margin.y + (gap.height + size.height) * start_row)
                    width = int(origin.width - margin.x)
                    height = int(
                        origin.height - margin.y - (gap.height + size.height) * start_row
                    )
                    try:
                        list_image = self.capturer.capture_rect(
                            Rect(left, top, width, height)
                        )
                    except Exception as exc:
                        log.error("capture list failed: %s", exc)

                artifact_index += 1

                if star < self.scanner_config.min_star:
                    log.info(
                        "找到满足最低星级要求 %d 的物品，准备退出……",
                        self.scanner_config.min_star,
                    )
                    break

                if not worker.push(ScanItem(image, star, list_image)):
                    break
        finally:
            gen.close()

        log.info("识别耗时: %.3fs", time.monotonic() - start_time)
        log.info("识别结束，非重复物品数量: %d", len(worker.results))

        min_level = self.scanner_config.min_level
        return [r for r in worker.results if r.level >= min_level]

"""Yas OCR model: SVTR (MobileNetV3_Small + Transformer) ONNX inference.

Mirrors yas/src/ocr/yas_model/{yas_ocr_model,preprocess}.rs.
Input tensor: float32[1, 1, 32, 384] grayscale, values in {0, 1}.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image

_PACKAGE_DIR = Path(__file__).resolve().parent
INDEX_TO_WORD_PATH = _PACKAGE_DIR / "models" / "index_2_word.json"
DEFAULT_MODEL_PATH = _PACKAGE_DIR / "models" / "model_training.onnx"


def resolve_model_path(explicit: str | Path | None = None) -> Path:
    path = Path(explicit) if explicit is not None else DEFAULT_MODEL_PATH
    if not path.is_file():
        raise FileNotFoundError(
            f"找不到模型文件: {path}，请把真实的 model_training.onnx（约 4.7MB）放到该位置，或用 --model 指定"
        )
    with open(path, "rb") as f:
        head = f.read(64)
    if head.startswith(b"version https://git-lfs.github.com/spec"):
        raise RuntimeError(
            f"模型文件 {path} 是 Git LFS 指针，不是真实模型。请从上游仓库下载真实的 "
            "model_training.onnx（约 4.7MB）替换它。"
        )
    return path


def to_gray(rgb: np.ndarray) -> np.ndarray:
    """RGB uint8 (H, W, 3) -> float32 gray (H, W) in [0, 1]."""
    f = rgb.astype(np.float32) / 255.0
    return (f[..., 0] * 0.2989 + f[..., 1] * 0.5870 + f[..., 2] * 0.1140).astype(np.float32)


def normalize(im: np.ndarray, auto_inverse: bool) -> tuple[bool, np.ndarray]:
    mx = float(im.max())
    mn = float(im.min())
    if mx == mn:
        return False, im
    h, w = im.shape
    flag_pixel = im[h - 1, w - 2] if w >= 2 else im[h - 1, w - 1]
    flag_pixel = (float(flag_pixel) - mn) / (mx - mn)
    out = (im - mn) / (mx - mn)
    if auto_inverse and flag_pixel > 0.5:
        out = 1.0 - out
    return True, out.astype(np.float32)


def crop(im: np.ndarray) -> np.ndarray:
    h, w = im.shape
    min_col, max_col = w - 1, 0
    min_row, max_row = h - 1, 0

    for i in range(w):
        for j in range(h):
            if im[j, i] > 0.7:
                if i < min_col:
                    min_col = i
                if i > max_col:
                    max_col = i
                break

    for j in range(h):
        for i in range(w):
            if im[j, i] > 0.7:
                if j < min_row:
                    min_row = j
                if j > max_row:
                    max_row = j
                break

    if min_col > max_col or min_row > max_row:
        return im.copy()
    return im[min_row : max_row + 1, min_col : max_col + 1].copy()


def resize_and_pad(im: np.ndarray) -> np.ndarray:
    h, w = im.shape
    if w / h > 384.0 / 32.0:
        new_width = 384
    else:
        new_width = min(int(32.0 / h * w), 384)
    new_height = min(int(384.0 / w * h), 32)
    new_width = max(1, new_width)
    new_height = max(1, new_height)

    pil = Image.fromarray(im).resize((new_width, new_height), Image.BILINEAR)
    resized = np.asarray(pil, dtype=np.float32)

    padded = np.zeros((32, 384), dtype=np.float32)
    padded[: resized.shape[0], : resized.shape[1]] = resized
    return padded


def pre_process(im: np.ndarray) -> tuple[np.ndarray, bool]:
    ok, im = normalize(im, True)
    if not ok:
        return im, False
    im = crop(im)
    _, im = normalize(im, False)
    im = resize_and_pad(im)
    im = np.where(im < 0.53, 0.0, 1.0).astype(np.float32)
    return im, True


class YasOCRModel:
    def __init__(self, model_path: Path | str, index_to_word_path: Path | str = INDEX_TO_WORD_PATH) -> None:
        import onnxruntime as ort

        self.session = ort.InferenceSession(
            str(model_path), providers=["CPUExecutionProvider"]
        )
        self.input_name = self.session.get_inputs()[0].name
        self.output_name = self.session.get_outputs()[0].name

        raw = json.loads(Path(index_to_word_path).read_text(encoding="utf-8"))
        pairs = sorted(((int(k), v) for k, v in raw.items()), key=lambda kv: kv[0])
        self.index_to_word = [v for _, v in pairs]

    def inference_string(self, img: np.ndarray) -> str:
        tensor = img.reshape(1, 1, 32, 384).astype(np.float32)
        result = self.session.run([self.output_name], {self.input_name: tensor})[0]
        # Expected layout (T, 1, C) as indexed by the Rust code arr[[i, 0, j]].
        arr = np.asarray(result)
        if arr.ndim == 3 and arr.shape[1] == 1:
            seq = arr[:, 0, :]
        elif arr.ndim == 3 and arr.shape[0] == 1:
            seq = arr[0, :, :]
        elif arr.ndim == 2:
            seq = arr
        else:
            seq = arr.reshape(arr.shape[0], -1)

        num_classes = len(self.index_to_word)
        ans: list[str] = []
        last_word = ""
        for i in range(seq.shape[0]):
            row = seq[i, :num_classes]
            word = self.index_to_word[int(np.argmax(row))]
            if word != last_word and word != "-":
                ans.append(word)
            last_word = word
        return "".join(ans)

    def image_to_text(self, image: np.ndarray) -> str:
        """image: RGB uint8 (H, W, 3)."""
        if image is None or image.size == 0:
            return ""
        gray = to_gray(image)
        processed, non_mono = pre_process(gray)
        if not non_mono:
            return ""
        return self.inference_string(processed)


def load_ocr_model(model_path: str | Path | None = None) -> YasOCRModel:
    return YasOCRModel(resolve_model_path(model_path))

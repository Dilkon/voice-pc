"""PaddleOCR PP-OCRv5 (детектор + распознаватель eslav) на onnxruntime — точный перенос HANDOFF §7.1."""
import math
import time
from dataclasses import dataclass, field

import cv2
import numpy as np
import onnxruntime as ort

from ..paths import PADDLE

DET_MAX_W = 1280
BIN_THRESH = 0.3
BOX_THRESH = 0.6
UNCLIP = 1.5
MIN_BOX = 6
MAX_W = 2400
MIN_LINE_CONFIDENCE = 0.6

DET_MEAN = np.array([0.485, 0.456, 0.406], np.float32).reshape(3, 1, 1)
DET_STD = np.array([0.229, 0.224, 0.225], np.float32).reshape(3, 1, 1)


@dataclass
class Box:
    left: int
    top: int
    right: int
    bottom: int

    @property
    def width(self):
        return self.right - self.left

    @property
    def height(self):
        return self.bottom - self.top


@dataclass
class OcrResult:
    text: str
    confidence: int  # средняя уверенность, проценты
    time_ms: int
    boxes: list = field(default_factory=list)
    raw: list = field(default_factory=list)  # все строки с уверенностью — для отладки


def det_size(bw: int, bh: int):
    scale = min(1.0, DET_MAX_W / bw)
    w = max(32, round(bw * scale / 32) * 32)
    h = max(32, round(bh * scale / 32) * 32)
    return w, h


def components(prob: np.ndarray) -> list[Box]:
    """4-связные области prob >= 0.3 с достаточной средней уверенностью (координаты карты)."""
    mask = (prob >= BIN_THRESH).astype(np.uint8)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=4)
    if n <= 1:
        return []
    sums = np.bincount(labels.ravel(), weights=prob.ravel().astype(np.float64), minlength=n)
    out = []
    for i in range(1, n):
        x, y, w, h, area = stats[i]
        if w < MIN_BOX or h < MIN_BOX // 2:
            continue
        if sums[i] / area < BOX_THRESH:
            continue
        out.append(Box(int(x), int(y), int(x + w), int(y + h)))
    return out


def unclip(boxes: list[Box], sx: float, sy: float, band_w: int, band_h: int) -> list[Box]:
    out = []
    for b in boxes:
        bw, bh = b.width, b.height
        d = bw * bh * UNCLIP / (2 * (bw + bh))
        out.append(Box(
            max(0, math.trunc((b.left - d) / sx)),
            max(0, math.trunc((b.top - d) / sy)),
            min(band_w, round((b.right + d) / sx)),
            min(band_h, round((b.bottom + d) / sy)),
        ))
    return out


def merge_into_lines(boxes: list[Box]) -> list[Box]:
    lines: list[Box] = []
    for b in sorted(boxes, key=lambda x: x.left):
        line = None
        for l in lines:
            overlap = min(l.bottom, b.bottom) - max(l.top, b.top)
            if overlap > min(l.height, b.height) * 0.5 and b.left - l.right < max(l.height, b.height) * 2:
                line = l
                break
        if line:
            line.left, line.top = min(line.left, b.left), min(line.top, b.top)
            line.right, line.bottom = max(line.right, b.right), max(line.bottom, b.bottom)
        else:
            lines.append(Box(b.left, b.top, b.right, b.bottom))
    return sorted(lines, key=lambda x: x.top)


def ctc_decode(probs: np.ndarray, dict_chars: list[str]) -> tuple[str, float]:
    """CTC: argmax на каждом шаге, склейка повторов, удаление «пустого» класса 0."""
    classes = probs.shape[1]
    has_space = classes == len(dict_chars) + 2
    best = probs.argmax(axis=1)
    best_p = probs.max(axis=1)
    out, s, n, prev = [], 0.0, 0, -1
    for b, p in zip(best.tolist(), best_p.tolist()):
        if b != 0 and b != prev:
            out.append(dict_chars[b - 1] if b - 1 < len(dict_chars) else (" " if has_space else ""))
            s += p
            n += 1
        prev = b
    return "".join(out), (s / n if n else 0.0)


class PaddleOcr:
    """Сессии потокобезопасны: один объект можно звать из нескольких потоков одновременно."""

    def __init__(self, threads_per_run: int = 2):
        text = (PADDLE / "eslav_dict.txt").read_text(encoding="utf-8")
        # Обрезаем только перевод строки: пробел — тоже символ словаря.
        self.dict = [s.rstrip("\r") for s in text.split("\n")]
        if self.dict and self.dict[-1] == "":
            self.dict.pop()
        so = ort.SessionOptions()
        so.intra_op_num_threads = threads_per_run
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        prov = ["CPUExecutionProvider"]
        self.rec = ort.InferenceSession(str(PADDLE / "eslav_rec.onnx"), so, providers=prov)
        self.det = ort.InferenceSession(str(PADDLE / "det.onnx"), so, providers=prov)
        self.rec_in = self.rec.get_inputs()[0].name
        self.det_in = self.det.get_inputs()[0].name
        h = self.rec.get_inputs()[0].shape[2]
        self.img_h = h if isinstance(h, int) and h > 0 else 48
        # Прогрев.
        self.recognize(np.zeros((64, 320, 4), np.uint8))

    def detect_lines(self, band: np.ndarray) -> list[Box]:
        bh, bw = band.shape[:2]
        w, h = det_size(bw, bh)
        scaled = cv2.resize(band, (w, h), interpolation=cv2.INTER_LINEAR)
        # NCHW, первый канал — B (кадр BGRA), нормализация ImageNet — как в Android-версии.
        x = scaled[:, :, :3].transpose(2, 0, 1).astype(np.float32) / 255.0
        x = ((x - DET_MEAN) / DET_STD)[None]
        prob = self.det.run(None, {self.det_in: x})[0].reshape(-1)[: w * h].reshape(h, w)
        return merge_into_lines(unclip(components(prob), w / bw, h / bh, bw, bh))

    def recognize_line(self, crop: np.ndarray) -> tuple[str, float]:
        ch, cw = crop.shape[:2]
        w = min(MAX_W, max(self.img_h, math.ceil(cw * self.img_h / ch)))
        scaled = cv2.resize(crop, (w, self.img_h), interpolation=cv2.INTER_LINEAR)
        x = (scaled[:, :, :3].transpose(2, 0, 1).astype(np.float32) / 127.5 - 1.0)[None]
        out = self.rec.run(None, {self.rec_in: x})[0][0]  # [T, C]
        return ctc_decode(out, self.dict)

    def recognize(self, band: np.ndarray) -> OcrResult:
        """band: HxWx4 BGRA (или HxWx3 BGR)."""
        start = time.perf_counter()
        lines = self.detect_lines(band)
        text, conf_sum, conf_n, raw = [], 0.0, 0, []
        for r in lines:
            if r.width < 4 or r.height < 4:
                continue
            t, conf = self.recognize_line(band[r.top:r.bottom, r.left:r.right])
            if not t.strip():
                continue
            raw.append(f"{t.strip()} ({round(conf * 100)}%)")
            conf_sum += conf
            conf_n += 1
            if conf >= MIN_LINE_CONFIDENCE:
                text.append(t.strip())
        avg = math.trunc(conf_sum / conf_n * 100) if conf_n else 0
        return OcrResult("\n".join(text), avg, round((time.perf_counter() - start) * 1000), lines, raw)

"""Конвейер: кадр окна → OCR → строки → фразы → голос (HANDOFF §5, вариант для ПК)."""
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Optional

import cv2
import numpy as np

from .capture import WindowCapture, is_minimized
from .errors import explain
from .i18n import tr
from .ocr.paddle import OcrResult, PaddleOcr
from .paths import LEXICON
from .pipeline.characters import Characters, split
from .pipeline.lexicon import Lexicon
from .pipeline.line_tracker import LineTracker
from .pipeline.phrase_joiner import PhraseJoiner
from .pipeline.text_cleaner import clean, for_speech
from .settings import Settings
from .tts.engines import Engines, available, character_pools, default_voice
from .tts.player import Player

log = logging.getLogger(__name__)

FRAME_INTERVAL_MS = 100
# Кадр окна чистый (без шума камеры), поэтому порог ниже, чем 3.0 у камеры телефона:
# одна короткая строка в широкой полосе меняет подпись примерно на 1.5–2.
CHANGE_THRESHOLD = 1.0
MIN_CONFIDENCE = 25
WORKERS = 3
SIG_W, SIG_H = 96, 16
PREVIEW_MS = 150
PREVIEW_MAX_W = 1280


def now_ms() -> int:
    return int(time.time() * 1000)


def signature(band: np.ndarray) -> np.ndarray:
    small = cv2.resize(band, (SIG_W, SIG_H), interpolation=cv2.INTER_LINEAR).astype(np.int32)
    return (small[:, :, 2] * 299 + small[:, :, 1] * 587 + small[:, :, 0] * 114) // 1000


def difference(a: Optional[np.ndarray], b: Optional[np.ndarray]) -> float:
    if a is None or b is None or a.shape != b.shape:
        return float("inf")
    return float(np.abs(a - b).mean())


@dataclass
class Debug:
    band: np.ndarray
    result: OcrResult


class Controller:
    def __init__(self, settings: Settings, notify):
        self.s = settings
        self._notify = notify  # потокобезопасный сигнал UI «состояние изменилось»
        self._lock = threading.RLock()

        self.loading = True
        self.load_error = ""
        self.running = False
        self.transcript = ""
        self.live_text = ""
        self.ocr_time_ms = 0
        self.latency_ms = 0
        self.speech_latency_ms = 0
        self.message = ""
        self.window_title = ""
        self.window_closed = False
        self.preview: Optional[np.ndarray] = None
        self.frame_size = (0, 0)
        self.debug: Optional[Debug] = None

        self._ocr: Optional[PaddleOcr] = None
        self._engines = Engines()
        self._player: Optional[Player] = None
        self._lexicon: Optional[Lexicon] = None
        self._lexicon_lang = ""
        self._pool = ThreadPoolExecutor(WORKERS, thread_name_prefix="ocr")
        self._busy = 0
        self._tracker = LineTracker()
        self._phrases = PhraseJoiner(self._speak_out)
        self._characters = Characters()
        self._last_lines: list[str] = []
        self._last_analysis = 0
        self._last_preview = 0
        self._last_dispatched_id = 0
        self._last_sig: Optional[np.ndarray] = None
        self._last_handled_id = 0
        self._image_confirmed_id = -1
        self._reset_requested = False
        self._latencies: list[int] = []
        self._speech_latencies: list[int] = []
        self._debug_bands: dict[int, np.ndarray] = {}
        self._last_frame: Optional[np.ndarray] = None

        self.capture = WindowCapture(self._on_frame, self._on_window_closed)
        threading.Thread(target=self._load, daemon=True, name="load").start()
        threading.Thread(target=self._tick_loop, daemon=True, name="tick").start()

    # ---------- загрузка ----------

    def _load(self):
        try:
            self._load_lexicon()
            self._ocr = PaddleOcr()
            self._player = Player(self._engines, self._on_speech_start, self._on_tts_error)
            self._player.rate = self.s.speech_rate
            voices = [self.s.voice_ru, self.s.voice_uk]
            self._engines.preload([v for v in voices if available(v)])
        except Exception as e:  # noqa: BLE001
            log.exception("load")
            self.load_error = explain(e)
        self.loading = False
        self._notify()

    def _load_lexicon(self):
        lang = self.s.ocr_lang
        self._lexicon_lang = lang
        self._lexicon = None
        lex = Lexicon.load(lang, LEXICON)
        if self._lexicon_lang == lang:
            self._lexicon = lex

    # ---------- настройки ----------

    def set(self, name: str, value):
        old = getattr(self.s, name)
        setattr(self.s, name, value)
        self.s.save()
        if old == value:
            return
        if name.startswith("zone_"):
            self._reset_requested = True
        elif name == "ocr_lang":
            self.reset()
            threading.Thread(target=self._load_lexicon, daemon=True).start()
        elif name == "speech_rate" and self._player:
            self._player.rate = value
        elif name in ("voice_ru", "voice_uk", "voice_lang") and available(self.s.voice):
            threading.Thread(target=self._engines.preload, args=([self.s.voice],), daemon=True).start()
        self._notify()

    def select_window(self, hwnd: int, title: str):
        self.window_title = title
        self.window_closed = False
        self.preview = None
        self._last_frame = None
        self.s.window_title = title
        self.s.save()
        self._reset_requested = True
        self.capture.start(hwnd)
        self._notify()

    # ---------- старт / стоп ----------

    def toggle_running(self):
        self.running = not self.running
        self.reset()

    def reset(self):
        with self._lock:
            self._reset_requested = True
            if self._player:
                self._player.stop()
            self._tracker.reset()
            self._phrases.clear()
            self._characters.reset()
            self._last_lines = []
            self.transcript = ""
            self.live_text = ""
            self.message = ""
        self._notify()

    # ---------- кадры ----------

    def zone_rect(self, w: int, h: int):
        s = self.s
        x0, x1 = int(round(s.zone_left * w)), int(round(s.zone_right * w))
        y0, y1 = int(round(s.zone_top * h)), int(round(s.zone_bottom * h))
        return x0, y0, max(x0 + 1, x1), max(y0 + 1, y1)

    def _on_frame(self, frame: np.ndarray, now: int):
        self._last_frame = frame
        h, w = frame.shape[:2]
        if now - self._last_preview >= PREVIEW_MS:
            self._last_preview = now
            k = min(1.0, PREVIEW_MAX_W / w)
            self.preview = cv2.resize(frame, (int(w * k), int(h * k)), interpolation=cv2.INTER_AREA) if k < 1 else frame
            self.frame_size = (w, h)
            self._notify()
        self._analyze(frame, now)

    def _analyze(self, frame: np.ndarray, now: int):
        if not self.running or self._ocr is None:
            return
        h, w = frame.shape[:2]
        with self._lock:
            if now - self._last_analysis < FRAME_INTERVAL_MS:
                return
            self._last_analysis = now
            if self._reset_requested:
                self._reset_requested = False
                self._last_sig = None
                self._last_handled_id = self._last_dispatched_id
                self._image_confirmed_id = -1
            x0, y0, x1, y1 = self.zone_rect(w, h)
            band = frame[y0:y1, x0:x1]
            if band.size == 0:
                return
            sig = signature(band)
            if difference(sig, self._last_sig) <= CHANGE_THRESHOLD:
                # Полоса не изменилась: второе прочтение тех же строк без OCR.
                if self._image_confirmed_id != self._last_dispatched_id:
                    self._image_confirmed_id = self._last_dispatched_id
                    if self._last_handled_id == self._last_dispatched_id:
                        self._handle(self._tracker.on_lines(self._last_lines, now))
                return
            if self._busy >= WORKERS:
                return  # все заняты — кадр пропускается
            self._busy += 1
            self._last_sig = sig
            self._last_dispatched_id += 1
            frame_id = self._last_dispatched_id
            band = np.ascontiguousarray(band)
            if self.s.debug:
                self._debug_bands[frame_id] = band
                for k in [k for k in self._debug_bands if k < frame_id - 8]:
                    del self._debug_bands[k]
        self._pool.submit(self._recognize, frame_id, now, band)

    def _recognize(self, frame_id: int, frame_ms: int, band: np.ndarray):
        try:
            r = self._ocr.recognize(band)
        except Exception as e:  # noqa: BLE001
            log.exception("ocr")
            r = OcrResult("", 0, 0, [], [tr("ошибка: {e}", e=explain(e))])
        finally:
            with self._lock:
                self._busy -= 1
        lang = self.s.ocr_lang
        lex = self._lexicon
        lines = [lex.correct_line(l) if lex else l for l in clean(r.text, lang)] if r.confidence >= MIN_CONFIDENCE else []
        with self._lock:
            if self.s.debug:
                b = self._debug_bands.pop(frame_id, None)
                if b is not None:
                    self.debug = Debug(b, r)
            if frame_id <= self._last_handled_id:
                return  # устарел
            self._last_handled_id = frame_id
            self.ocr_time_ms = r.time_ms
            self._last_lines = lines
            self._handle(self._tracker.on_lines(lines, frame_ms))
            if self._image_confirmed_id == frame_id:
                self._handle(self._tracker.on_lines(lines, now_ms()))
        self._notify()

    def _handle(self, commits):
        for c in commits:
            if not c.text.strip():
                continue
            self._latencies = (self._latencies + [now_ms() - c.first_seen_ms])[-20:]
            self.latency_ms = round(sum(self._latencies) / len(self._latencies))
            self.transcript += (" " if self.transcript else "") + c.text
            if len(self.transcript) > 4000:
                self.transcript = self.transcript[-2000:]
            if self.running:
                self._phrases.add(c.text, c.first_seen_ms, now_ms())
        self.live_text = self._tracker.live_line

    def _tick_loop(self):
        while True:
            time.sleep(0.1)
            now = now_ms()
            with self._lock:
                try:
                    self._phrases.tick(self._last_lines, now)
                except Exception:  # noqa: BLE001
                    log.exception("tick")
            # Windows присылает кадр, только когда окно меняется. На неподвижной картинке
            # анализируем последний кадр повторно, чтобы строка получила второе прочтение.
            f = self._last_frame
            if f is not None and self.capture.hwnd and now - self.capture.last_frame_ms > 2 * FRAME_INTERVAL_MS:
                try:
                    self._analyze(f, now)
                except Exception:  # noqa: BLE001
                    log.exception("pump")

    def _speak_out(self, line: str, first_seen_ms: int):
        parsed = split(line)
        text = for_speech(parsed.text)
        if not text or self._player is None:
            return
        lang = self.s.voice_lang
        voice = self.s.voice if available(self.s.voice) else default_voice(lang)
        if self.s.character_voices:
            male, female = character_pools(lang)
            male = [v for v in male if available(v.id)] or male
            female = [v for v in female if available(v.id)] or female
            v = self._characters.voice_for(parsed, male, female, now_ms())
            if v is not None and available(v.id):
                voice = v.id
        self._player.speak(text, voice, first_seen_ms)

    # ---------- события ----------

    def _on_speech_start(self, lag_ms: float):
        self._speech_latencies = (self._speech_latencies + [int(lag_ms)])[-20:]
        self.speech_latency_ms = round(sum(self._speech_latencies) / len(self._speech_latencies))
        self._notify()

    def _on_tts_error(self, msg: str):
        self.message = msg
        self._notify()

    def _on_window_closed(self):
        self.window_closed = True
        self._notify()

    def status(self) -> tuple[str, bool]:
        if self.loading:
            return tr("Загрузка моделей…"), False
        if self.load_error:
            return tr("Ошибка загрузки: {e}", e=self.load_error), True
        if not available(self.s.voice):
            return tr("Голоса не скачаны — нажмите «Скачать голоса»"), True
        if self.message:
            return self.message, True
        if not self.capture.hwnd:
            return tr("Выберите окно PS Remote Play"), False
        if self.window_closed:
            return tr("Окно закрыто — выберите снова"), True
        if is_minimized(self.capture.hwnd):
            return tr("Окно свёрнуто — разверните его (можно за другими окнами)"), True
        if self.running and self.ocr_time_ms > 0:
            t = tr("OCR {ms} мс", ms=self.ocr_time_ms)
            if self.latency_ms > 0:
                t += " · " + tr("текст {ms} мс", ms=self.latency_ms)
            if self.speech_latency_ms > 0:
                t += " · " + tr("звук {ms} мс", ms=self.speech_latency_ms)
            return t, False
        return tr("Готово"), False

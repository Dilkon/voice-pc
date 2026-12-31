"""Очередь фраз: строго по порядку, текущая не обрывается; синтез следующей — пока звучит текущая."""
import logging
import queue
import re
import threading
import time
from dataclasses import dataclass, field

import numpy as np
import sounddevice as sd

from ..errors import explain
from ..i18n import tr

log = logging.getLogger(__name__)

SILENCE = 400      # амплитуда PCM 16 бит, ниже — тишина
EDGE_MS = 50       # мягкий край у начала и конца фразы
OUT_RATE = 24000   # частота вывода; всё приводится к ней
SENTENCE = re.compile(r"(?<=[.!?…])\s+")


def catch_up_speed(lag_ms: float, waiting: int) -> float:
    """Ускорение, чтобы догнать субтитры (до 1.6×) — как в Android-версии."""
    s = 1 + max(0.0, lag_ms - 1200) / 5000 + 0.15 * max(0, waiting)
    return min(1.6, max(1.0, s))


def trim_silence(a: np.ndarray, rate: int) -> np.ndarray:
    loud = np.flatnonzero(np.abs(a.astype(np.int32)) > SILENCE)
    if loud.size == 0:
        return a[:0]
    edge = rate * EDGE_MS // 1000
    return a[max(0, loud[0] - edge): min(len(a), loud[-1] + 1 + edge)]


def resample(a: np.ndarray, src: int, dst: int) -> np.ndarray:
    if src == dst or a.size == 0:
        return a
    n = int(round(a.size * dst / src))
    x = np.linspace(0, a.size - 1, n)
    return np.interp(x, np.arange(a.size), a.astype(np.float32)).astype(np.int16)


@dataclass
class _Item:
    text: str
    voice: str
    first_seen_ms: int
    gen: int
    chunks: "queue.Queue" = field(default_factory=queue.Queue)  # готовый звук по предложениям; None — конец


class Player:
    def __init__(self, engines, on_speech_start, on_error):
        self.engines = engines
        self.rate = 1.15
        self._on_start = on_speech_start
        self._on_error = on_error
        self._gen = 0
        self._synth_q: "queue.Queue[_Item]" = queue.Queue()
        self._play_q: "queue.Queue[_Item]" = queue.Queue()
        self._pending = 0
        self._lock = threading.Lock()
        self._stream = sd.OutputStream(samplerate=OUT_RATE, channels=1, dtype="int16", latency="low")
        self._stream.start()
        threading.Thread(target=self._synth_loop, daemon=True, name="tts-synth").start()
        threading.Thread(target=self._play_loop, daemon=True, name="tts-play").start()

    def speak(self, text: str, voice: str, first_seen_ms: int):
        if not text.strip():
            return
        with self._lock:
            item = _Item(text, voice, first_seen_ms, self._gen)
            self._pending += 1
        self._synth_q.put(item)
        self._play_q.put(item)

    def stop(self):
        """Остановить всё: текущую фразу и очередь."""
        with self._lock:
            self._gen += 1
            self._pending = 0
        for q in (self._synth_q, self._play_q):
            try:
                while True:
                    q.get_nowait()
            except queue.Empty:
                pass
        try:
            self._stream.abort()
            self._stream.start()
        except Exception as e:  # noqa: BLE001
            log.warning("stream restart: %s", e)

    def _synth_loop(self):
        while True:
            item = self._synth_q.get()
            if item.gen != self._gen:
                continue
            try:
                with self._lock:
                    waiting = max(0, self._pending - 1)
                lag = time.time() * 1000 - item.first_seen_ms
                rate = self.rate * catch_up_speed(lag, waiting)
                for sentence in SENTENCE.split(item.text):
                    if item.gen != self._gen:
                        break
                    if not sentence.strip():
                        continue
                    audio, sr = self.engines.synth(sentence, item.voice, rate)
                    item.chunks.put(resample(trim_silence(audio, sr), sr, OUT_RATE))
            except Exception as e:  # noqa: BLE001
                log.exception("synth")
                self._on_error(tr("Ошибка синтеза: {e}", e=explain(e)))
            finally:
                item.chunks.put(None)

    def _play_loop(self):
        while True:
            item = self._play_q.get()
            started = False
            while True:
                chunk = item.chunks.get()
                if chunk is None or item.gen != self._gen:
                    break
                if not started:
                    started = True
                    self._on_start(time.time() * 1000 - item.first_seen_ms)
                try:
                    self._stream.write(chunk.reshape(-1, 1))  # блокирует — это и есть темп
                except Exception as e:  # noqa: BLE001
                    log.warning("write: %s", e)
            with self._lock:
                if item.gen == self._gen:
                    self._pending = max(0, self._pending - 1)

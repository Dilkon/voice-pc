"""Строки субтитров → целые предложения для голоса (HANDOFF §8.5)."""
import re

from .strings import contained_ratio, key

GONE_WAIT_MS = 600
MAX_WAIT_MS = 1500
SENTENCE_END = re.compile(r"[.!?…]+[»\"')]*\s*$")
# «- Реплика» или «Имя:» / «Имя Фамилия:» в начале строки ([^\W\d_] — буква).
NEW_SPEAKER = re.compile(r"^\s*([-–—]|[^\W\d_]+(\s[^\W\d_]+)?:)")


class PhraseJoiner:
    def __init__(self, speak):
        self._speak = speak
        self._buf = ""
        self._first_seen_ms = 0
        self._last_piece = ""
        self._added_ms = 0
        self._gone_ms = -1

    def add(self, text: str, first_seen_ms: int, now_ms: int):
        if not text.strip():
            return
        if self._buf and NEW_SPEAKER.search(text):
            self.flush()
        if not self._buf:
            self._first_seen_ms = first_seen_ms
        else:
            self._buf += " "
        self._buf += text.strip()
        self._last_piece = text
        self._added_ms = now_ms
        self._gone_ms = -1
        if SENTENCE_END.search(text):
            self.flush()

    def tick(self, visible: list[str], now_ms: int):
        if not self._buf:
            return
        k = key(self._last_piece)
        on_screen = any(k in key(v) or contained_ratio(k, key(v)) >= 0.75 for v in visible)
        if on_screen:
            self._gone_ms = -1
        elif self._gone_ms < 0:
            self._gone_ms = now_ms
        if (self._gone_ms >= 0 and now_ms - self._gone_ms >= GONE_WAIT_MS) or now_ms - self._added_ms >= MAX_WAIT_MS:
            self.flush()

    def flush(self):
        if not self._buf:
            return
        text, self._buf = self._buf, ""
        self._speak(text, self._first_seen_ms)

    def clear(self):
        self._buf = ""

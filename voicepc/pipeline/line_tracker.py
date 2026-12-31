"""Какие строки и когда озвучивать (HANDOFF §8.4)."""
from dataclasses import dataclass, field

from .strings import contained_ratio, key, similarity

SAME_LINE = 0.75
RECENT = 4
GROW_CHARS = 3


@dataclass
class Commit:
    text: str
    first_seen_ms: int


@dataclass
class _Line:
    key: str
    first_seen_ms: int
    done: bool
    votes: dict = field(default_factory=dict)  # порядок вставки = порядок прочтений

    @property
    def seen(self):
        return sum(self.votes.values())

    @property
    def best(self):
        b, n = "", -1
        for t, c in self.votes.items():
            if c >= n:
                b, n = t, c
        return b

    @property
    def ready(self):
        return max(self.votes.values(), default=0) >= 2 or self.seen >= 3

    @property
    def text(self):
        return next(reversed(self.votes)) if self.votes else ""


def _same_line(old: str, new: str) -> bool:
    if similarity(old, new) >= SAME_LINE:
        return True
    if len(old) >= 4 and len(new) > len(old):
        return similarity(old, new[: len(old)]) >= 0.8
    return False


class LineTracker:
    def __init__(self):
        self._screen: list[_Line] = []
        self._recent: list[str] = []

    def on_lines(self, lines: list[str], now_ms: int) -> list[Commit]:
        out: list[Commit] = []
        prev = self._screen
        used = [False] * len(prev)
        nxt = []
        for text in lines:
            k = key(text)
            m = next((i for i, p in enumerate(prev) if not used[i] and _same_line(p.key, k)), -1)
            if m >= 0:
                used[m] = True
                p = prev[m]
                if len(k) > len(p.key) + GROW_CHARS:
                    nxt.append(_Line(k, p.first_seen_ms, False, {text: 1}))
                else:
                    n = p.votes.pop(text, 0)
                    p.votes[text] = n + 1
                    nxt.append(_Line(k, p.first_seen_ms, p.done, p.votes))
            else:
                nxt.append(_Line(k, now_ms, False, {text: 1}))
        for line in nxt:
            if line.ready and not line.done:
                self._commit(line, out)
        self._screen = nxt
        return out

    @property
    def live_line(self) -> str:
        for line in reversed(self._screen):
            if not line.done:
                return line.text
        return ""

    def reset(self):
        self._screen = []
        self._recent = []

    def _commit(self, line: _Line, out: list[Commit]):
        line.done = True
        text = line.best
        k = key(text)
        history = "".join(self._recent)
        if history and contained_ratio(k, history) >= SAME_LINE:
            self._remember(k)
            return
        words = [w for w in text.split(" ") if w.strip()]
        for i in range(1, len(words)):
            sk = key(" ".join(words[i:]))
            if len(sk) >= max(6, len(k) // 2) and contained_ratio(sk, history) >= SAME_LINE:
                self._remember(k)
                return
        for i in range(len(words) - 1, 0, -1):
            pk = key(" ".join(words[:i]))
            if len(pk) >= 6 and contained_ratio(pk, history) >= SAME_LINE:
                text = " ".join(words[i:])
                break
        self._remember(k)
        out.append(Commit(text, line.first_seen_ms))

    def _remember(self, k: str):
        self._recent.append(k)
        while len(self._recent) > RECENT:
            self._recent.pop(0)

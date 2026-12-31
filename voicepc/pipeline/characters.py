"""Персонажи «Имя: реплика»: имя не озвучивается, у каждого свой голос (HANDOFF §8.6)."""
import re
from dataclasses import dataclass
from typing import Optional

from .strings import similarity

CONTINUE_MS = 5000
_L = r"[^\W\d_]"  # буква
NAME = re.compile(r"^\s*([A-ZА-ЯЁІЇЄҐ](?:" + _L + r"|['’-])*(?:\s+[A-ZА-ЯЁІЇЄҐ](?:" + _L + r"|['’-])*){0,2})\s*:\s*(.+)$")
MALE_A = {"никита", "илья", "фома", "кузьма", "лука", "микола", "мыкола", "сава"}


@dataclass(frozen=True)
class CharLine:
    name: Optional[str]
    text: str


@dataclass(frozen=True)
class Voice:
    id: str
    pitch_st: int = 0


def _name_key(n: str) -> str:
    return n.lower().replace("ё", "е")


def split(text: str) -> CharLine:
    m = NAME.search(text)
    return CharLine(m.group(1), m.group(2)) if m else CharLine(None, text)


def is_female(name: str) -> bool:
    first = _name_key(name).split(" ")[0]
    return first.endswith(("а", "я", "a")) and first not in MALE_A


class Characters:
    def __init__(self):
        self._assigned: dict[str, Voice] = {}
        self._last_name: Optional[str] = None
        self._last_ms = 0

    def voice_for(self, line: CharLine, male: list[Voice], female: list[Voice], now_ms: int) -> Optional[Voice]:
        if line.name is not None:
            n = _name_key(line.name)
            name = next((k for k in self._assigned if similarity(k, n) >= 0.75), n)
        else:
            name = self._last_name if now_ms - self._last_ms < CONTINUE_MS and not line.text.startswith("-") else None
        self._last_ms = now_ms
        self._last_name = name
        if name is None:
            return None
        if name not in self._assigned:
            pool = female if is_female(name) else male
            used = set(self._assigned.values())
            voice = next((p for p in pool if p not in used), None) or pool[len(self._assigned) % len(pool)]
            self._assigned[name] = voice
        return self._assigned[name]

    def reset(self):
        self._assigned.clear()
        self._last_name = None

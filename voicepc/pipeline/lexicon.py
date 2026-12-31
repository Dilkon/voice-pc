"""Исправление ошибок OCR по частотному словарю: только похожие буквы (HANDOFF §8.3)."""
from pathlib import Path
from typing import Optional

MUCH_MORE_FREQUENT = 8

CONFUSABLE = {
    "й": ["ї", "і", "ії"], "ї": ["й", "і", "ії"], "і": ["ї", "и", "й"],
    "и": ["і", "й"], "е": ["є", "с", "ё"], "є": ["е"],
    "ё": ["е"], "ь": ["ъ", "ы"], "ъ": ["ь"], "ы": ["ь"],
    "ш": ["щ"], "щ": ["ш"], "п": ["н", "л"], "н": ["п", "и"],
    "л": ["п"], "з": ["э"], "э": ["з", "є"], "ц": ["и"],
    "r": ["г"], "i": ["і"], "e": ["е"], "o": ["о"],
    "a": ["а"], "c": ["с"], "p": ["р"], "x": ["х"],
    "y": ["у"], "k": ["к"], "m": ["м"],
}


def read_ranks(text: str) -> dict[str, int]:
    rank: dict[str, int] = {}
    for i, line in enumerate(text.splitlines()):
        w = line.split(" ", 1)[0].lower().replace("’", "'")
        if w and w not in rank:
            rank[w] = i
    return rank


def lexicon_file(lang: str) -> str:
    return {"ukr": "uk.txt", "eng": "en.txt"}.get(lang, "ru.txt")


def neighbour(lang: str) -> Optional[str]:
    return {"ukr": "rus", "rus": "ukr"}.get(lang)


def _variants(w: str) -> list[str]:
    out = []
    for i, ch in enumerate(w):
        for s in CONFUSABLE.get(ch, ()):
            out.append(w[:i] + s + w[i + 1:])
    for pair in ("ii", "іі", "ії", "її"):
        idx = w.find(pair)
        while idx >= 0:
            out.append(w[:idx] + "ї" + w[idx + 2:])
            out.append(w[:idx] + "ії" + w[idx + 2:])
            idx = w.find(pair, idx + 1)
    return out


def _match_case(original: str, fixed: str) -> str:
    if len(original) > 1 and all(not c.isalpha() or c.isupper() for c in original):
        return fixed.upper()
    if original[0].isupper():
        return fixed[:1].upper() + fixed[1:]
    return fixed


def _min_by(xs):
    best = None
    for x in xs:
        if best is None or x[1] < best[1]:
            best = x
    return best


class Lexicon:
    def __init__(self, rank: dict[str, int], foreign: Optional[dict[str, int]] = None):
        self.rank = rank
        self.foreign = foreign

    @staticmethod
    def load(lang: str, folder: Path) -> "Lexicon":
        read = lambda l: read_ranks((folder / lexicon_file(l)).read_text(encoding="utf-8"))
        n = neighbour(lang)
        return Lexicon(read(lang), read(n) if n else None)

    def correct_line(self, line: str) -> str:
        return " ".join(self._correct_token(t) for t in line.split(" "))

    def _correct_token(self, token: str) -> str:
        idx = [i for i, c in enumerate(token) if c.isalpha()]
        if not idx or idx[-1] <= idx[0]:
            return token
        start, end = idx[0], idx[-1]
        core = token[start:end + 1]
        if any(not c.isalpha() and c not in "'’-" for c in core):
            return token
        return token[:start] + self.correct_word(core) + token[end + 1:]

    def correct_word(self, word: str) -> str:
        lower = word.lower().replace("’", "'")
        if len(lower) < 2:
            return word
        rank, foreign = self.rank, self.foreign
        own = rank.get(lower)
        if own is not None:
            variants = [(v, rank[v]) for v in _variants(lower) if v in rank]
            native = None
            fr = foreign.get(lower) if foreign is not None else None
            if foreign is not None and fr is not None and fr < own:
                native = _min_by(v for v in variants if v[0] not in foreign)
            better = native or _min_by(v for v in variants if v[1] * MUCH_MORE_FREQUENT < own)
            return _match_case(word, better[0]) if better else word

        best, best_rank = None, float("inf")

        def consider(c):
            nonlocal best, best_rank
            r = rank.get(c)
            if r is None:
                return
            if foreign is not None and c in foreign and foreign[c] < r:
                return
            if r < best_rank:
                best, best_rank = c, r

        singles = _variants(lower)
        for v in singles:
            consider(v)
        if best is None:
            for v in singles:
                for c in _variants(v):
                    consider(c)
        return word if best is None else _match_case(word, best)

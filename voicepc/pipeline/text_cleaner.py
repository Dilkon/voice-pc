"""Очистка вывода OCR и подготовка текста для голоса (HANDOFF §8.1–8.2)."""
import re

from .strings import is_digit, is_letter_or_digit, similarity

RUS = re.compile(r"[А-Яа-яЁё]")
UKR = re.compile(r"[А-ЩЬЮЯҐЄІЇа-щьюяґєії'’]")
ENG = re.compile(r"[A-Za-z]")
SPACES = re.compile(r"\s+")
# [музыка], [смех], а также обрывки «[музыка» до конца строки и «музыка]» в начале.
BRACKETS = re.compile(r"\[[^\]]*(\]|$)|^\S*\]")
# Метка смены говорящего «>>» (и как OCR её видит: «»», «>»).
SPEAKER_MARK = re.compile(r"[<>]+|^\s*[»«]+")
# Пометки о музыке без скобок (скобки OCR часто теряет).
MUSIC = re.compile(r"\S*(музык|музик|music)\S*", re.IGNORECASE)

ONE_LETTER = {
    "rus": {"а", "в", "и", "к", "о", "с", "у", "я"},
    "ukr": {"а", "в", "і", "й", "о", "у", "з", "я"},
    "eng": {"a", "i"},
}
MUSIC_WORDS = ["музыка", "музика", "music", "аплодисменты", "оплески", "смех", "сміх"]


def _is_music_mark(core: str) -> bool:
    w = core.lower()
    if len(w) < 4:
        return False
    return any(abs(len(m) - len(w)) <= 2 and similarity(m, w) >= 0.7 for m in MUSIC_WORDS)


def _script(lang: str):
    return UKR if lang == "ukr" else ENG if lang == "eng" else RUS


def clean(raw: str, lang: str) -> list[str]:
    """Строки субтитров сверху вниз, без мусора и служебных пометок."""
    script = _script(lang)
    one_letter = ONE_LETTER.get(lang, set())
    out = []
    for line in re.split(r"\r\n|\n|\r", raw):
        line = BRACKETS.sub(" ", line)
        line = SPEAKER_MARK.sub(" ", line)
        line = MUSIC.sub(" ", line)
        kept = []
        for token in SPACES.split(line):
            core = "".join(c for c in token if is_letter_or_digit(c))
            if _is_music_mark(core) or not core:
                continue
            if all(is_digit(c) for c in core):
                kept.append(token)
            elif len(core) == 1:
                if core.lower() in one_letter:
                    kept.append(token)
            elif len(script.findall(core)) >= len(core) * 0.8:
                kept.append(token)
        text = " ".join(kept)
        # От 2 букв: короткие реплики «Но», «Мы» тоже нужны.
        if len(script.findall(text)) >= 2:
            out.append(text)
    return out


def for_speech(text: str) -> str:
    """Текст для голоса: без символов, которые синтез может произнести вслух."""
    out = []
    for token in SPACES.split(text):
        idx = [i for i, c in enumerate(token) if is_letter_or_digit(c)]
        if not idx:
            continue
        first, last = idx[0], idx[-1]
        body = []
        for i in range(first, last + 1):
            c = token[i]
            prev = token[i - 1] if i > 0 else " "
            nxt = token[i + 1] if i + 1 < len(token) else " "
            if is_letter_or_digit(c):
                body.append(c)
            elif c in "'’-" and is_letter_or_digit(prev) and is_letter_or_digit(nxt):
                body.append(c)
            elif c in ".," and is_digit(prev) and is_digit(nxt):
                body.append(c)
        tail = token[last + 1:]
        if "?" in tail:
            end = "?"
        elif "!" in tail:
            end = "!"
        elif tail.count(".") == 1 and "…" not in tail:
            end = "."
        elif any(c in ".,:;…—–" for c in tail):
            end = ","
        else:
            end = ""
        out.append("".join(body) + end)
    return " ".join(out)

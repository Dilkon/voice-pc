"""Общие строковые функции (как Char.isLetter / isDigit / isLetterOrDigit в Kotlin)."""


def is_letter(c: str) -> bool:
    return c.isalpha()


def is_digit(c: str) -> bool:
    return c.isdecimal()


def is_letter_or_digit(c: str) -> bool:
    return c.isalpha() or c.isdecimal()


def key(s: str) -> str:
    """Ключ строки для сравнения: нижний регистр, ё→е, только буквы и цифры."""
    return "".join(c for c in s.lower().replace("ё", "е") if is_letter_or_digit(c))


def levenshtein(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        cur = [i] + [0] * len(b)
        ai = a[i - 1]
        for j in range(1, len(b) + 1):
            cost = 0 if ai == b[j - 1] else 1
            cur[j] = min(cur[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost)
        prev = cur
    return prev[len(b)]


def similarity(a: str, b: str) -> float:
    """Похожесть двух строк 0..1 (по расстоянию Левенштейна)."""
    if not a and not b:
        return 1.0
    return 1.0 - levenshtein(a, b) / max(len(a), len(b))


def contained_ratio(needle: str, hay: str) -> float:
    """Насколько needle нечётко содержится внутри hay (0..1): лучшая нечёткая подстрока."""
    if not needle:
        return 1.0
    if not hay:
        return 0.0
    prev = [0] * (len(hay) + 1)  # начало в hay — бесплатно
    for i in range(1, len(needle) + 1):
        cur = [i] + [0] * len(hay)
        ni = needle[i - 1]
        for j in range(1, len(hay) + 1):
            cost = 0 if ni == hay[j - 1] else 1
            cur[j] = min(cur[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost)
        prev = cur
    return 1.0 - min(prev) / len(needle)

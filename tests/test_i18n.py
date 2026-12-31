"""Перевод интерфейса: у каждой строки tr("…") есть украинский вариант с теми же подстановками."""
import ast
import re
from pathlib import Path

from voicepc import i18n
from voicepc.tts.engines import VOICES

SRC = Path(__file__).resolve().parent.parent / "voicepc"


def used():
    out = {v.label for v in VOICES if v.lang == "ru"}
    for f in SRC.rglob("*.py"):
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "tr" and isinstance(n.args[0], ast.Constant):
                out.add(n.args[0].value)
    return out


def test_every_string_translated():
    assert used() == set(i18n.UK)


def test_placeholders_match():
    for ru, uk in i18n.UK.items():
        assert sorted(re.findall(r"{\w+}", ru)) == sorted(re.findall(r"{\w+}", uk)), ru
        assert not re.search("[ыэъё]", uk.lower()), uk


def test_switch():
    try:
        i18n.set_lang("uk")
        assert i18n.tr("осталось ~{t} с", t=5) == "залишилося ~5 с"
        i18n.set_lang("xx")
        assert i18n.tr("Готово") == "Готово" and i18n.lang() == "ru"
    finally:
        i18n.set_lang("ru")


def test_errors_explained_in_ukrainian():
    import urllib.error
    import zipfile

    from voicepc.errors import UserError, explain
    try:
        i18n.set_lang("uk")
        for e in (urllib.error.URLError("x"), ConnectionResetError(), PermissionError(13, "Access denied", "C:/x"),
                  zipfile.BadZipFile("bad"), MemoryError(), OSError(28, "No space"), RuntimeError("boom")):
            text = explain(e)
            assert re.search("[іїє]", text) and "denied" not in text and "boom" not in text, text
        assert explain(UserError("готово")) == "готово"
    finally:
        i18n.set_lang("ru")

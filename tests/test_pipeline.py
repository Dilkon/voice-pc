"""Эталонные тесты из HANDOFF §12: результаты должны совпадать с Android-версией."""
from pathlib import Path

import pytest

from voicepc.pipeline.characters import Characters, CharLine, Voice, split
from voicepc.pipeline.lexicon import Lexicon
from voicepc.pipeline.line_tracker import LineTracker
from voicepc.pipeline.phrase_joiner import GONE_WAIT_MS, PhraseJoiner
from voicepc.pipeline.text_cleaner import clean, for_speech

LEX = Path(__file__).resolve().parent.parent / "models" / "lexicon"


def test_brackets_and_marks_removed():
    assert clean("[музыка] Затем постепенно вмешиваю\n>> холодное масло [смех]", "rus") == ["Затем постепенно вмешиваю", "холодное масло"]
    assert clean("якого [музика] козаки звали Байдою.", "ukr") == ["якого козаки звали Байдою."]
    assert clean("музмка\nОднією з найвідоміших", "ukr") == ["Однією з найвідоміших"]
    assert clean("Но\nМы\nКуда вы\nМ-м-м", "rus") == ["Но", "Мы", "Куда вы", "М-м-м"]


def test_speech_text_has_no_symbols():
    assert for_speech("Кратос: «Останови этот вагон.»") == "Кратос, Останови этот вагон."
    assert for_speech("Я не знаю... куда он ушёл?!") == "Я не знаю, куда он ушёл?"
    assert for_speech("* М-м-м *") == "М-м-м"
    assert for_speech("Пора — 3.5 часа / #") == "Пора 3.5 часа"
    assert for_speech(". . … —") == ""


def spoken(frames):
    t = LineTracker()
    return [c.text for i, lines in enumerate(frames) for c in t.on_lines(lines, i * 100)]


def test_short_phrases_spoken_immediately():
    assert spoken([["Но."], ["Но."], [], ["Мы"], ["Мы"], ["Куда вы"], ["Куда вы"], ["М-м-м"], ["М-м-м"], ["М-м-м"]]) == ["Но.", "Мы", "Куда вы", "М-м-м"]


def test_two_line_phrase():
    assert spoken([["Где ты был вчера?"], ["Где ты был вчера?"], [], ["Я ходил", "в магазин за хлебом."], ["Я ходил", "в магазин за хлебом."]]) == \
        ["Где ты был вчера?", "Я ходил", "в магазин за хлебом."]


def test_ocr_jitter_does_not_repeat():
    assert spoken([
        ["У Києві зібралася Центральна Рада,"], ["У Києві зібралася Центральна Рада,"],
        ["У Кмєві зібралася Центральна Рада,"], ["зібралася Центральна Рада,"], ["У Києві зібралася Центрально Рада,"],
    ]) == ["У Києві зібралася Центральна Рада,"]


def test_disagreeing_reads_resolved_by_majority():
    assert spoken([["Атрей: Отец"], ["Атрей: Стец"], ["Атрей: Отец"], ["Атрей: Отец"]]) == ["Атрей: Отец"]


def test_typewriter_line_speaks_only_new_part():
    assert spoken([["Я не знаю,"], ["Я не знаю,"], ["Я не знаю, куда он ушёл."], ["Я не знаю, куда он ушёл."]]) == ["Я не знаю,", "куда он ушёл."]


def joiner():
    out = []
    return out, PhraseJoiner(lambda t, _: out.append(t))


def test_two_lines_one_sentence():
    out, j = joiner()
    j.add("Чего? Да ты в жизни", 0, 0)
    j.add("не сможешь перепрыгнуть.", 0, 0)
    assert out == ["Чего? Да ты в жизни не сможешь перепрыгнуть."]


def test_sentence_continues_on_next_screen():
    out, j = joiner()
    j.add("Я не знаю, куда он ушёл", 0, 0)
    j.tick(["Я не знаю, куда он ушёл"], 1000)
    j.tick([], 1100)
    j.tick([], 1400)
    assert out == []
    j.add("и когда вернётся.", 0, 1500)
    assert out == ["Я не знаю, куда он ушёл и когда вернётся."]


def test_unfinished_line_spoken_when_gone():
    out, j = joiner()
    j.add("Атрей: Отец", 0, 0)
    j.tick([], 100)
    j.tick([], 100 + GONE_WAIT_MS)
    assert out == ["Атрей: Отец"]


def test_new_speaker_starts_new_phrase():
    out, j = joiner()
    j.add("Кратос: Стой", 0, 0)
    j.add("Атрей: Почему?", 0, 0)
    assert out == ["Кратос: Стой", "Атрей: Почему?"]


def test_name_is_not_spoken():
    assert split("Кратос: Останови этот вагон.") == CharLine("Кратос", "Останови этот вагон.")
    assert split("Атрей:Отец!") == CharLine("Атрей", "Отец!")
    assert split("Чего? Да ты в жизни") == CharLine(None, "Чего? Да ты в жизни")
    assert split("в 10:30 утра") == CharLine(None, "в 10:30 утра")


def test_each_character_keeps_own_voice():
    male = [Voice("M", 0), Voice("M", -3), Voice("M", 3)]
    female = [Voice("F", 0), Voice("F2", 0)]
    c = Characters()
    v = lambda line, t: c.voice_for(split(line), male, female, t)
    kratos = v("Кратос: Стой.", 0)
    atreus = v("Атрей: Почему?", 1000)
    freya = v("Фрейя: Сюда!", 2000)
    assert kratos != atreus
    assert freya.id == "F"
    assert v("Кратос: Иди.", 3000) == kratos
    assert v("Атреи: Хорошо.", 4000) == atreus
    assert v("и ещё кое-что.", 5000) == atreus
    assert v("Голос за кадром.", 20000) is None


@pytest.fixture(scope="module")
def uk():
    return Lexicon.load("ukr", LEX)


@pytest.fixture(scope="module")
def ru():
    return Lexicon.load("rus", LEX)


def test_ukrainian_paddle_confusions_fixed(uk):
    assert uk.correct_line("Імперй, які пізніше казали, що такой") == "Імперії, які пізніше казали, що такої"
    assert uk.correct_line("мови немае. давно зникли з карти") == "мови немає. давно зникли з карти"


def test_unknown_names_kept(uk):
    assert uk.correct_line("Богдан Хмельницький") == "Богдан Хмельницький"
    assert uk.correct_line("Вишневецький,") == "Вишневецький,"


@pytest.mark.parametrize("s", [
    "Восени в урочищі Сандармох за кілька днів розстріляли десятки відомих українських письменників і митців.",
    "Через п'ять років не стало вже самого Радянського Союзу.",
    "У Києві зібралася Центральна Рада, а в січні 1918 Україна проголосила незалежність.",
    "якого козаки звали Байдою.",
    "Загалом Україна втратила у війні від восьми до десяти мільйонів людей.",
    "Імперії, які пізніше казали, що такої мови немає, давно зникли з карти.",
    "А в квітні вибухнув реактор Чорнобильської станції. Кілька днів радянська влада мовчала.",
])
def test_correct_ukrainian_not_changed(uk, s):
    assert uk.correct_line(s) == s


@pytest.mark.parametrize("s", [
    "Поэтому сделаем с багетом, у которого достаточно плотную корочку.",
    "сложно делать, потому что это эмульсия из сливочного масла,",
    "Где ты был вчера? Я ходил в магазин за хлебом.",
    "сливочного масла,", "эмульсия", "остаётся",
])
def test_correct_russian_not_changed(ru, s):
    assert ru.correct_line(s) == s

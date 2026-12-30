"""Marks, clauses, numbers and memory: what is drawn, what is spoken and what is kept."""

import random

import pytest

from muthis.v6.clauses import ClauseCutter
from muthis.v6.marks import Look, Mark, MarkReader, Say
from muthis.v6.memory import Memory
from muthis.v6.numbers import speak_numbers


def read(text, sizes=None):
    reader, pieces, i = MarkReader(), [], 0
    while i < len(text):
        step = sizes() if sizes else len(text)
        pieces += reader.feed(text[i:i + step])
        i += step
    pieces += reader.finish()
    return pieces, "".join(p.text for p in pieces if isinstance(p, Say))


ANSWER = 'شوف [[circle e12]] الزر، [[underline "pritn"]] وهنا [[arrow e12|اضغط هنا]] و [[point 640,360]] تمام.'


def test_the_four_forms_of_a_mark():
    pieces, spoken = read(ANSWER)
    marks = [p for p in pieces if isinstance(p, Mark)]
    assert [(m.kind, m.element, m.text, m.xy, m.note) for m in marks] == [
        ("circle", 12, "", None, ""), ("underline", None, "pritn", None, ""), ("arrow", 12, "", None, "اضغط هنا"),
        ("point", None, "", (640, 360), "")]
    assert "[" not in spoken and "12" not in spoken


def test_any_cutting_of_the_stream_reads_the_same():
    whole, spoken = read(ANSWER)
    rng = random.Random(6)
    for _ in range(200):
        pieces, again = read(ANSWER, lambda: rng.randint(1, 7))
        assert again == spoken and [p for p in pieces if not isinstance(p, Say)] == [p for p in whole if not isinstance(p, Say)]


@pytest.mark.parametrize("broken", ["[[circle]]", "[[dance 4]]", '[[circle "]]', "[[]]", "[[circle 1,2,3,4,5]]", "[[circle 14]]", "[[circle #3000]]", "[[circle eN]]", "[[set {bad]]"])
def test_a_broken_mark_is_ignored_and_the_words_around_it_stay(broken):
    pieces, spoken = read(f"قبل {broken} بعد")
    assert all(isinstance(p, Say) for p in pieces) and spoken.split() == ["قبل", "بعد"]


def test_a_mark_that_never_closes_is_not_spoken():
    _, spoken = read("الزر هنا [[circle 1")
    assert spoken.strip() == "الزر هنا"


def test_a_new_look_is_read_like_a_mark_and_no_scene_word_is_spoken():
    pieces, spoken = read('خلني أغيّرها [[open circuit {"R1":1000}]] و [[set {"style":"xray","a":[[1,2]]}]] و [[undo]] تم.')
    assert [p.values for p in pieces if isinstance(p, Look)] == [{"style": "xray", "a": [[1, 2]]}]
    assert not {"xray", "open", "undo", "circuit"} & set(spoken.split())


def cut(*parts):
    cutter, out = ClauseCutter(), []
    for part in parts:
        out += cutter.feed(part)
    return out, cutter.finish()


def test_the_first_clause_ends_at_an_arabic_comma_without_waiting():
    assert cut("كتبت الاسم غلط،") == (["كتبت الاسم غلط،"], [])


def test_dots_inside_numbers_and_names_do_not_cut():
    out, rest = cut("نزّل 3.", "13 من python.org ثم شغّل main.py. وبعدها جرّب.")
    assert out == ["نزّل 3.13 من python.org ثم شغّل main.py."] and rest == ["وبعدها جرّب."]


def test_nothing_is_lost_or_doubled_when_cutting():
    text = "أول شي، افتح الإعدادات! وبعدها النظام؟! ثم اللغة. وخلاص"
    out, rest = cut(*text)
    assert "".join("".join(out + rest).split()).replace("!", "") == "".join(text.split()).replace("!", "")


@pytest.mark.parametrize("written, spoken", [
    ("عندك 3 ملفات", "عندك ثلاث ملفات"), ("السطر 12", "السطر اثنا عشر"), ("بايثون 3.14", "بايثون ثلاثة نقطة أربعة عشر"),
    ("٢٠٢٦", None), ("50%", None), ("بدون أرقام", "بدون أرقام")])
def test_digits_become_words_for_the_voice(written, spoken):
    result = speak_numbers(written)
    assert not any(c.isdigit() for c in result)
    if spoken:
        assert result == spoken


def test_memory_keeps_eight_turns_and_marks_a_cut_one():
    memory = Memory()
    for n in range(10):
        memory.add(f"سؤال {n}", f"جواب {n}", cut=n == 9)
    messages = memory.messages()
    assert len(messages) == 16 and messages[0] == ("user", "سؤال 2") and messages[-1] == ("assistant", "جواب 9 [cut]")


@pytest.mark.parametrize("written, spoken", [
    ("آخر إصدار هو **Debian 13 «Trixie»**، ونواته `6.18`.", "آخر إصدار هو Debian 13 «Trixie»، ونواته 6.18."),
    ("## العنوان", "العنوان"), ("- أول شي", "أول شي"),
    ("شوف [صفحة بايثون](https://python.org/x) الحين.", "شوف صفحة بايثون الحين."),
    ("الرابط https://python.org/a?b=1 موجود.", "الرابط موجود."),
    ("الناتج 6 * 7 يساوي 42.", "الناتج 6 * 7 يساوي 42."), ("ملف snake_case.py تمام.", "ملف snake_case.py تمام."),
    (r"الجهد \(V_A=8\text{ V}\) تمام.", "الجهد VA=8 V تمام."), (r"افتح C:\Temp\my_file.txt الحين.", r"افتح C:\Temp\my_file.txt الحين.")])
def test_written_markup_never_reaches_the_voice(written, spoken):
    cutter = ClauseCutter()
    pieces = [piece for c in written for piece in cutter.feed(c)] + cutter.finish()
    assert " ".join(pieces) == spoken

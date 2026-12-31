"""What stands on the screen: where it comes from, which line failed, and what never gets there."""

import base64
import io
from types import SimpleNamespace

import pytest

from muthis.v6 import contract
from muthis.v6.moves import move
from muthis.v6.results import Results, changed_lines, draw_again, failed_line, read_table, window

HIS = "import math\n\ndef area(r):\n    return math.pi * r ** 2\n\npritn(area(2))\n"
TRACE = 'Traceback (most recent call last):\n  File "/work/main.py", line 6, in <module>\n    pritn(area(2))\n    ^^^^^\nNameError: name \'pritn\' is not defined\n'


class Stage:
    """Checks every message like the real door does."""
    stage_ready, draws_results = True, True

    def __init__(self):
        self.shown = []

    def send(self, turn, t, **fields):
        clean, dropped = contract.check(contract.CORE_TO_STAGE, t, fields)
        assert not dropped, dropped
        self.shown.append(clean)
        return turn == 1


def ended(code=0, out="", err="", timed_out=False, ms=740, made=()):
    return SimpleNamespace(exit_code=code, stdout_tail=out, stderr_tail=err, timed_out=timed_out, ms=ms, made=made, note_ar=None)


def shelf():
    stage = Stage()
    return stage, Results(stage).of(1)


def test_a_run_shows_the_code_the_output_and_the_line_that_failed():
    stage, mine = shelf()
    number = mine.run(ended(1, "", TRACE), code=HIS, title="area.py", main="main.py")
    shown = stage.shown[0]
    assert number == shown["id"] and (shown["origin"], shown["title"], shown["ms"]) == ("executed", "area.py", 740)
    assert shown["body"]["marks"] == [6] and shown["body"]["exit"] == 1 and shown["body"]["from"] == 1
    assert 'File "area.py", line 6' in shown["body"]["err"] and "/work" not in shown["body"]["err"]


def test_a_changed_copy_stands_beside_the_first_one_and_says_so():
    stage, mine = shelf()
    first = mine.run(ended(1, "", TRACE), code=HIS, title="area.py", main="main.py")
    mine.run(ended(0, "12.57\n"), code=HIS.replace("pritn", "print"), title="area.py", main="main.py", before=HIS, his=True, of=first)
    copy = stage.shown[1]
    assert copy["of"] == first and copy["body"]["marks"] == [6] and copy["note"] == "نسخة معدّلة، ملفك ما تغيّر"


def test_nothing_ran_is_never_called_executed():
    stage, mine = shelf()
    mine.nothing_ran("area.py", "not running", code=HIS)
    assert mine.run(ended(None), code=HIS, title="area.py", main="main.py") == 0
    assert [(s["origin"], s["note"]) for s in stage.shown] == [("failed", "not running")] and "exit" not in stage.shown[0]["body"]


@pytest.mark.parametrize("language, text, kind, origin", [
    ("python", "def median(x):\n    return sorted(x)[len(x) // 2]", "code", "generated"), ("output", "12.57", "code", "predicted"),
    ("", "| R | I |\n|---|---|\n| 2 Ω | 6 A |", "table", "generated"), ("csv", "R,I\n2,6", "table", "generated"), ("", "a | b", "code", "generated")])
def test_what_the_model_wrote_never_looks_like_a_run(language, text, kind, origin):
    stage, mine = shelf()
    mine.written(language, text, say=2)
    assert (stage.shown[0]["kind"], stage.shown[0]["origin"], stage.shown[0]["say"]) == (kind, origin, 2)
    if kind == "table":
        assert stage.shown[0]["body"]["head"] == ["R", "I"] and len(stage.shown[0]["body"]["rows"]) == 1


def picture(size=(400, 300), kind="PNG", **more):
    from PIL import Image
    out = io.BytesIO()
    Image.effect_noise(size, 90).convert("RGB").save(out, kind, **more)
    return out.getvalue()


async def test_pictures_and_a_table_come_back_and_the_rest_is_only_named():
    from muthis.v6.sandbox import Made
    stage, mine = shelf()
    files = [Made(f"fig{n}.png", 1, picture()) for n in range(1, 5)] + [Made("bad.png", 1, b"\x89PNG no picture"), Made("t.csv", 1, b"a;b\n1;2\n"), Made("model.bin", 9)]
    assert await mine.made(files) == ["fig1.png", "fig2.png", "fig3.png", "t.csv"]
    assert [s["kind"] for s in stage.shown] == ["image"] * 3 + ["table", "table"]
    left = [row[0] for row in stage.shown[-1]["body"]["rows"]]
    assert left[0].startswith("fig4.png (") and left[1].startswith("bad.png (") and left[2] == "model.bin"


def test_a_picture_is_drawn_again_smaller_and_without_its_secrets():
    from PIL import Image
    body, why = draw_again(picture((3000, 1500), "JPEG", comment=b"secret place"))
    data = base64.b64decode(body["data"])
    assert not why and (body["w"], body["h"]) == (1600, 800) and len(data) <= 500 * 1024 and b"secret place" not in data
    assert contract.picture(body["data"]) and Image.open(io.BytesIO(data)).format == "WEBP"


def test_a_picture_that_is_a_bomb_is_refused_before_it_is_opened():
    import struct
    import zlib

    def chunk(name, data):
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))
    bomb = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 30000, 30000, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(b"")) + chunk(b"IEND", b"")
    assert draw_again(bomb)[0] is None


def test_long_things_keep_the_part_that_matters():
    code = "\n".join(f"value_{n} = {n}  # a line of a long file" for n in range(1, 2001))
    part = window(code, [1500])
    assert part["marks"] == [1500] and part["from"] > 1 and part["text"].split("\n")[1500 - part["from"]].startswith("value_1500 =") and len(part["text"]) <= 20_000
    stage, mine = shelf()
    mine.run(ended(0, "x" * 9000 + "the end"), code="print(1)", title="a.py", main="main.py")
    assert stage.shown[0]["body"]["out"].endswith("the end")
    body, note = read_table(("a,b\n" + "1,2\n" * 500).encode())
    assert len(body["rows"]) == 60 and "500" in note


@pytest.mark.parametrize("before, now, lines", [("R = 2\nV = 12", "R = 3\nV = 12", [1]), ("a\nb\nc", "a\nc", [2]), ("a", "a\nb\nc", [2, 3]), ("a", "a", [])])
def test_the_changed_lines(before, now, lines):
    assert changed_lines(before, now) == lines


@pytest.mark.parametrize("errors, main, line", [
    (TRACE, "main.py", 6), ('  File "/work/main.py", line 4\n    if x = 3:\nSyntaxError: invalid syntax', "main.py", 4), ("/work/main.sh: line 3: foo: command not found", "main.sh", 3),
    ('  File "/work/main.py", line 2, in <module>\n  File "/usr/local/lib/python3.12/json/__init__.py", line 346, in loads\nJSONDecodeError', "main.py", 2), ("Killed", "main.py", None)])
def test_the_line_that_failed_is_a_line_of_his(errors, main, line):
    assert failed_line(errors, main) == line


# ── he moves by voice ──

GO = {"ابعد عني شوي": "away", "لا تغطي الشاشة": "away", "تعال هنا": "here", "خلك على اليمين": "right", "خلك على اليسار": "left", "خلك فوق": "top", "خلك تحت": "bottom",
      "ارجع مكانك": "home", "اهدأ شوي": "quiet", "خلك طبيعي": "natural", "خلك مرح": "playful", "ابعد شوي.": "away", "تعال جنبي": "here", "روح يمين": "right",
      "خليك على اليسار": "left", "يا مطحس ابعد عني": "away", "ارجع لمكانك": "home", "لا تغطي على الشاشة": "away", "وخّر عني": "away", "خلك هادي شوي": "quiet"}
STAY = ("ابعد السطر الثالث", "تعال هنا وعلّم لي على الزر", "وش اللي على اليمين", "خلك على اليمين واشرح لي الكود", "فوق", "ارجع", "ارجع خطوة", "كمّل", "خله حقيقي", "قرّب الصورة",
        "روح للصفحة الثانية", "لا تغطي السؤال الأول", "وين مكانك", "اهدأ وش صار", "خلك معي", "ابعد الموجة شوي", "ارجع للكود", "شغّل لي هذا الكود", "تعال نحل السؤال", "على اليسار")


def test_twenty_sentences_move_him_and_twenty_go_to_the_model():
    assert len(GO) == len(STAY) == 20
    assert {words: next(iter((move(words) or {"": ""}).values())) for words in GO} == GO
    assert [words for words in STAY if move(words)] == []
    assert all(contract.check(contract.CORE_TO_STAGE, "body", move(words))[1] == [] for words in GO)

"""The model says what, the code finds where."""

import subprocess
import sys

import pytest

from muthis.v6.elements import Element, choose, under
from muthis.v6.locate import find_text, locate
from muthis.v6.marks import parse_mark
from muthis.v6.ocr import Line, Word

ELEMENTS = [Element("button", "Save", (100, 50, 180, 80)), Element("button", "Save as copy", (300, 50, 420, 80))]


def line(*words, y=100):
    return Line(tuple(Word(text, (x, y, x + 10 * len(text), y + 20)) for x, text in words))


LINES = [line((50, "import"), (120, "os")), line((50, 'pritn("area"'), (180, "+"), (200, "total)"), y=140),
         line((50, "total"), (110, "="), (130, "0"), y=180), line((600, "حفظ"), (560, "الملف"), y=220)]


def place(text, mouse=None, **kwargs):
    args = {"elements": ELEMENTS, "lines": LINES, "scale": (1.5, 1.5), "screen": (1920, 1080), "mouse": mouse, **kwargs}
    return locate(parse_mark(text), **args)


def test_an_element_number_is_its_box():
    assert place("circle e2") == (300, 50, 420, 80) and place('circle e2 "Save as copy"') == (300, 50, 420, 80)
    assert place("circle e9") is None


def test_quoted_text_is_found_inside_a_longer_token():
    x1, y1, x2, y2 = place('circle "pritn"')
    assert (x1, y1, y2) == (50, 140, 160) and 95 <= x2 <= 105


def test_repeated_text_takes_the_match_nearest_to_the_models_point_then_the_mouse():
    assert place('underline "total" 40,120')[1] == 180
    assert place('underline "total"', mouse=(230, 150))[1] == 140
    assert place('underline "total"', mouse=(60, 190))[1] == 180


@pytest.mark.parametrize("seen, wanted", [("Tota1", "Total"), ("recelve_data", "receive_data"), ("Settlngs", "Settings")])
def test_a_misread_letter_is_forgiven(seen, wanted):
    assert find_text(wanted, [line((10, seen))])


def test_text_that_is_not_there_is_not_marked():
    assert place('circle "Bluetooth"') is None


def test_raw_coordinates_are_in_the_sent_picture():
    x1, y1, x2, y2 = place("circle 640,360")
    assert ((x1 + x2) / 2, (y1 + y2) / 2) == (960, 540)
    assert place("circle 5000,360") is None


def test_the_smallest_thing_under_the_mouse_is_meant():
    window = Element("window", "all", (0, 0, 1900, 1000))
    assert under((110, 60), [window, *ELEMENTS]).name == "Save"


def test_at_most_eighty_elements_and_no_empty_or_outside_ones():
    many = [Element("button", f"b{i}", (10, i * 9, 60, i * 9 + 8)) for i in range(110)]
    bad = [Element("button", "", (1, 1, 5, 5)), Element("button", "off", (-900, -900, -800, -800))]
    chosen, total = choose(many + bad, (1920, 1080))
    assert total == 110 and len(chosen) == 80 and not {"", "off"} & {e.name for e in chosen}


# ── what the race of 29 December showed ──


async def test_buttons_with_the_same_name_can_be_told_apart():
    """Four rows with a button «Change»: the model must see which one belongs to which row."""
    from muthis.v6.elements import Element
    from fakes import fake_eyes
    frame = await fake_eyes(elements=[Element("button", "Change", (1000, 200, 1100, 240), 1), Element("button", "Save", (100, 300, 200, 340), 1),
                                      Element("button", "Change", (1000, 400, 1100, 440), 1)]).look()
    lines = [line for line in frame.elements_text().split("\n") if line[:1] == "e"]
    places = [frame.to_sent((1050, y)) for y in (220, 420)]
    assert lines == [f'e1 button "Change" {places[0][0]},{places[0][1]}', 'e2 button "Save"', f'e3 button "Change" {places[1][0]},{places[1][1]}']


async def test_a_text_as_big_as_a_terminal_can_be_read_but_is_no_target():
    """Luna marked the whole terminal, a quarter of the screen, three times in five."""
    from muthis.v6.elements import Element
    from fakes import fake_eyes
    frame = await fake_eyes(elements=[Element("button", "Save", (100, 50, 180, 80), 0), Element("text", "NameError: pritn", (200, 400, 1280, 700), 3),
                                      Element("text", "Ready", (100, 702, 180, 718), 3)]).look()
    assert frame.elements_text().split("\n")[-3:] == ['e1 button "Save"', 'text "NameError: pritn"', 'e3 text "Ready"']
    assert 'on text "NameError' in frame.pointer_text((900, 600)) and 'on e1 button' in frame.pointer_text((140, 65))


async def test_without_elements_the_model_is_told_to_mark_by_text():
    from fakes import fake_eyes
    text = (await fake_eyes(elements=[]).look()).elements_text()
    assert text.split("\n")[-1].startswith("none") and "text" in text.split("\n")[-1]


def test_the_prompt_teaches_a_place_beside_quoted_text():
    """Without it «pritn» in the terminal wins over «pritn» in the code, and unread text leaves no mark at all."""
    from muthis.v6.marks import Mark, MarkReader
    from muthis.v6.prompt import SYSTEM
    reader = MarkReader()
    marks = [m for m in reader.feed(SYSTEM) + reader.finish() if isinstance(m, Mark) and m.text]
    assert marks and all(m.xy for m in marks)


# ── what the fifteen code screens of 30 December showed ──


def test_a_word_that_was_not_read_never_moves_the_mark_to_the_same_word_on_another_line():
    """`3000` stood on two lines and only one was read: the mark went to the wrong one."""
    lines = [line((50, "app."), (100, "listen"), y=100), line((50, "log"), (90, "3000"), y=126)]
    assert place('circle "3000" 80,73', lines=lines) == (50, 100, 160, 120), "the statement on the line it pointed at"
    assert place('circle "3000" 40,91', lines=lines) == (90, 126, 130, 146)


def test_a_sign_without_letters_gets_its_statement():
    lines = [line((50, "if"), (80, "age"), (150, "18:"), y=100), line((50, "print"), y=126)]
    assert place('circle "=>" 82,73', lines=lines) == (50, 100, 180, 120)
    assert place('circle "=>" 900,73', lines=lines) == (1328, 88, 1372, 132), "nothing written there: his point stands"


def test_without_a_point_a_word_is_looked_for_everywhere():
    assert place('circle "total"', mouse=(40, 190))[1] == 180


def test_a_statement_that_the_recogniser_cut_into_pieces_is_found_whole():
    from muthis.v6.ocr import joined
    pieces = [line((20, "14")), line((50, "start")), line((50, "limit"), y=126), line((110, "="), (125, "SPEED")), line((190, "+"), (205, "SPED")),
              line((600, "Outline"))]
    whole = joined(pieces)
    assert [ln.text for ln in whole] == ["start = SPEED + SPED"], "the panel beside the code is not a part of it"
    assert place('circle "start = SPEED + SPED" 60,73', lines=pieces + whole) == (50, 100, 245, 120)


def test_the_boxes_are_real_pixels_whoever_starts_first():
    """The first joint run put its mark at 0.8 of the place: the element list was read before anything had told Windows that this
    program knows about the zoom of the screen, and Windows then divides every box by 1.25."""
    program = ("import ctypes\nfrom muthis.v6.elements import ElementReader\nreader = ElementReader(screen=(1920, 1080))\nreader.warm()\n"
               "reader._pool.shutdown(wait=True)\nuser = ctypes.windll.user32\nuser.GetThreadDpiAwarenessContext.restype = ctypes.c_void_p\n"
               "print(user.GetAwarenessFromDpiAwarenessContext(ctypes.c_void_p(user.GetThreadDpiAwarenessContext())))")
    ran = subprocess.run([sys.executable, "-c", program], capture_output=True, text=True, timeout=30)
    assert ran.stdout.strip() == "2", ran.stderr[-300:]

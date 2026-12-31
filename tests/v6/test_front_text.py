"""The file in front of him goes to the model while he still talks, and only when it is certainly that file."""

from types import SimpleNamespace as Bag

import pytest
from fakes import Rig, fake_eyes

from muthis.v6 import front_file, prompt
from muthis.v6.tools import Toolbox

SHORT = "R = 2\nV = 12\ncurrent = V / R\nprint(current)\n"
LONG = "\n".join(f"value_{n} = compute_something({n}, {n + 1})" for n in range(1, 1001))


def box(path):
    return Toolbox(find_file=lambda title, **_: path)


def seen(*lines):
    async def read():
        return [Bag(text=line) for line in lines]
    return read


async def never():
    pytest.fail("a small file whose place is in the title needs no text recognition")


@pytest.fixture
def ohm(tmp_path):
    path = tmp_path / "ohm.py"
    path.write_text(SHORT, encoding="utf-8")
    return path


async def test_a_small_file_goes_whole_with_the_numbers_of_its_lines(ohm):
    text = await box(ohm).front_text(f"{ohm} - Notepad++", never)
    assert text.startswith('FRONT FILE "ohm.py" as saved, lines 1-4 of 4\n1 R = 2\n2 V = 12\n') and text.endswith("4 print(current)")


async def test_another_file_with_the_same_name_is_not_sent(ohm):
    title = "ohm.py - demo - Visual Studio Code"
    assert await box(ohm).front_text(title, seen("import turtle", "turtle.forward(100)", "turtle.left(90)")) == ""
    assert "current = V / R" in await box(ohm).front_text(title, seen("ohm.py", "3 current = V / R", "4 print(current)"))


async def test_a_long_file_goes_as_the_lines_on_the_screen_and_sixty_around(tmp_path):
    path = tmp_path / "long.py"
    path.write_text(LONG, encoding="utf-8")
    text = await box(path).front_text(f"{path} - Notepad++", seen(*LONG.split("\n")[499:530]))
    assert text.startswith('FRONT FILE "long.py" as saved, lines 440-590 of 1000\n440 value_440 =') and len(text) < 16_200
    assert await box(path).front_text(f"{path} - Notepad++", seen("nothing of it")) == "", "where he is was not found, so the model asks for it"


async def test_what_he_has_typed_since_is_said(ohm):
    assert "older than the screen" in await box(ohm).front_text(f"●{ohm} - Notepad++", never)


@pytest.mark.parametrize("name", [".env", "secrets.json", "id_rsa.py"])
async def test_a_file_that_read_file_refuses_is_not_sent_either(tmp_path, name):
    from muthis.file_reader import _blocked_name
    path = tmp_path / name
    path.write_text("KEY = 'SENTINEL'", encoding="utf-8")
    text = await box(path).front_text(f"{path} - Notepad++", seen("KEY = 'SENTINEL'"))
    assert not _blocked_name(name) or text == "", name
    assert name != ".env" or text == ""


async def test_it_can_be_switched_off_and_is_only_for_editors(ohm, monkeypatch):
    assert await box(ohm).front_text("ohm.py.html - Google Chrome", never) == ""
    monkeypatch.setenv("MUTHIS_FRONT_FILE", "0")
    assert await box(ohm).front_text(f"{ohm} - Notepad++", never) == ""


async def test_the_model_has_the_file_before_the_release(ohm, monkeypatch):
    monkeypatch.setattr("muthis.v6.turn.FILE_GRACE_S", 5.0)              # a busy disk is the next test
    rig = Rig(["ناقص شي."], toolbox=box(ohm), eyes=fake_eyes(window=f"{ohm} - Notepad++"))
    await rig.press()
    await rig.until(lambda: rig.brain.turns[0].contexts)
    first = rig.brain.turns[0].contexts[0].text
    assert "3 current = V / R" in first and first.count("FRONT FILE") == 1
    rig.core.release()
    await rig.core.settle()
    assert rig.core.toolbox.session.last_file == ohm, "«شغّل الملف» means this one"


async def test_a_slow_disk_does_not_hold_the_picture_back(ohm):
    import time

    def slow(title, **_):
        time.sleep(0.4)
        return ohm
    rig = Rig(["ناقص شي."], toolbox=Toolbox(find_file=slow), eyes=fake_eyes(window=f"{ohm} - Notepad++"))
    await rig.press(0.3)
    contexts = rig.brain.turns[0].contexts
    assert len(contexts) == 1 and "current = V" not in contexts[0].text
    await rig.until(lambda: len(contexts) == 2)
    assert "current = V" in contexts[1].text
    rig.core.release()
    await rig.core.settle()


def test_lines_are_found_with_their_numbers_and_small_mistakes_of_the_recognition():
    rows = LONG.split("\n")
    assert front_file.on_screen(rows, [f"{n}  {rows[n - 1]}" for n in range(100, 131)]) == (100, 130)
    assert front_file.on_screen(rows, ["File Edit View", rows[4]]) is None
    assert prompt.fixed_characters() <= 5300

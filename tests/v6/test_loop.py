"""The limits of one turn: its time, its tools, and how long an answer may get."""

import asyncio
from types import SimpleNamespace

import pytest
from fakes import Rig, SlowToolbox, ToolCall

from muthis.broker.docs import notes
from muthis.v6 import turn as turn_module
from muthis.v6.tools import Toolbox, TurnView
from muthis.v6.vendors.base import ToolResult


def ask(n, **args):
    return ToolCall(f"c{n}", "search", args or {"query": f"q{n}"})


async def test_after_its_time_the_turn_gets_one_last_request_without_tools(monkeypatch):
    """Five rounds of 45 seconds were possible."""
    monkeypatch.setattr(turn_module, "WORK_LIMIT_S", 0.25)
    rig = Rig([ask(1)], [ask(2)], ["ما لحقت أكمل البحث."], [ask(9)], toolbox=SlowToolbox(delay=0.2))
    await rig.turn()
    thought = rig.brain.turns[0]
    assert thought.final == [False, True] and [r[0][1].status for r in thought.results] == ["ok", "timeout"]
    assert rig.core.memory.last().answered == "ما لحقت أكمل البحث."


async def test_the_same_tool_with_the_same_arguments_runs_once_in_a_turn():
    rig = Rig([ask(1, query="esp32"), ask(2, query="esp32")], [ask(3, query="esp32")], [ask(4, query="esp32 pins")], ["تمام."],
              [ask(5, query="esp32")], ["مرة ثانية."], toolbox=SlowToolbox())
    await rig.turn()
    thought = rig.brain.turns[0]
    assert rig.core.toolbox.finished == 2 and [[r.text for _, r in results] for results in thought.results] == [["ok\nfound"] * 2, ["ok\nfound"], ["ok\nfound"]]
    assert len([c for c in rig.stage.of("tool") if c["state"] == "started"]) == 2
    await rig.turn()
    assert rig.core.toolbox.finished == 3, "a new turn asks again"


async def test_two_steps_back_are_two_steps():
    ran = []

    class Box(Toolbox):
        async def run(self, call, view):
            ran.append(call.args)
            return ToolResult("ok")
    rig = Rig([ToolCall("1", "scene", {"do": "undo"}), ToolCall("2", "scene", {"do": "undo"})], ["رجعت خطوتين."], toolbox=Box())
    await rig.turn()
    assert len(ran) == 2


LONG = [f"هذي الجملة رقم {i} فيها عشر كلمات بالضبط عشان نعدها زين. " for i in range(20)]


@pytest.mark.parametrize("words, sentences", [
    ("وش هذا؟", 8), ("اشرح لي هذا", 20), ("علّمني وش هذا", 20), ("خذ وقتك وقل لي وش هذا", 20), ("كمّل", 20), ("ابحث عنه واشرحه بالتفصيل", 20)])
async def test_an_answer_that_runs_away_ends_with_its_sentence(words, sentences):
    rig = Rig([*LONG, "[[circle e1]] هنا."], ["وبعدها."], transcriber={"words": words}, session={"speed": 400.0})
    await rig.turn()
    last = rig.core.memory.last()
    count = len(last.answered.split("زين.")) - 1
    assert count == sentences and last.cut == (sentences == 8) and (len(rig.stage.of("mark")) == 0) == last.cut
    said = " ".join(f["text"] for f in rig.stage.of("say"))
    assert said.count("زين") == sentences
    if last.cut:
        await rig.turn()
        assert rig.brain.turns[1].history[-1][1].endswith("[cut]"), "«كمّل» goes on from here"


async def test_an_answer_that_is_complete_just_after_the_limit_is_not_cut():
    rig = Rig([*LONG[:8]], transcriber={"words": "وش هذا؟"}, session={"speed": 400.0})
    await rig.turn()
    assert len(rig.core.memory.last().answered.split()) > 80 and not rig.core.memory.last().cut


@pytest.mark.parametrize("note, status, words", [
    (notes.PDF_SCANNED_AR, "no_text", "pictures"), (notes.DOC_EMPTY_AR, "no_text", "no text"), (notes.too_large(900_000, 300_000), "too_big", ""),
    (notes.unsupported(".odt"), "unsupported", ""), (notes.DOC_ENCODER_UNAVAILABLE_AR, "failed", "did not start"), (notes.DOC_READ_FAILED_AR, "failed", "")])
async def test_a_document_that_cannot_be_opened_keeps_its_reason(note, status, words, tmp_path):
    """Every reason was `failed`, so he heard that something broke when his PDF was only a scan."""
    pdf, chips = tmp_path / "scan.pdf", []
    pdf.write_bytes(b"%PDF-1.4")

    class Documents:
        async def open(self, path):
            return SimpleNamespace(ok=False, note_ar=note, text="")

    async def look():
        return None
    box = Toolbox(documents=Documents(), find_file=lambda title, documents=False: pdf)
    view = TurnView(title=lambda: "scan.pdf", look=look, report=lambda **fields: chips.append(fields))
    result = await box.run(ToolCall("1", "ask_document", {"question": "وش فيه؟"}), view)
    assert result.status == status and "scan.pdf" in result.data and words in result.data
    assert chips[-1]["state"] == "failed" and chips[-1]["detail"] == f"scan.pdf · {status}"

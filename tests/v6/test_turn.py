"""The turn: one request, overlapping stages, and nothing after a cancel."""

import asyncio
import time
from types import SimpleNamespace

import pytest
from fakes import Rig, SlowToolbox, ToolCall, fake_eyes

from muthis.v6.tools import Toolbox
from muthis.v6.turn import BUDGET_LINE, MODEL_LINE
from muthis.v6.vendors.base import ModelFailed


async def test_a_pointing_answer_is_one_request_and_the_mark_is_not_spoken():
    rig = Rig(["[[circle e1]] زر الحفظ", " فوق يسار، اضغطه."])
    await rig.turn()
    assert len(rig.brain.turns) == 1 and rig.brain.turns[0].results == []
    assert rig.stage.of("mark") == [{"id": 1, "kind": "circle", "box": [100, 50, 180, 80], "note": "", "say": 1}]
    spoken = " ".join(text for text, _ in rig.sessions[0].fed)
    assert "circle" not in spoken and "[" not in spoken
    assert rig.core.memory.last().answered == "زر الحفظ فوق يسار، اضغطه."


async def test_the_first_clause_is_spoken_before_the_model_has_finished():
    rig = Rig(["كتبت الاسم غلط،", 0.4, " عدّله ويشتغل."])
    await rig.press()
    rig.core.release()
    await rig.until(lambda: rig.sessions[0].fed)
    assert rig.sessions[0].fed[0] == ("كتبت الاسم غلط،", True)
    assert not any("عدّله" in text for kind, text in rig.log if kind == "model")
    await rig.core.settle()


async def test_the_picture_reaches_the_model_while_the_key_is_still_down():
    rig = Rig(["تمام."])
    await rig.press()
    context = rig.brain.turns[0].contexts[0]
    assert context.image and 'e1 button "Save"' in context.text and 'POINTER 140,65 on e1 button "Save"' in context.text
    assert rig.brain.turns[0].asked is None
    rig.core.release()
    await rig.core.settle()
    assert rig.brain.turns[0].asked == "وين زر الحفظ؟"


async def test_audio_is_streamed_to_the_transcriber_of_its_own_hold():
    rig = Rig(["أ ب."], ["ج د."])
    await rig.turn()
    await rig.turn()
    assert [len(t.heard) for t in rig.transcribers] == [32000, 32000]


async def test_a_mark_after_the_voice_started_waits_for_its_sentence():
    rig = Rig(["هذي أول جملة طويلة شوي.", 0.1, " [[circle e2]] وهذي الثانية."], session={"speed": 4.0})
    await rig.turn()
    mark_at = next(at for _, t, _, at in rig.stage.got if t == "mark")
    speaking_at = next(at for _, t, f, at in rig.stage.got if t == "state" and f["value"] == "speaking")
    second = next(f for f in rig.stage.of("say") if f["id"] == 2)
    assert second["at_ms"] > 100
    assert mark_at - speaking_at >= second["at_ms"] / 1000 - 0.05
    assert rig.stage.of("mark")[0]["say"] == 2


async def test_a_mark_with_no_words_after_it_is_still_drawn():
    rig = Rig(["افتح هذا الزر من فوق.", 0.1, "[[circle e2]]"])
    await rig.turn()
    assert [m["say"] for m in rig.stage.of("mark")] == [2] and rig.done[0].live is False


async def test_a_second_request_only_follows_a_tool_and_the_result_is_data():
    rig = Rig([ToolCall("c1", "search", {"query": "python"})], ["آخر إصدار ثلاثة فاصلة أربعة."], toolbox=SlowToolbox())
    await rig.turn()
    (call, result), = rig.brain.turns[0].results[0]
    assert (call.name, result.text) == ("search", "ok\nfound")
    assert [t["state"] for t in rig.stage.of("tool")] == ["started", "finished"]
    assert rig.stage.of("tool")[1]["ms"] >= 0


async def test_a_long_explanation_keeps_its_marks_and_a_runaway_answer_does_not_cover_the_screen():
    rig = Rig(["[[circle e1]] [[circle e2]] [[arrow e3]] " * 6 + "تمام كذا."])
    await rig.turn()
    assert len(rig.stage.of("mark")) == 12


@pytest.mark.parametrize("slow", ["tool", "model", "voice", "transcriber"])
async def test_what_arrives_after_a_cancel_changes_nothing(slow):
    """A slow tool, model, voice or transcriber answers after F9 was pressed again."""
    script = {"tool": [["لحظة خلني أشوف.", ToolCall("c", "search", {"query": "x"})], ["جواب قديم."]],
              "model": [["أول كلمة هنا،", 0.5, " [[circle e1]] جواب قديم."]],
              "voice": [["[[circle e1]] جواب قديم."]], "transcriber": [["[[circle e1]] جواب قديم."]]}[slow]
    rig = Rig(*script, ["جديد."], toolbox=SlowToolbox(delay=0.5 if slow == "tool" else 0),
              session={"open_delay": 0.9} if slow == "voice" else {},
              transcriber={"delay": 0.5} if slow == "transcriber" else {})
    await rig.press()
    rig.core.release()
    await asyncio.sleep(0.25)
    old_thought = rig.brain.turns[0]
    rig.core.press()
    await rig.until(lambda: rig.hub.live == 2)
    before = len([1 for n, *_ in rig.stage.got if n == 1])
    memory = len(rig.core.memory)
    fed = len(rig.sessions[0].fed)
    await asyncio.sleep(0.9)
    assert len([1 for n, *_ in rig.stage.got if n == 1]) == before, "the screen changed"
    assert rig.stage.names(1)[-1] == "turn.cancel"
    assert rig.sessions[0].aborted and len(rig.sessions[0].fed) == fed, "the audio changed"
    assert len(rig.core.memory) == memory, "the memory changed"
    assert old_thought.closed and rig.transcribers[0].aborted
    assert "جواب قديم" not in " ".join(e.answered for e in rig.core.memory._turns)
    if slow == "tool":
        assert rig.core.toolbox.cut == 1 and rig.core.toolbox.finished == 0
    await rig.core.aclose()


async def test_f9_silences_the_voice_within_100_ms():
    rig = Rig(["هذا كلام طويل يحتاج وقت عشان ينقال كامل بدون توقف."], session={"speed": 1.0})
    await rig.press()
    rig.core.release()
    await rig.until(lambda: rig.sessions[0].played_seconds() > 0.1)
    pressed = time.monotonic()
    rig.core.press()
    await rig.until(lambda: rig.sessions[0].aborted)
    assert rig.sessions[0].stopped_at - pressed < 0.1
    await rig.core.aclose()


async def test_a_cut_turn_keeps_his_words_and_only_what_was_heard():
    rig = Rig(["أول جملة قصيرة. وبعدها جملة ثانية طويلة جدا ما راح تنسمع كلها أبدا."], ["كمّلت."], session={"speed": 1.0})
    await rig.press()
    rig.core.release()
    await rig.until(lambda: rig.sessions and rig.sessions[0].played_seconds() > 1.7)
    await rig.turn()
    first = rig.core.memory._turns[0]
    assert first.cut and first.asked == "وين زر الحفظ؟"
    assert first.answered.startswith("أول جملة قصيرة.") and "أبدا" not in first.answered
    history = rig.brain.turns[1].history
    assert history[1] == ("assistant", first.answered + " [cut]")


async def test_a_turn_cut_before_any_word_is_not_lost():
    rig = Rig([1.0, "متأخر."], ["جديد."])
    await rig.press()
    rig.core.release()
    await rig.until(lambda: rig.stage.of("heard"))
    await rig.turn()
    assert rig.brain.turns[1].history == [("user", "وين زر الحفظ؟"), ("assistant", "[cut]")]


async def test_a_tap_only_stops_the_voice():
    rig = Rig(["كلام."], hold=0.1)
    await rig.turn(hold_s=0.05)
    assert rig.brain.turns[0].asked is None and rig.stage.of("heard") == []
    assert rig.stage.of("state")[-1] == {"value": "idle"}


async def test_a_slow_window_tree_never_delays_the_turn():
    rig = Rig(["تمام."], eyes=fake_eyes(delay=1.5))
    await rig.turn()
    context = rig.brain.turns[0].contexts[0]
    assert context.image and context.text.startswith("SCREEN ELEMENTS") and "\nnone" in context.text
    assert rig.done[0].time.after_release("first_token") < 0.5


async def test_no_voice_still_shows_the_answer():
    rig = Rig(["الجواب مكتوب."], session={"fail": "open"})
    await rig.turn()
    assert rig.stage.of("say")[-1]["text"] == "الجواب مكتوب." and rig.core.memory.last().answered == "الجواب مكتوب."


async def test_a_refused_model_is_said_and_the_next_turn_works():
    rig = Rig([ModelFailed("401")], ["رجعنا."])
    await rig.turn()
    assert rig.sessions[0].fed[0][0] == MODEL_LINE and len(rig.core.memory) == 0
    await rig.turn()
    assert rig.core.memory.last().answered == "رجعنا."


async def test_no_request_is_sent_when_the_daily_money_is_spent():
    class Spent:
        def can_afford(self):
            return False
    rig = Rig(["لا"], budget=Spent())
    await rig.turn()
    assert rig.brain.turns[0].asked is None and rig.sessions[0].fed[0][0] == BUDGET_LINE


async def test_the_cost_of_every_turn_is_recorded():
    class Book:
        rows = []

        def can_afford(self):
            return True

        def record_turn(self, row):
            self.rows.append(row.cost_usd)
    rig = Rig([ToolCall("c", "search", {"query": "x"})], ["تم."], budget=Book())
    await rig.turn()
    assert Book.rows == [pytest.approx(0.002)]


async def test_the_timing_line_has_every_stage():
    rig = Rig(["[[circle e1]] أبشر، الزر فوق."])
    await rig.turn()
    line = rig.done[0].time.line()
    for name in ("transcript", "first_token", "first_word", "useful_word", "first_mark", "end", "USD"):
        assert name in line
    at = rig.done[0].time.at
    assert at["useful_word"] > at["first_word"], "an opening is not a useful word"


async def test_the_site_that_he_cites_is_named_once_and_only_when_it_was_not_said():
    rig = Rig([ToolCall("1", "search", {"query": "x"})], ["النسخة 3.15.3 \ue200cite\ue202turn0search0\ue201. ", "وفيها مكتبة جديدة \ue200cite\ue202turn0search0\ue201."],
              [ToolCall("1", "search", {"query": "y"})], ["حسب Python، النسخة 3.15.3 \ue200cite\ue202turn1search0\ue201."], toolbox=Toolbox(search=Found()))
    await rig.turn()
    assert rig.core.memory.last().answered == "النسخة 3.15.3، حسب docs.python.org. وفيها مكتبة جديدة."
    await rig.turn()
    assert rig.core.memory.last().answered == "حسب Python، النسخة 3.15.3."


class Found:
    name, cost_per_query_usd = "tavily", 0.0

    async def search(self, query):
        return SimpleNamespace(ok=True, text_ar="", cost_usd=0.0, results=[SimpleNamespace(title="Python", url="https://docs.python.org/3/", snippet="3.15.3")])

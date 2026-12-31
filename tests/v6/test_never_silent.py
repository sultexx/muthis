"""After F9 is released he always gets an answer, or one short line that says what went wrong."""

import asyncio
import time
from types import SimpleNamespace as Bag

import pytest
from fakes import Rig, SlowToolbox, ToolCall

from muthis.v6 import turn as turn_module
from muthis.v6 import voice as voice_module
from muthis.v6.hearing import NoCredit
from muthis.v6.turn import (CREDIT_LINE, EMPTY_LINE, HEARING_LINE, MAX_CALLS, MODEL_LINE, MONEY_LINE, STOPPED_LINE, UNHEARD_LINE)
from muthis.v6.vendors.base import Meter, ModelFailed, NoMoney, Price, Progress


def spoken(rig, turn=1):
    return [text for text, _ in rig.sessions[turn - 1].fed]


def search(i=0):
    return ToolCall(f"c{i}", "search", {"query": "x"})


@pytest.fixture
def impatient(monkeypatch):
    monkeypatch.setattr(turn_module, "SILENCE_LIMIT_S", 0.3)
    monkeypatch.setattr(turn_module, "HEAR_LIMIT_S", 0.3)
    monkeypatch.setattr(voice_module, "SOUND_LIMIT_S", 0.3)


async def test_a_model_that_never_answers_is_left_and_he_is_told(impatient):
    rig = Rig([60.0, "متأخر."], ["رجعنا."])
    started = time.monotonic()
    await rig.turn()
    assert spoken(rig) == [MODEL_LINE] and time.monotonic() - started < 3
    assert rig.brain.turns[0].closed and len(rig.core.memory) == 0
    await rig.turn()
    assert spoken(rig, 2) == ["رجعنا."]


async def test_an_answer_that_stops_in_the_middle_says_so_and_the_line_is_not_remembered(impatient):
    rig = Rig(["أول جملة هنا.", 60.0, " متأخر."])
    await rig.turn()
    assert spoken(rig) == ["أول جملة هنا.", STOPPED_LINE]
    assert rig.core.memory.last().answered == "أول جملة هنا."


async def test_a_fixed_line_that_is_cut_is_not_remembered_as_his_answer():
    rig = Rig([ModelFailed("x")], ["جديد."], session={"speed": 1.0})
    await rig.press()
    rig.core.release()
    await rig.until(lambda: rig.sessions[0].played_seconds() > 0.8)
    await rig.turn()
    assert rig.brain.turns[1].history == [("user", "وين زر الحفظ؟"), ("assistant", "[cut]")]


async def test_a_long_tool_call_is_not_taken_for_a_hang(impatient):
    working = [step for _ in range(5) for step in (0.15, Progress())]
    rig = Rig([*working, "وصل الجواب."])
    await rig.turn()
    assert spoken(rig) == ["وصل الجواب."]


async def test_a_transcriber_that_hangs_is_left(impatient):
    rig = Rig(["لا"], transcriber={"delay": 60.0})
    await rig.turn()
    assert spoken(rig) == [HEARING_LINE] and rig.brain.turns[0].asked is None


async def test_no_words_heard_is_said():
    rig = Rig(["لا"], transcriber={"words": ""})
    await rig.turn()
    assert spoken(rig) == [UNHEARD_LINE]


async def test_an_empty_account_is_not_called_bad_hearing():
    rig = Rig(["لا"], transcriber={"words": NoCredit()})
    await rig.turn()
    assert spoken(rig) == [CREDIT_LINE] and rig.brain.turns[0].asked is None


@pytest.mark.parametrize("model, ears", [([NoMoney("credit_balance_exhausted")], {}), (["لا"], {"words": NoCredit("credit_balance_exhausted", "OpenAI")})])
async def test_an_empty_openai_account_is_not_called_a_bad_connection(model, ears):
    """On 31 December the account ran out, and he was told to try again in a moment."""
    rig = Rig(model, transcriber=ears)
    await rig.turn()
    assert spoken(rig) == [MONEY_LINE]


@pytest.mark.parametrize("fail", ["open", "silent"])
async def test_without_a_voice_the_answer_or_the_line_is_shown(impatient, fail):
    rig = Rig(["الجواب مكتوب."], [ModelFailed("x")], session={"fail": fail})
    await rig.turn()
    await rig.turn()
    assert rig.stage.of("say", 1)[-1]["text"] == "الجواب مكتوب."
    assert rig.stage.of("say", 2)[-1]["text"] == MODEL_LINE


async def test_the_last_request_has_no_tools_so_the_model_must_answer():
    rig = Rig(*[[ToolCall(f"c{i}", "search", {"query": f"q{i}"})] for i in range(MAX_CALLS - 1)], ["هذا اللي لقيته."], toolbox=SlowToolbox())
    await rig.turn()
    assert rig.brain.turns[0].final == [False] * (MAX_CALLS - 2) + [True]
    assert spoken(rig) == ["هذا اللي لقيته."] and rig.core.toolbox.finished == MAX_CALLS - 1


async def test_an_opening_before_a_tool_is_not_an_answer():
    rig = Rig(["لحظة خلني أشوف.", search()], [0.01], toolbox=SlowToolbox())
    await rig.turn()
    assert spoken(rig) == ["لحظة خلني أشوف.", EMPTY_LINE]


async def test_a_mark_without_words_is_an_answer_and_one_that_is_not_found_is_not():
    rig = Rig(["[[circle e1]]"], ["[[circle e70]]"])
    await rig.turn()
    assert len(rig.stage.of("mark", 1)) == 1 and spoken(rig) == []
    await rig.turn()
    assert rig.stage.of("mark", 2) == [] and spoken(rig, 2) == [EMPTY_LINE]


# ── the money of what was cut ──

async def test_a_search_that_finished_before_the_cut_is_paid_for():
    rows = []
    book = Bag(can_afford=lambda: True, record_turn=lambda row: rows.append(row.cost_usd))

    class Paid(SlowToolbox):
        async def _search_web(self, args, view):
            view.spend(0.008)
            return await super()._search_web(args, view)
    rig = Rig([search()], [60.0], ["جديد."], budget=book, toolbox=Paid())
    await rig.press()
    rig.core.release()
    await rig.until(lambda: rig.brain.turns[0].results)
    rig.core.press()
    await rig.until(lambda: rig.hub.live == 2)
    assert rows[0] == pytest.approx(0.001 + 0.008 + 0.0004)
    await rig.core.aclose()


def test_the_meter_estimates_only_what_the_provider_did_not_report():
    meter = Meter(Price(1.0, 0.1, 1.25, 5.0, "", ""), picture_tokens=1000)
    meter.asked("a" * 4000, [{"type": "input_image", "image_url": "x" * 90_000}])
    assert meter.unreported == pytest.approx(0.002)
    meter.heard("ك" * 200)
    assert meter.unreported == pytest.approx(0.002 + 0.0005)
    meter.reported()
    assert meter.unreported == 0
    meter.asked("a" * 4000)
    meter.asked("a" * 4000)                 # the first one was left for a plain request
    meter.reported()
    assert meter.unreported == pytest.approx(0.001)


async def test_a_refused_request_costs_nothing():
    from muthis.v6.vendors.openai_models import SETTINGS, OpenAIBrain

    class Refused(Exception):
        status_code = 401

    class Manager:
        async def __aenter__(self):
            raise ConnectionError

    async def create(**_):
        raise Refused

    async def close():
        await asyncio.sleep(0)
    client = Bag(responses=Bag(connect=lambda **_: Manager(), create=create), close=close)
    turn = OpenAIBrain(next(iter(SETTINGS.values())), "k", client=client).begin([])
    with pytest.raises(ModelFailed, match="401"):
        [event async for event in turn.ask("وش هذا؟")]
    assert turn.extra_cost == 0
    await turn.close()

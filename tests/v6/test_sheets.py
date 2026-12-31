"""Whole turns: what a tool made stands on the screen before the model has answered, and what he tells the character needs no model."""

import time
from types import SimpleNamespace as Bag

import pytest
from fakes import Rig, SceneStage, ToolCall, fake_eyes

from muthis.v6.tools import Toolbox

OHM = "R = 2\nV = 12\ncurrent = V / R\nprint('I =', current, 'A')"


class Python:
    """Runs the three programs of these tests without Docker."""
    ran: list = []

    def __init__(self, on_active):
        pass

    async def run(self, args):
        Python.ran.append(args["code"])
        code = args["code"]
        if "closed" in code:
            from muthis_plugins.sandbox_exec import runner
            return Bag(exit_code=None, timed_out=False, note_ar=runner.DOCKER_UNAVAILABLE_AR, stdout_tail="", stderr_tail="", ms=0, made=())
        r = 3 if "R = 3" in code else 2
        return Bag(exit_code=0, timed_out=False, note_ar="", stdout_tail=f"I = {12 / r} A\n", stderr_tail="", ms=700, made=())


def call(name, **args):
    return ToolCall(f"c{time.monotonic()}", name, args)


def rig_with_stage(*script, words="شغّل لي هذا الكود", parts=(), **more):
    rig = Rig(*script, transcriber={"words": words}, toolbox=Toolbox(make_runner=Python), **more)
    rig.scenes = SceneStage(rig.hub)
    rig.hub.parts = list(parts)
    return rig


def results(rig):
    return rig.stage.of("result")


async def test_the_result_is_on_the_screen_before_the_model_answers():
    rig = rig_with_stage([call("run_code", code=OHM)], [0.3, "التيار ستة أمبير."])
    rig.hub.result_drawn()
    await rig.press()
    rig.core.release()
    await rig.until(lambda: results(rig))
    assert len(rig.brain.turns[0].results) <= 1 and not rig.core.turn.reply, "the model has said nothing yet"
    await rig.core.settle()
    sheet, = results(rig)
    assert sheet["origin"] == "executed" and sheet["body"]["text"] == OHM and sheet["body"]["out"].strip() == "I = 6.0 A" and sheet["body"]["exit"] == 0
    told = rig.brain.turns[0].results[0][0][1].text
    assert told.rstrip().endswith("shown to him: code, output") and rig.core.turn.reply == "التيار ستة أمبير."


async def test_a_stage_that_shows_no_results_is_not_called_one_that_does():
    rig = rig_with_stage([call("run_code", code=OHM)], ["التيار ستة أمبير."])
    rig.hub.draws_results = False
    await rig.turn()
    assert "shown to him" not in rig.brain.turns[0].results[0][0][1].text
    alone = Rig([call("run_code", code=OHM)], ["التيار ستة أمبير."], toolbox=Toolbox(make_runner=Python))
    await alone.turn()
    assert not alone.stage.of("result") and "shown to him" not in alone.brain.turns[0].results[0][0][1].text


async def test_a_change_runs_beside_the_first_run():
    rig = rig_with_stage([call("run_code", code=OHM)], ["ستة."], [call("run_code", change=[["R = 2", "R = 3"]])], ["صار أربعة."])
    rig.hub.result_drawn()
    await rig.turn()
    await rig.turn()
    first, second = results(rig)
    assert second["of"] == first["id"] and second["body"]["marks"] == [1] and "4.0" in second["body"]["out"] and Python.ran[-1] == OHM.replace("R = 2", "R = 3")


@pytest.mark.parametrize("change, why", [([["12", "24"], ["= ", "=="]], "= "), ([["nothing", "x"]], "nothing"), ("R = 3", "not a list")])
async def test_a_change_that_is_not_clear_is_refused_with_its_reason(change, why):
    rig = rig_with_stage([call("run_code", code=OHM)], ["ستة."], [call("run_code", change=change)], ["ما ضبط."])
    await rig.turn()
    ran = len(Python.ran)
    await rig.turn()
    answer = rig.brain.turns[1].results[0][0][1]
    assert answer.status == "refused" and why in answer.data and len(Python.ran) == ran


async def test_closed_docker_is_a_failed_result_and_never_an_executed_one():
    rig = rig_with_stage([call("run_code", code="closed = 1")], ["Docker مقفل عندك."])
    await rig.turn()
    sheet, = results(rig)
    assert sheet["origin"] == "failed" and sheet["note"] == "not running" and "out" not in sheet["body"]


async def test_what_the_model_writes_between_fences_is_shown_and_never_spoken():
    rig = rig_with_stage(["كتبت لك دالة الوسيط.\n``", "`python\ndef median(v):\n    return sorted(v)[len(v) // 2]\n`", "``\nجرّبها على قائمة أرقام."], words="اكتب لي دالة تحسب الوسيط")
    await rig.turn()
    sheet, = results(rig)
    said = " ".join(text for text, _ in rig.sessions[0].fed)
    assert sheet["origin"] == "generated" and sheet["body"]["text"].startswith("def median(v):") and "def" not in said and "`" not in said
    assert "جربها" in said.replace("ّ", "") and rig.brain.turns[0].results == [], "no other request"


async def test_what_a_program_would_print_is_called_predicted():
    rig = rig_with_stage(["بيطبع ستة أمبير.\n```output\nI = 6.0 A\n```"], words="وش تتوقع يطبع؟ لا تشغله")
    await rig.turn()
    sheet, = results(rig)
    assert sheet["origin"] == "predicted" and sheet["body"] == {"out": "I = 6.0 A"}


async def test_he_moves_the_character_without_a_model_and_without_an_answer():
    rig = rig_with_stage(["ما ينقال"], words="ابعد عني شوي")
    await rig.turn()
    assert rig.stage.of("body") == [{"to": "away"}] and rig.brain.turns[0].asked is None and not rig.sessions[0].fed
    assert rig.core.memory.messages() == [] and rig.stage.names(rig.core.number)[-1] == "state"


async def test_a_longer_sentence_goes_to_the_model():
    rig = rig_with_stage(["تمام."], words="ابعد السطر الثالث")
    await rig.turn()
    assert not rig.stage.of("body") and "ابعد السطر الثالث" in rig.brain.turns[0].asked


async def test_a_saved_model_that_he_names_stands_beside_his_question():
    parts = [{"id": "servo", "names": ["محرك سيرفو", "سيرفو", "servo"]}, {"id": "arm", "names": ["ذراع", "arm"]}]
    rig = rig_with_stage(["تمام."], ["تمام."], words="افتح السيرفو وفكّه", parts=parts)
    await rig.turn()
    asked = rig.brain.turns[0].asked
    assert "SAVED MODEL servo" in asked and "arm" not in asked and asked.endswith("افتح السيرفو وفكّه")
    rig.transcriber_args["words"] = "كم يوم في السنة؟"
    await rig.turn()
    assert "SAVED MODEL" not in rig.brain.turns[1].asked


async def test_a_sheet_stays_when_he_presses_again_and_comes_back_after_a_gap():
    rig = rig_with_stage([call("run_code", code=OHM)], ["ستة."], ["تمام."], eyes=fake_eyes())
    await rig.turn()
    await rig.turn()
    assert not rig.stage.of("result.close") and [t for t, _ in rig.hub.full_state()].count("result") == 1


async def test_a_saved_model_opens_by_its_own_name():
    from muthis.v6 import scenes
    from muthis.v6.hub import Hub
    hub = Hub()
    stage = SceneStage(hub)
    hub.scenes, hub.parts = [{"name": "part", "about": ""}, {"name": "circuit", "about": ""}], [{"id": "servo", "names": ["سيرفو"]}]
    hub.begin(1, cancelled=False)
    result = await scenes.change(hub, 1, {"do": "open", "name": "servo", "set": {"explode": 1}})
    opened = stage.of("scene.open")[0]
    assert result.status == "ok" and opened["scene"] == "part" and opened["set"] == {"id": "servo", "explode": 1}
    assert (await scenes.change(hub, 1, {"do": "open", "name": "السيرفو"})).status == "ok", "by the name that he said"
    assert (await scenes.change(hub, 1, {"do": "open", "name": "arm"})).status == "missing"

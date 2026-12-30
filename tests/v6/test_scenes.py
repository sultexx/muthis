"""The tool `scene`: what the stage made of a change reaches the model before it speaks about it."""

import asyncio
import json

import pytest
from fakes import Recorder, Rig, ToolCall

from muthis.v6 import contract, prompt, scenes
from muthis.v6.hub import Hub


class Stage(Recorder):
    """Answers like stage-3a: one report for every change, numbers forced into 1 to 1,000,000, unknown keys dropped."""

    def __init__(self, hub, delay=0.01, mute=False):
        super().__init__()
        self.hub, self.delay, self.mute, self.state, self.past, self.future = hub, delay, mute, {}, [], []
        hub.receive(contract.Message("hello", {"scenes": [{"name": "circuit", "about": "R1, R2"}, {"name": "engine", "about": ""}]}))
        hub.add(self)

    def deliver(self, t, turn, fields):
        super().deliver(t, turn, fields)
        dropped = []
        if t in ("scene.open", "scene.set"):
            if t == "scene.open":
                self.state = {"R1": 1000, "R2": 4000, "speed": 0}
            else:
                self.past.append(self.state)
            fresh = dict(self.state)
            for key, value in fields.get("set", {}).items():
                if key not in fresh:
                    dropped.append(key)
                    continue
                fresh[key] = min(max(value, 1), 1_000_000) if key != "speed" else value
                if fresh[key] != value:
                    dropped.append(f"{key}: {value} -> {fresh[key]}")
            self.state = fresh
        elif t == "undo" and self.past:
            self.state = self.past.pop()
        elif t not in ("undo", "redo"):
            return
        if not self.mute:
            asyncio.get_running_loop().call_later(self.delay, self.report, turn, dropped)

    def report(self, turn=1, dropped=(), pointing=None):
        self.hub.receive(contract.Message("scene.state", {"scene": self.hub.scene, "state": self.state, "keys": list(self.state), "facts": [
            f"R2={self.state['R2']} ohm", "R2 · المقاومة الثانية · تربط العقدة A بالأرضي."], "pointing": pointing, "dropped": list(dropped)}, turn=turn))


def ready(**kwargs):
    hub = Hub()
    hub.begin(1, cancelled=False)
    return hub, Stage(hub, **kwargs)


async def ask(hub, **args):
    result = await scenes.change(hub, 1, args)
    return result.status, json.loads(result.data) if result.data.startswith("{") else result.data


async def test_the_result_holds_the_new_state_the_facts_and_what_was_not_taken():
    hub, stage = ready()
    assert await ask(hub, do="set", set={"R2": 6}) == ("missing", "no open scene")
    assert (await ask(hub, do="open", name="rocket"))[0] == "missing"
    status, told = await ask(hub, do="open", name="circuit", set={"R2": 6})
    assert status == "ok" and told["state"]["R2"] == 6 and told["facts"][0] == "R2=6 ohm" and "dropped" not in told
    status, told = await ask(hub, do="set", set={"R2": 5_000_000, "C9": 4, "speed": 9})
    assert told["state"]["R2"] == 1_000_000 and told["facts"][0] == "R2=1000000 ohm"
    assert set(told["dropped"]) == {"R2: 5000000 -> 1000000", "C9", "speed: clamped to 4"}


async def test_a_report_about_the_mouse_is_not_taken_for_the_answer():
    hub, stage = ready(delay=0.05)
    await ask(hub, do="open", name="circuit")
    changing = asyncio.ensure_future(ask(hub, do="set", set={"R2": 6}))
    await asyncio.sleep(0)
    old = dict(stage.state)
    stage.state, new = {**old, "R2": 4000}, stage.state
    stage.report(pointing="R1")                                    # he moved the mouse before the change arrived
    stage.state = new
    assert (await changing)[1]["state"]["R2"] == 6


async def test_undo_says_when_there_is_nothing_to_undo(monkeypatch):
    monkeypatch.setattr(scenes, "SAME_S", 0.05)
    hub, _ = ready()
    await ask(hub, do="open", name="circuit")
    assert await ask(hub, do="undo") == ("empty", "nothing to undo")
    await ask(hub, do="set", set={"R2": 6})
    status, told = await ask(hub, do="undo")
    assert status == "ok" and told["state"]["R2"] == 4000


async def test_opening_the_open_scene_changes_it_and_never_starts_it_again():
    hub, stage = ready()
    await ask(hub, do="open", name="circuit")
    status, told = await ask(hub, do="open", name="circuit", set={"R2": 6})
    assert status == "ok" and told["state"]["R2"] == 6 and stage.names().count("scene.open") == 1
    status, said = await ask(hub, do="open", name="circuit")
    assert status == "ok" and said.startswith("it was open already") and '"R2":6' in said, "«شغّل المحرك» came as `open` and looked done"


async def test_a_stage_that_says_nothing_is_a_timeout_and_one_that_dies_ends_the_waiting(monkeypatch):
    monkeypatch.setattr(scenes, "LIMIT_S", 0.1)
    hub, _ = ready(mute=True)
    assert await ask(hub, do="open", name="circuit") == ("timeout", "scene circuit")
    monkeypatch.setattr(scenes, "LIMIT_S", 5)
    waiting = asyncio.ensure_future(ask(hub, do="open", name="engine"))
    await asyncio.sleep(0.02)
    hub.stage_gone()
    assert (await asyncio.wait_for(waiting, 1))[0] == "timeout" and hub._readers == []


@pytest.mark.parametrize("mute, state, detail", [(False, "finished", "circuit"), (True, "failed", "timeout")])
async def test_a_scene_that_loads_has_a_chip_and_a_change_has_none(mute, state, detail, monkeypatch):
    monkeypatch.setattr(scenes, "LIMIT_S", 0.2)
    rig = Rig([ToolCall("1", "scene", {"do": "open", "name": "circuit"}), ToolCall("2", "scene", {"do": "set", "set": {"R2": 6}})], ["تم."])
    Stage(rig.hub, mute=mute)
    await rig.turn()
    chips = rig.stage.of("tool")
    assert [(c["name"], c["state"]) for c in chips] == [("build", "started"), ("build", state)] and chips[-1]["detail"] == detail
    assert rig.brain.turns[0].tools[-1] == "scene"


async def test_what_the_mouse_is_on_inside_the_scene_is_what_this_means():
    rig = Rig(["هذي المقاومة الثانية."])
    stage = Stage(rig.hub)
    rig.hub.scene = "circuit"
    stage.state = {"R2": 4000}
    stage.report(turn=0, pointing="R2")
    await rig.turn()
    asked = rig.brain.turns[0].asked
    assert 'POINTER now on R2 "المقاومة الثانية" in the open scene' in asked and "OPEN SCENE {" in asked
    stage.report(turn=1, pointing=None)
    assert scenes.under_mouse(rig.hub.scene_state) == ""


async def test_a_look_waits_for_its_sentence_and_a_number_never_changes_that_way():
    rig = Rig(['هذا الشكل الأول للدائرة كامل. [[set {"speed":1,"R2":6}]] والحين تتحرك قدامك.'], ["تمام."], session={"speed": 4.0})
    stage = Stage(rig.hub)
    rig.hub.scene = "circuit"
    stage.state = {"R2": 4000, "speed": 0}
    stage.report(turn=0)
    await rig.turn()
    said = [at for _, t, f, at in rig.stage.got if t == "say"]
    changed = [(f, at) for _, t, f, at in rig.stage.got if t == "scene.set"]
    assert [f["set"] for f, _ in changed] == [{"speed": 1}] and changed[0][1] >= said[1] - 0.05
    await rig.turn()
    assert 'refused ["R2"]' in rig.brain.turns[1].asked
    assert prompt.tools(stage=False) == prompt.TOOLS

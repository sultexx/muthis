"""The flight recorder: it says what held the program, and it never holds his words."""

import asyncio
import json
import time

import pytest
from fakes import Rig, SceneStage, SlowToolbox

from muthis.v6 import contract, flight
from muthis.v6.stage_server import _Link
from muthis.v6.vendors.base import ToolCall

PLANTED = "kalimat_sirriyya"


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.delenv(flight.ENV, raising=False)
    monkeypatch.setattr(flight, "GATHER_S", 0.01)
    yield tmp_path / "flight"
    flight.stop()


def lines(home):
    return [json.loads(line) for path in sorted(home.glob("*.jsonl")) for line in path.read_text(encoding="utf-8").splitlines()]


async def test_his_words_the_answer_and_every_name_stay_out_of_the_file(home):
    flight.start(home, model=PLANTED, commit="v6-m2")
    toolbox = SlowToolbox(answer=f"{PLANTED}.com")
    rig = Rig([f"{PLANTED} answer. ", '[[circle "' + PLANTED + '" 100,60|' + PLANTED + "]]", ToolCall("1", "search", {"query": PLANTED})],
              [f"{PLANTED} again."], toolbox=toolbox, transcriber={"words": f"where is {PLANTED}.py"})
    link = _Link(None)
    rig.hub.add(link, stage=True)
    SceneStage(rig.hub)
    await rig.turn()
    rig.hub.send(rig.core.number, "heard", text=PLANTED)
    link.measured(contract.Message("measure", {"name": "stall", "value": 300, "about": f"model scene.open part {PLANTED}"}, turn=1))
    link.measured(contract.Message("measure", {"name": "visible", "value": 12.0, "ref": 1}, turn=1))
    for event, fields in flight.EVENTS.items():                       # every field of every event, with a marked word in it
        flight.note(event, 1, **dict.fromkeys(fields, PLANTED), **{PLANTED: PLANTED})
        flight.note(event, 1, **dict.fromkeys(fields, f"C:\\{PLANTED}\\{PLANTED}.txt"))
    flight.note(PLANTED, 1, ms=5)
    flight.stop()
    text = "".join(path.read_text(encoding="utf-8") for path in home.glob("*"))
    assert PLANTED not in text
    rows = lines(home)
    assert {"press", "sound", "release", "heard", "picture", "request", "tool", "step", "sent", "seen", "over"} <= {r["t"] for r in rows}
    assert next(r for r in rows if r["t"] == "stall")["about"] == "model scene.open part"


async def test_a_turn_can_be_read_again_from_its_lines(home):
    flight.start(home)
    rig = Rig([ToolCall("1", "search", {"query": "x"})], ["تمام، هذا هو الجواب."], toolbox=SlowToolbox(delay=0.05))
    await rig.turn()
    flight.stop()
    import v6_flight
    turn = v6_flight.turns(lines(home))[1]
    assert {"transcript", "first_token", "useful_word", "end"} <= set(turn["steps"])
    assert [(t["name"], t["status"]) for t in turn["tools"]] == [("search", "ok")] and turn["tools"][0]["ms"] >= 45
    assert len(turn["requests"]) == 2 and not turn["over"]["cut"]
    assert "search:ok" in v6_flight.page(lines(home))


def hold_the_loop(seconds):
    end = time.perf_counter() + seconds
    while time.perf_counter() < end:
        sum(range(200))


async def test_a_standstill_names_the_function_that_held_the_loop(home):
    flight.start(home)
    await asyncio.sleep(0.2)
    hold_the_loop(0.3)
    await asyncio.sleep(0.2)
    flight.stop()
    found = [r for r in lines(home) if r["t"] == "stall"]
    assert len(found) == 1 and found[0]["who"] == "core" and 200 <= found[0]["ms"] < 800
    assert "hold_the_loop" in found[0]["where"]


async def test_a_quiet_loop_has_no_standstill_and_one_load(home):
    flight.start(home)
    await asyncio.sleep(0.6)
    flight.stop()
    rows = lines(home)
    assert [r for r in rows if r["t"] == "stall" and not r.get("all_threads")] == []
    assert [set(r) >= {"tasks", "threads"} for r in rows if r["t"] == "load"] == [True]


async def test_an_event_costs_less_than_a_millisecond(home):
    flight.start(home)
    began = time.perf_counter()
    for n in range(5000):
        flight.note("step", 1, name="end", ms=n)
    assert (time.perf_counter() - began) / 5000 < 0.0002


async def test_a_disk_that_refuses_costs_a_warning_and_nothing_else(home, caplog):
    home.parent.mkdir(exist_ok=True)
    home.write_text("a file where the folder should be")
    flight.start(home)
    for _ in range(5):
        flight.note("step", 1, name="end", ms=1)
        await asyncio.sleep(0.03)
    rig = Rig(["تمام."])
    await rig.turn()
    assert rig.core.memory.last().answered == "تمام."
    assert len([r for r in caplog.records if "without the recorder" in r.message]) == 1


async def test_it_can_be_switched_off(home, monkeypatch):
    monkeypatch.setenv(flight.ENV, "0")
    assert flight.start(home) is None
    flight.note("press", 1, loop_ms=1)
    assert not home.exists()


def test_old_and_too_many_records_go(home, monkeypatch):
    import os
    home.mkdir(parents=True)
    monkeypatch.setattr(flight, "KEEP_BYTES", 1000)
    for age, size in ((9, 10), (3, 600), (2, 500), (1, 300)):
        path = home / f"2026-12-0{age}.jsonl"
        path.write_bytes(b"x" * size)
        os.utime(path, (time.time() - age * 86400,) * 2)
    recorder = flight.Recorder(home)
    recorder.close()
    assert sorted(p.name for p in home.glob("2026-12-0*")) == ["2026-12-01.jsonl", "2026-12-02.jsonl"]

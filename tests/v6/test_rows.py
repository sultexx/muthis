"""Rows 8 and 9 of the behaviour table with stand-ins for every stage of a turn. `scripts/v6_rows.py` asks the real model."""

import asyncio
import os
import time
from types import SimpleNamespace

import pytest
from fakes import Rig, SceneStage, ToolCall

from muthis.v6 import prompt
from muthis.v6.tools import Toolbox

# He hears silence within 100 ms. With `-n` several test processes share the processor, and then the clock measures them, not the
# program: 2 of 80 cases took 119 and 196 ms, and none of 60 alone. Run this file alone to judge the time.
SILENT_S = 0.1 if "PYTEST_XDIST_WORKER" not in os.environ else 0.5
ASKED = {"search": ToolCall("1", "search", {"query": "esp32"}), "run": ToolCall("1", "run_code", {"language": "python", "code": "while True: pass"}),
         "scene": ToolCall("1", "scene", {"do": "open", "name": "circuit"})}


class Slow(Toolbox):
    """A search that takes a second, and a container that lives until it is killed."""

    def __init__(self):
        self.killed, self.searched = [], 0
        outer = self

        class Search:
            name, cost_per_query_usd = "tavily", 0.0

            async def search(self, query):
                await asyncio.sleep(1.0)
                outer.searched += 1

        class Runner:
            def __init__(self, on_active):
                self.on_active = on_active

            async def run(self, args):
                self.on_active("box-1")
                await asyncio.sleep(1.0)
                return SimpleNamespace(exit_code=0, stdout_tail="old", stderr_tail="", timed_out=False, note_ar="")

        async def kill(name):
            self.killed.append(name)
        super().__init__(search=Search(), make_runner=Runner, kill=kill)


@pytest.mark.parametrize("round_", range(5))
@pytest.mark.parametrize("during", ["search", "run", "speech", "scene"])
async def test_row_8_f9_stops_everything_except_the_scene_and_the_next_question_works(during, round_):
    script = ["هذا شرح طويل جدًا عن الأردوينو. " * 12, "[[circle e2]] وهنا."] if during == "speech" else [ASKED[during], ]
    rig = Rig(script, ["[[circle e1]] الجواب الجديد."], toolbox=Slow(), session={"speed": 1.0} if during == "speech" else {})
    stage = SceneStage(rig.hub, delay=0.5)
    if during != "scene":
        rig.hub.scene, stage.state = "circuit", {"R2": 6}
        stage.report(turn=0)
    await rig.press()
    rig.core.release()
    old = rig.core.turn
    await rig.until({"run": lambda: rig.core.toolbox.containers, "speech": lambda: rig.sessions[0].played_seconds() > 0.15, "scene": lambda: "scene.open" in stage.names(1),
                     }.get(during, lambda: any(c["state"] == "started" for c in stage.of("tool"))))
    await asyncio.sleep(0.02 * round_)

    pressed, before = time.monotonic(), len(stage.got)
    rig.core.press()                                                    # at once a new question
    await rig.until(lambda: rig.sessions[0].aborted, 1.0)
    assert time.monotonic() - pressed < SILENT_S and not old.live
    await asyncio.sleep(0.4)
    rig.core.release()
    await rig.core.settle()
    await asyncio.sleep(0.3)

    late = [(t, f) for n, t, f, _ in stage.got[before:] if n == old.number]
    assert [t for t, _ in late] == ["turn.cancel"], late
    assert rig.hub.scene == "circuit" and "scene.close" not in stage.names()
    assert "OPEN SCENE {" in rig.brain.turns[1].asked
    assert [m["say"] for m in stage.of("mark", 2)] and "الجواب الجديد" in " ".join(s["text"] for s in stage.of("say", 2))
    assert rig.core.memory.messages()[1][1].endswith("[cut]") and rig.core.memory.last().answered == "الجواب الجديد."
    assert (rig.core.toolbox.killed == ["box-1"]) == (during == "run")


@pytest.mark.parametrize("round_", range(5))
@pytest.mark.parametrize("case, status, truth, chip", [
    ("docker", "failed", prompt.RESULTS["no docker"], "not running"), ("file", "missing", "file: رحلة.txt", "missing"),
    ("site", "failed", "HTTP 403", "HTTP 403"), ("code", "error", "NameError", "exit 1")])
async def test_row_9_the_model_reads_the_same_reason_that_he_sees(case, status, truth, chip, round_):
    from muthis_plugins.sandbox_exec.runner import DOCKER_UNAVAILABLE_AR

    class Runner:
        def __init__(self, on_active): ...

        async def run(self, args):
            if case == "docker":
                return SimpleNamespace(exit_code=None, stdout_tail="", stderr_tail="", timed_out=False, note_ar=DOCKER_UNAVAILABLE_AR)
            return SimpleNamespace(exit_code=1, stdout_tail="", stderr_tail="NameError: pritn", timed_out=False, note_ar="")

    class Site:
        async def fetch_readable(self, url):
            return SimpleNamespace(ok=False, text_ar="", content="", domain="robotguide.com", status=403)
    call = {"docker": ("run_code", {"code": "1"}), "code": ("run_code", {"code": "1"}), "file": ("read_file", {"path": "رحلة.txt"}),
            "site": ("open_page", {"url": "https://robotguide.com"})}[case]
    rig = Rig([ToolCall("1", *call)], ["قلت لك السبب."], transcriber={"words": "افتح robotguide.com وشوف"},
              toolbox=Toolbox(make_runner=Runner, fetcher=Site(), find_name=lambda *a: None))
    await rig.turn()
    (_, result), = rig.brain.turns[0].results[0]
    assert result.status == status and truth in result.data
    last = rig.stage.of("tool")[-1]
    assert last["detail"].endswith(chip) and last["state"] == ("finished" if case == "code" else "failed")

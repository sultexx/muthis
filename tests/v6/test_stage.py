"""The contract with the stage: checks, turn numbers, seq and sync, the local socket."""

import asyncio
import json

import pytest
import websockets
from fakes import Recorder, Rig, ToolCall

from muthis.v6 import contract
from muthis.v6.hub import Hub
from muthis.v6.stage_server import StageServer


def test_unknown_keys_are_dropped_and_numbers_clamped():
    clean, dropped = contract.check(contract.CORE_TO_STAGE, "tool", {
        "id": 1, "name": "search", "state": "started", "ms": -5, "color": "red"})
    assert clean == {"id": 1, "name": "search", "state": "started", "ms": 0} and dropped == ["color"]


@pytest.mark.parametrize("t, fields", [("mark", {"id": 1, "kind": "circle"}), ("state", {"value": "dancing"}),
                                       ("boom", {}), ("mark", {"id": 1, "kind": "circle", "box": [1, 2, 3]})])
def test_a_message_that_cannot_be_used_is_refused(t, fields):
    with pytest.raises(contract.Bad):
        contract.check(contract.CORE_TO_STAGE, t, fields)


def test_no_html_code_or_path_travels():
    clean, _ = contract.check(contract.CORE_TO_STAGE, "tool", {
        "id": 1, "name": "read_file", "state": "finished",
        "detail": r"<img src=x onerror=alert(1)> C:\Users\someone\secret\main.py"})
    assert "<" not in clean["detail"] and "Users" not in clean["detail"] and "main.py" in clean["detail"]


def test_scene_changes_are_clamped_and_the_answer_says_what_was_dropped():
    hub, stage = Hub(), Recorder()
    hub.add(stage)
    hub.begin(1, cancelled=False)
    assert hub.change_look(1, {"style": "xray"}) == [], "without a stage there are no scenes"
    hub.receive(contract.Message("hello", {"scenes": [{"name": "circuit", "about": "a circuit"}]}))
    assert hub.change_look(1, {"style": "xray"}) == ["no open scene"]
    hub.receive(contract.Message("scene.state", {"scene": "circuit", "state": {"R1": 1000}, "keys": ["R1"]}, turn=1))
    dropped = hub.change_look(1, {"speed": 99, "R1": 5, "style": "xray"})
    assert stage.of("scene.set") == [{"scene": "circuit", "set": {"speed": 4, "style": "xray"}}]
    assert any("speed" in d for d in dropped) and "R1" in dropped, "a number changes only through the tool"


def test_both_sides_drop_an_old_turn():
    hub, stage = Hub(), Recorder()
    hub.add(stage)
    hub.begin(1, cancelled=False)
    hub.begin(2, cancelled=True)
    count = len(stage.got)
    assert hub.send(1, "heard", text="old") is False and len(stage.got) == count
    hub.receive(contract.Message("scene.state", {"scene": "x", "state": {}}, turn=1))
    assert hub.scene_state is None


class FakeStage:
    """Connects like milestone 2 will, and answers scene.* with scene.state."""

    def __init__(self, socket):
        self.socket, self.seq, self.got, self.state = socket, 0, [], {}

    async def send(self, t, turn=0, skip=0, **fields):
        self.seq += 1 + skip
        await self.socket.send(json.dumps({"v": 1, "turn": turn, "seq": self.seq, "t": t, **fields}))

    async def run(self):
        async for raw in self.socket:
            message = json.loads(raw)
            self.got.append(message)
            if message["t"] in ("scene.open", "scene.set"):
                self.state.update(message.get("set", {}))
                await self.send("scene.state", message["turn"], scene=message["scene"], state=self.state,
                                keys=["R1", "C1"], facts=["f = 159 Hz"], dropped=[])

    async def until(self, name, count=1):
        for _ in range(300):
            if len([m for m in self.got if m["t"] == name]) >= count:
                return [m for m in self.got if m["t"] == name]
            await asyncio.sleep(0.01)
        raise AssertionError(f"{name} never came")


async def connected(hub):
    server = StageServer(hub)
    await server.start()
    url = server.url
    socket = await websockets.connect(url)
    stage = FakeStage(socket)
    task = asyncio.ensure_future(stage.run())
    return server, url, stage, task


async def test_the_token_works_once_and_only_on_this_computer():
    hub = Hub()
    server, url, stage, task = await connected(hub)
    assert url.startswith("ws://127.0.0.1:")
    for bad in (url, url.split("?")[0], url + "x"):
        with pytest.raises(websockets.InvalidStatus):
            await websockets.connect(bad)
    await stage.socket.close()
    await asyncio.sleep(0.05)
    with pytest.raises(websockets.InvalidStatus):
        await websockets.connect(url)
    again = await websockets.connect(server.url)
    await again.close()
    await server.close()


async def test_a_model_opens_and_changes_a_scene_and_sees_its_state_next_turn():
    rig = Rig([ToolCall("1", "scene", {"do": "open", "name": "circuit", "set": {"R1": 1000}})], ["هذي دائرة بسيطة."],
              ['[[set {"style":"xray"}]] وهذا داخلها.'], ["تمام."])
    server, _, stage, task = await connected(rig.hub)
    await stage.send("hello", scenes=[{"name": "circuit", "about": "an RC circuit"}])
    await asyncio.sleep(0.05)
    await rig.turn()
    assert "circuit: an RC circuit" in rig.brain.turns[0].contexts[-1].text
    assert (await stage.until("scene.open"))[0]["set"] == {"R1": 1000}
    result = rig.brain.turns[0].results[0][0][1]
    assert result.status == "ok" and json.loads(result.data) == {"scene": "circuit", "state": {"R1": 1000}, "facts": ["f = 159 Hz"]}
    assert "first_drawing" in rig.done[0].time.at and rig.brain.turns[0].tools[-1] == "scene"
    await rig.turn()
    assert 'OPEN SCENE {"scene":"circuit","state":{"R1":1000}' in rig.brain.turns[1].asked
    assert (await stage.until("scene.set"))[0]["set"] == {"style": "xray"}
    await stage.send("scene.set", turn=2, scene="circuit", set={"R1": 2000})
    await asyncio.sleep(0.05)
    await rig.turn()
    assert '"R1":2000' in rig.brain.turns[2].asked
    task.cancel()
    await stage.socket.close()
    await server.close()


async def test_scenes_are_never_mentioned_without_a_stage():
    rig = Rig(['[[set {"style":"xray"}]] تمام كذا.'])
    await rig.turn()
    assert "scene" not in rig.brain.turns[0].tools
    assert "SCENES" not in rig.brain.turns[0].contexts[-1].text and "SCENE" not in rig.brain.turns[0].asked
    assert not any(t.startswith("scene.") for t in rig.stage.names())


async def test_a_gap_in_seq_asks_for_sync_and_sync_gets_the_full_state():
    hub = Hub()
    hub.begin(5, cancelled=False)
    hub.send(5, "heard", text="وين الحفظ")
    hub.send(5, "mark", id=1, kind="circle", box=[1, 2, 3, 4])
    server, _, stage, task = await connected(hub)
    assert (await stage.until("mark"))[0]["box"] == [1, 2, 3, 4], "a stage that joins late sees the present"
    assert [m["seq"] for m in stage.got] == list(range(1, len(stage.got) + 1))
    assert {m["turn"] for m in stage.got} == {5}
    await stage.send("setting", skip=3, key="voice", value=1.1)
    await stage.until("sync")
    assert hub.voice == 1.1
    before = len(await stage.until("mark"))
    await stage.send("sync")
    await stage.until("mark", before + 1)
    task.cancel()
    await stage.socket.close()
    await server.close()


async def test_a_scene_that_was_open_is_there_again_after_the_stage_broke():
    """In the endurance run the stage was killed with a circuit open: it came back in two seconds, empty."""
    hub = Hub()
    hub.begin(1, cancelled=False)
    server, _, stage, task = await connected(hub)
    await stage.send("hello", scenes=[{"name": "circuit", "about": ""}])
    await asyncio.sleep(0.05)
    hub.send(1, "scene.open", scene="circuit", set={"R1": 2000})
    await stage.until("scene.open")
    await asyncio.sleep(0.05)
    assert hub.scene == "circuit"
    await stage.socket.close()
    await asyncio.sleep(0.05)
    assert not hub.scene, "while there is no stage nothing is open"
    hub.begin(2, cancelled=False)

    async def opened() -> list:
        """What the next stage is told to open. It never says that the scene came up, and leaves."""
        got = []
        async with websockets.connect(server.url) as socket:
            try:
                while True:
                    got.append(json.loads(await asyncio.wait_for(socket.recv(), 0.1)))
            except TimeoutError:
                pass
        await asyncio.sleep(0.05)
        return [(m["scene"], m["set"]) for m in got if m["t"] == "scene.open"]
    assert await opened() == [("circuit", {"R1": 2000})]
    assert await opened() == [] and not hub.scene, "it broke while the scene was coming up: not a third time"
    task.cancel()
    await server.close()


def test_a_look_for_one_part_travels_from_the_model_to_the_stage_and_back():
    from muthis.v6.marks import Look, MarkReader
    hub, stage = Hub(), Recorder()
    hub.add(stage)
    hub.begin(1, cancelled=False)
    hub.receive(contract.Message("hello", {"scenes": [{"name": "engine", "about": ""}]}))
    hub.receive(contract.Message("scene.state", {"scene": "engine", "state": {}}, turn=1))
    reader = MarkReader()
    pieces = reader.feed('[[set {"look":{"cover":"xray","rotor":"glass"}}]] شف الداخل.') + reader.finish()
    look = next(p for p in pieces if isinstance(p, Look))
    assert hub.change_look(1, look.values) == ["look.rotor"]
    assert stage.of("scene.set") == [{"scene": "engine", "set": {"look": {"cover": "xray"}}}]
    back = contract.unpack('{"v":1,"turn":1,"seq":1,"t":"scene.state","scene":"engine",'
                           '"state":{"style":"real","look":{"cover":"xray"}},"keys":["style"]}')
    assert back.fields["state"]["look"] == {"cover": "xray"} and back.dropped == ()
    hub.receive(back)
    assert hub.scene_state["state"]["look"] == {"cover": "xray"}


def test_an_empty_look_resets_and_a_bad_one_never_does():
    assert contract.scene_values({"look": {}}) == ({"look": {}}, [])
    for bad in ("xray", ["cover"], {"cover": 1}, {"<b>": "xray"}):
        clean, dropped = contract.scene_values({"look": bad})
        assert "look" not in clean and dropped
    assert len(contract.scene_values({"look": {f"p{i}": "ink" for i in range(500)}})[0]["look"]) == 64

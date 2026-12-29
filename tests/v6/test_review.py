"""Found while reading the core on 29 December 2026. Every test here fails on the code of 27 December."""

import asyncio
import time

from fakes import Rig, SlowToolbox, ToolCall
from PIL import Image

from muthis.v6.contract import scene_values
from muthis.v6.elements import ElementReader, RawTree
from muthis.v6.screen import Eyes, thumb
from muthis.v6.turn import MAX_CALLS


def said_or_shown(rig, turn=1):
    """What reached his ears or his eyes as an answer."""
    return [text for text, _ in rig.sessions[turn - 1].fed] + [s["text"] for s in rig.stage.of("say", turn)]


async def test_a_picture_that_comes_late_is_not_prepared_while_the_answer_is_being_read():
    """The preparation and the answer share one socket, so a late one takes events away from the answer."""
    def slow_grab():
        time.sleep(1.3)
        return thumb(Image.new("RGB", (1280, 720), "white"))
    eyes = Eyes(ElementReader(screen=(1280, 720), backend=lambda _: RawTree("w", [], None), mouse=lambda: (1, 1)),
                grab=slow_grab, read_text=False)
    rig = Rig(["أول جملة هنا.", 1.0, " وهذي الثانية."], eyes=eyes)
    late = []
    begin = rig.brain.begin

    def watched(history):
        thought = begin(history)
        prepare = thought.prepare

        def spy(context, *, early=True):
            if early and thought.asked is not None:
                late.append(context)
            prepare(context, early=early)
        thought.prepare = spy
        return thought
    rig.brain.begin = watched
    await rig.turn(hold_s=0.4)
    assert late == []


async def test_a_turn_that_breaks_is_not_silent():
    rig = Rig([RuntimeError("anything unexpected")])
    await rig.turn()
    assert said_or_shown(rig), "he heard nothing and saw nothing"


async def test_an_answer_without_words_is_not_silent():
    """A refusal, an empty reply or a cut output ends without any text."""
    rig = Rig([0.01])
    await rig.turn()
    assert said_or_shown(rig), "he heard nothing and saw nothing"


async def test_a_model_that_only_calls_tools_still_answers():
    calls = [[ToolCall(f"c{i}", "search", {"query": "x"})] for i in range(MAX_CALLS + 1)]
    rig = Rig(*calls, toolbox=SlowToolbox())
    await rig.turn()
    assert said_or_shown(rig), "he heard nothing and saw nothing"


async def test_a_cut_answer_is_still_paid_for():
    """The provider bills a request that was cut. The daily limit must know about it."""
    rows = []

    class Book:
        def can_afford(self):
            return True

        def record_turn(self, row):
            rows.append(row.cost_usd)
    rig = Rig(["أول جملة هنا.", 1.0, " وهذي الثانية."], ["جديد."], budget=Book())
    await rig.press()
    rig.core.release()
    await rig.until(lambda: rig.sessions[0].fed)
    rig.core.press()
    await rig.until(lambda: rig.hub.live == 2)
    assert rows and rows[0] > 0
    await rig.core.aclose()


def test_one_part_can_get_its_own_look():
    """The stage makes one part transparent with a flat map from part names to looks."""
    clean, dropped = scene_values({"look": {"cover": "xray", "rotor": "real"}})
    assert clean == {"look": {"cover": "xray", "rotor": "real"}} and dropped == []
    clean, dropped = scene_values({"look": {"cover": "<b>", "deep": {"a": 1}}})
    assert clean.get("look", {}) == {} and dropped


async def test_a_provider_that_hangs_is_left_within_eight_seconds():
    """The socket accepts the question and never answers. Today the turn waits 30 seconds in silence."""
    from types import SimpleNamespace as Bag

    from muthis.v6.vendors.base import TextDelta
    from muthis.v6.vendors.openai_models import SETTINGS, OpenAIBrain

    class Socket:
        response = Bag(create=lambda **_: asyncio.sleep(0))

        async def recv(self):
            await asyncio.sleep(3600)

    class Manager:
        async def __aenter__(self):
            return Socket()

        async def __aexit__(self, *_):
            pass

    class Stream:
        """The plain request answers at once."""
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            pass

        async def __aiter__(self):
            yield Bag(type="response.output_text.delta", delta="وصلت.")
            yield Bag(type="response.completed", response=Bag(id="r", output=[], usage=None, model="m", status="completed"))

    async def create(**_):
        return Stream()

    async def close():
        pass
    client = Bag(responses=Bag(connect=lambda **_: Manager(), create=create), close=close)
    turn = OpenAIBrain(next(iter(SETTINGS.values())), "k", client=client).begin([])

    async def first():
        async for event in turn.ask("وش هذا؟"):
            if isinstance(event, TextDelta):
                return event.text
    try:
        assert await asyncio.wait_for(first(), 8) == "وصلت."
    finally:
        await turn.close()

"""Slow and quick stand-ins for the microphone, the transcriber, the model, the voice and the screen."""

from __future__ import annotations

import asyncio
import time

from PIL import Image

from muthis.mic import BYTES_PER_SECOND
from muthis.v6 import contract
from muthis.v6.elements import Element, ElementReader, RawTree
from muthis.v6.hub import Hub
from muthis.v6.microphone import Microphone
from muthis.v6.screen import Eyes, thumb
from muthis.v6.tools import Toolbox
from muthis.v6.turn import Core
from muthis.v6.vendors.base import Finished, Price, Setting, TextDelta, ToolCall, ToolResult
from muthis.v6.voice import CHARS_PER_S, Voice

ELEMENTS = [Element("button", "Save", (100, 50, 180, 80)), Element("tab", "Settings", (300, 50, 400, 80)),
            Element("text", "hello", (100, 200, 160, 220), 3)]


class FakeStream:
    """A microphone that delivers one second of quiet sound at once."""

    def __init__(self, callback, seconds=1.0):
        self._callback, self._seconds = callback, seconds

    def start(self):
        self._callback(b"\1\0" * int(self._seconds * BYTES_PER_SECOND / 2))

    def stop(self):
        pass

    close = stop


class FakeTranscriber:
    def __init__(self, words="وين زر الحفظ؟", delay=0.0):
        self.words, self.delay, self.heard, self.aborted = words, delay, b"", False

    def push(self, pcm):
        self.heard += pcm

    def start(self):
        pass

    async def finish(self, wav=None):
        await asyncio.sleep(self.delay)
        if isinstance(self.words, Exception):
            raise self.words
        return self.words

    async def abort(self):
        self.aborted = True


class FakeSession:
    """Plays `speed` times faster than real speech. Times come like the provider's."""

    def __init__(self, on_times, *, open_delay=0.0, first_delay=0.01, speed=20.0, fail=None, log=None):
        self.on_times, self.open_delay, self.first_delay, self.speed, self.fail = on_times, open_delay, first_delay, speed, fail
        self.fed, self.log = [], log if log is not None else []
        self.started_at, self.audio_s, self.aborted, self.opened = None, 0.0, False, False

    async def open(self):
        await asyncio.sleep(self.open_delay)
        if self.fail == "open":
            raise ConnectionError
        self.opened = True

    async def feed(self, text, *, flush=False):
        if self.aborted:
            raise RuntimeError("closed")
        self.fed.append((text, flush))
        self.log.append(("audio", text))
        if self.fail == "silent":
            return                    # accepted, and never a sound
        if self.started_at is None:
            await asyncio.sleep(self.first_delay)
            if self.aborted:
                return
            self.started_at = time.monotonic()
        step = 1000 / CHARS_PER_S / self.speed
        starts = [int(self.audio_s * 1000 + i * step) for i in range(len(text))]
        self.on_times(list(text), starts, [max(1, int(step))] * len(text))
        self.audio_s += len(text) / CHARS_PER_S / self.speed

    def played_seconds(self):
        if self.started_at is None:
            return 0.0
        end = self.stopped_at if self.aborted else time.monotonic()
        return min(end - self.started_at, self.audio_s)

    stopped_at = 0.0

    async def close(self):
        while self.started_at is not None and not self.aborted and self.played_seconds() < self.audio_s:
            await asyncio.sleep(0.005)

    async def abort(self):
        if not self.aborted:
            self.stopped_at = time.monotonic()
        self.aborted = True


class FakeThought:
    def __init__(self, brain, history):
        self.brain, self.history, self.contexts, self.asked, self.results = brain, history, [], None, []
        self.closed, self.running, self.final = False, False, []

    @property
    def extra_cost(self):
        """Like the real ones: an estimate for a request that was cut."""
        return 0.0004 if self.running else 0.0

    def prepare(self, context, *, early=True):
        self.contexts.append(context)

    async def _play(self, script):
        self.running = True
        for step in script:
            if isinstance(step, (int, float)):
                await asyncio.sleep(step)
            elif isinstance(step, str):
                self.brain.log.append(("model", step))
                yield TextDelta(step)
            elif isinstance(step, Exception):
                raise step
            else:
                yield step
        self.running = False
        yield Finished(0.001, "fake")

    def ask(self, words):
        self.asked = words
        return self._play(self.brain.script.pop(0))

    def answer_tools(self, results, *, final=False):
        self.results.append(results)
        self.final.append(final)
        return self._play(self.brain.script.pop(0))

    async def close(self):
        self.closed = True


class FakeBrain:
    setting = Setting("fake", "fake", "none", Price(0, 0, 0, 0, "", ""))

    def __init__(self, *script, log=None):
        self.script, self.turns, self.log = list(script), [], log if log is not None else []

    def begin(self, history, tools=()):
        self.turns.append(FakeThought(self, history))
        self.turns[-1].tools = [t["name"] for t in tools]
        return self.turns[-1]

    async def warm(self):
        pass

    async def aclose(self):
        pass


class SlowToolbox(Toolbox):
    """`search` takes `delay` seconds and notes whether it finished."""

    def __init__(self, delay=0.0, answer="found"):
        super().__init__()
        self.delay, self.answer, self.finished, self.cut = delay, answer, 0, 0

    async def _search_web(self, args, view):
        try:
            await asyncio.sleep(self.delay)
        except asyncio.CancelledError:
            self.cut += 1
            raise
        self.finished += 1
        return ToolResult("ok", self.answer), "example.com"


class Recorder:
    """A stage that keeps every message."""

    def __init__(self):
        self.got = []

    def deliver(self, t, turn, fields):
        self.got.append((turn, t, fields, time.monotonic()))

    def names(self, turn=None):
        return [t for n, t, _, _ in self.got if turn is None or n == turn]

    def of(self, name, turn=None):
        return [f for n, t, f, _ in self.got if t == name and (turn is None or n == turn)]


def fake_eyes(elements=ELEMENTS, mouse=(140, 65), window="demo - editor", delay=0.0, read_text=False):
    picture = Image.new("RGB", (1280, 720), "white")

    def tree(_):
        time.sleep(delay)
        return RawTree(window, list(elements), None)
    return Eyes(ElementReader(screen=(1280, 720), backend=tree, mouse=lambda: mouse), grab=lambda: thumb(picture),
                read_text=read_text)


class SceneStage(Recorder):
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


class Rig:
    """A whole core made of fakes, driven like the keyboard drives it."""

    def __init__(self, *script, toolbox=None, eyes=None, session=None, transcriber=None, budget=None, hold=1.0):
        self.log = []
        self.hub, self.stage = Hub(), Recorder()
        self.hub.add(self.stage)
        self.brain = FakeBrain(*script, log=self.log)
        self.sessions, self.session_args = [], session or {}
        self.transcribers, self.transcriber_args = [], transcriber or {}
        self.done = []

        def make_voice(**callbacks):
            def session_for(on_times):
                self.sessions.append(FakeSession(on_times, log=self.log, **self.session_args))
                return self.sessions[-1]
            return Voice(session_for, **callbacks)

        def make_transcriber():
            self.transcribers.append(FakeTranscriber(**self.transcriber_args))
            return self.transcribers[-1]

        mic = Microphone(lambda on_block: FakeStream(on_block, hold))
        self.core = Core(loop=asyncio.get_running_loop(), hub=self.hub, mic=mic, eyes=eyes or fake_eyes(),
                         brain=self.brain, toolbox=toolbox or SlowToolbox(), make_transcriber=make_transcriber,
                         make_voice=make_voice, budget=budget, on_done=self.done.append, mouse=lambda: (140, 65))

    async def press(self, hold_s=0.4):
        self.core.press()
        await asyncio.sleep(hold_s)

    async def turn(self, hold_s=0.4):
        await self.press(hold_s)
        self.core.release()
        await self.core.settle()

    async def until(self, ready, limit=3.0):
        end = time.monotonic() + limit
        while not ready():
            assert time.monotonic() < end, "it never happened"
            await asyncio.sleep(0.005)


__all__ = ["ELEMENTS", "FakeBrain", "FakeSession", "FakeStream", "FakeTranscriber", "Recorder", "Rig", "SceneStage", "SlowToolbox",
           "ToolCall", "fake_eyes"]

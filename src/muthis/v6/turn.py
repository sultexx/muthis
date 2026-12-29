"""The turn: one pass, overlapping stages.

F9 down: the microphone is streamed to the transcriber, the screen is captured, the voice socket
opens and the model gets the picture early. F9 up: the words are committed and one streaming
request answers. The first clause is spoken as soon as it is complete; marks come out of the same
stream. A second model call happens only when a tool result is needed.

Every press has a number. Whatever belongs to an old number is dropped at three doors: the hub
(screen), the voice object of that turn (audio) and `Turn.live` (memory).
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any, Callable, Optional

from . import prompt
from .clauses import ClauseCutter
from .elements import mouse_position
from .hub import Hub
from .marks import Mark, MarkReader, Say, SceneChange
from .memory import Memory
from .screen import Eyes, Frame
from .timing import Timeline, useful_word_index
from .tools import Toolbox, TurnView
from .vendors.base import Brain, Context, Finished, ModelFailed, TextDelta, ToolCall, ToolResult
from .voice import Sentence, Voice

logger = logging.getLogger("muthis.v6.turn")

MAX_CALLS = 6                    # model calls in one turn
MAX_MARKS = 3                    # the instructions ask for up to three
MAX_EARLY = 3                    # pictures sent before the release
FRAME_LIMIT_S = 0.6              # how long a release waits for a frame that is still being taken
MIN_HOLD_S = 0.35

# Fixed lines he hears or reads. They never reach the model.
MIC_LINE = "المايك ما يشتغل عندي، تأكد إنه موصول."
MODEL_LINE = "ما قدرت أوصل للخدمة، جرّب بعد شوي."
BUDGET_LINE = "وصلنا حد الصرف حق اليوم."
UNHEARD_LINE = "ما سمعتك زين، عيدها."


class Core:
    """Owns the parts that live between turns, and the live turn."""

    def __init__(self, *, loop: asyncio.AbstractEventLoop, hub: Hub, mic: Any, eyes: Eyes, brain: Brain,
                 toolbox: Toolbox, make_transcriber: Callable[[], Any], make_voice: Callable[..., Voice],
                 memory: Optional[Memory] = None, budget: Any = None, clock: Callable[[], float] = time.monotonic,
                 on_done: Callable[["Turn"], None] = lambda turn: None,
                 mouse: Callable[[], Optional[tuple[int, int]]] = mouse_position) -> None:
        self.loop, self.hub, self.mic, self.eyes, self.brain, self.toolbox = loop, hub, mic, eyes, brain, toolbox
        self.make_transcriber, self.make_voice = make_transcriber, make_voice
        self.memory = memory or Memory()
        self.budget, self.clock, self.on_done, self.mouse = budget, clock, on_done, mouse
        self.number = 0
        self.turn: Optional[Turn] = None
        self.hearing: Any = None         # the transcriber of the current hold; the microphone feeds it
        self.refused: list[str] = []     # scene changes that were not allowed, told to the model once
        self._cleanup: set[asyncio.Task] = set()

    # ── the key ──

    def press(self) -> None:
        """F9 down, on the keyboard thread. The microphone opens here; the rest runs on the loop."""
        transcriber = self.make_transcriber()
        self.hearing = transcriber
        self.loop.call_soon_threadsafe(self._begin, transcriber)
        self.mic.start()

    def tee(self, open_stream: Callable[[Any], Any]) -> Callable[[Any], Any]:
        """Wrap the microphone's stream factory: every block also goes to the transcriber of its own hold."""
        def factory(on_block: Any) -> Any:
            hearing = self.hearing

            def both(data: Any, *rest: Any) -> None:
                on_block(data, *rest)
                hearing.push(bytes(data))
            return open_stream(both)
        return factory

    def _begin(self, transcriber: Any) -> None:
        old, self.number = self.turn, self.number + 1
        cut = old is not None and old.live
        if cut:
            old.cancel()
        self.hub.begin(self.number, cancelled=cut)
        self.turn = Turn(self, self.number, transcriber)
        self.turn.listen()

    def release(self) -> None:
        """F9 up, on the loop."""
        if self.turn is not None and self.turn.live:
            self.turn.released()

    # ── endings ──

    def later(self, work: Any) -> None:
        """Clean-up that must finish even though its turn is gone."""
        task = asyncio.ensure_future(work)
        self._cleanup.add(task)
        task.add_done_callback(self._cleanup.discard)

    async def settle(self) -> None:
        """Wait for the live turn and for every clean-up (tests and shutdown)."""
        if self.turn is not None and self.turn.task is not None:
            await asyncio.gather(self.turn.task, return_exceptions=True)
        while self._cleanup:
            await asyncio.gather(*self._cleanup, return_exceptions=True)
        await self.toolbox.settle()

    async def aclose(self) -> None:
        if self.turn is not None and self.turn.live:
            self.turn.cancel()
        self.mic.reset()
        await self.settle()
        await self.toolbox.aclose()
        await self.brain.aclose()
        self.eyes.close()


class Turn:
    def __init__(self, core: Core, number: int, transcriber: Any) -> None:
        self.core, self.number, self.transcriber = core, number, transcriber
        self.live = True
        self.time = Timeline(number, core.clock)
        self.voice = core.make_voice(on_say=self._said, on_problem=self._voice_problem)
        self.thought = core.brain.begin(core.memory.messages())
        self.frame: Optional[Frame] = None
        self.words = ""                  # what he said
        self.reply = ""                  # everything the model wrote for the voice
        self.marks: list[dict] = []      # what was drawn, for the tests and the probe
        self.task: Optional[asyncio.Task] = None
        self._listening: list[asyncio.Task] = []
        self._first_frame: Optional[asyncio.Task] = None
        self._drawing: set[asyncio.Task] = set()
        self._asked_marks = 0
        self._pictures = 0
        self._cutter = ClauseCutter()
        self._speaking = False
        self._caption_only = False
        self._began = core.clock()

    # ── while F9 is held ──

    def listen(self) -> None:
        self._send("state", value="listening")
        self.voice.open()
        self.transcriber.start()
        self._first_frame = asyncio.ensure_future(self._look_first())
        self._listening = [self._first_frame, asyncio.ensure_future(self._keep_looking())]

    async def _look_first(self) -> None:
        frame = await self.core.eyes.look()
        if frame is not None and self.live and self.frame is None:
            self._use(frame)

    async def _keep_looking(self) -> None:
        await asyncio.wait({self._first_frame})
        await self.core.eyes.watch(self.frame, self._use)

    def _use(self, frame: Frame) -> None:
        """A new picture of the screen: give it to the model now, before he has finished talking."""
        if not self.live:
            return
        self.frame, self._pictures = frame, self._pictures + 1
        # A screen that never rests (a film) is sent early only a few times; the last picture goes at the end.
        self.thought.prepare(Context(
            prompt.context_text(frame.elements_text(), frame.pointer_text(), prompt.scenes_text(self.core.hub.scenes)),
            frame.image.sent_bytes, frame.media), early=self._pictures <= MAX_EARLY)

    # ── after the release ──

    def released(self) -> None:
        self.time.release()
        self.task = asyncio.ensure_future(self._answer())

    async def _answer(self) -> None:
        try:
            if await self._hear():
                await self._think()
                await self._finish_speaking()
                self._remember(cut=False)
        except asyncio.CancelledError:
            raise
        except ModelFailed as problem:
            logger.warning("[turn %d] the model failed: %s", self.number, problem)
            if not self.reply:
                await self._fixed_line(MODEL_LINE)
            else:
                await self._finish_speaking()
            self._remember(cut=False)
        except Exception:  # noqa: BLE001 - one bad turn must not stop the app
            logger.exception("[turn %d] broke", self.number)
        finally:
            if self.live:
                self._close()

    async def _hear(self) -> bool:
        """Commit the recording. False when there is nothing to answer."""
        wav = await self.core.mic.stop()
        for task in self._listening[1:]:
            task.cancel()
        if wav is None:
            await self._fixed_line(MIC_LINE)
            return False
        if self.time.released - self._began < MIN_HOLD_S:
            return False                                     # a tap only stops the voice
        self.words = await self.transcriber.finish(wav)
        self.time.mark("transcript")
        if not self.words:
            self._caption(UNHEARD_LINE)
            await asyncio.sleep(1.5)
            return False
        self._send("heard", text=self.words)
        self._send("state", value="thinking")
        self.core.toolbox.heard(self.words)
        if self.core.budget is not None and not self.core.budget.can_afford():
            await self._fixed_line(BUDGET_LINE)
            return False
        if not self._first_frame.done():
            await asyncio.wait({self._first_frame}, timeout=FRAME_LIMIT_S)
        return True

    async def _think(self) -> None:
        """One streaming request; another one only when tools were called."""
        mouse = self.core.mouse()
        pointer = ""
        if self.frame is not None and self.frame.snapshot.mouse and mouse and \
                sum(abs(a - b) for a, b in zip(mouse, self.frame.snapshot.mouse)) > 12:
            pointer = self.frame.pointer_text(mouse)
        stream = self.thought.ask(prompt.ask_text(self.words, pointer=pointer, scene=self._scene()))
        for _ in range(MAX_CALLS):
            self.time.model_calls += 1
            running = await self._read(stream)
            if not running:
                return
            results = [(call, await task) for call, task in running]
            self.time.cost_usd += sum(r.cost_usd for _, r in results)
            stream = self.thought.answer_tools(results)

    def _scene(self) -> Optional[dict]:
        state = self.core.hub.scene_state
        if not state:
            return None
        refused, self.core.refused = self.core.refused, []
        return {**state, **({"refused": refused} if refused else {})}

    async def _read(self, stream: Any) -> list[tuple[ToolCall, asyncio.Task]]:
        """Speak and draw one model answer as it arrives. Tools start the moment they are asked for."""
        reader = MarkReader()
        running: list[tuple[ToolCall, asyncio.Task]] = []
        try:
            async for event in stream:
                if isinstance(event, TextDelta):
                    self.time.mark("first_token")
                    for piece in reader.feed(event.text):
                        await self._piece(piece)
                elif isinstance(event, ToolCall):
                    self.time.mark("first_token")
                    self.time.tools.append(event.name)
                    running.append((event, asyncio.ensure_future(self.core.toolbox.run(event, self._view()))))
                elif isinstance(event, Finished):
                    self.time.cost_usd += event.cost_usd
            for piece in reader.finish():
                await self._piece(piece)
            for clause in self._cutter.finish():
                await self._speak(clause, flush=bool(running))
            return running
        except BaseException:
            for _, task in running:
                task.cancel()
            if running:
                self.core.later(asyncio.gather(*(t for _, t in running), return_exceptions=True))
            raise

    async def _piece(self, piece: Any) -> None:
        if isinstance(piece, Say):
            for clause in self._cutter.feed(piece.text):
                await self._speak(clause)
        elif isinstance(piece, Mark):
            for clause in self._cutter.sentence_over():
                await self._speak(clause)
            self._asked_marks += 1
            if self._asked_marks <= MAX_MARKS:
                # Words that still wait in the cutter belong to the same sentence as the mark.
                self._later(self._draw(piece, len(self.voice.sentences) + 1))
        elif isinstance(piece, SceneChange):
            self.core.refused += self.core.hub.change_scene(self.number, piece.op, piece.scene, piece.values)

    # ── voice ──

    async def _speak(self, text: str, *, flush: bool = False) -> None:
        if not self.live:
            return
        first = not self.reply
        self.reply = f"{self.reply} {text}".strip()
        self.time.mark("first_clause")
        # The first clause is sent on its own so that the sound starts without waiting for more text.
        await self.voice.speak(text, flush=flush or first)
        if not self._speaking and self.live:
            self._speaking = True
            self._later(self._note_first_sound())
        if self._caption_only:
            self._caption(self.reply)

    async def _note_first_sound(self) -> None:
        while self.live and self.voice.first_audio_at is None and not self.voice.failed:
            await asyncio.sleep(0.01)
        if self.voice.first_audio_at is not None and self.live:
            self.time.mark("first_word", self.voice.first_audio_at)
            self._send("state", value="speaking")

    def _said(self, sentence: Sentence, at_ms: int, dur_ms: int) -> None:
        self._send("say", id=sentence.id, text=sentence.text, at_ms=at_ms, dur_ms=dur_ms)

    def _voice_problem(self, reason: str) -> None:
        """No sound: the answer is still shown as a caption."""
        if self.live and not self._caption_only:
            self._caption_only = True
            logger.warning("[turn %d] no voice (%s), captions only", self.number, reason)
            self._caption(self.reply)

    def _caption(self, text: str) -> None:
        if text:
            self._send("say", id=0, text=text, at_ms=0, dur_ms=4000)

    async def _fixed_line(self, text: str) -> None:
        await self.voice.speak(text, flush=True)
        if self.voice.failed:
            self._caption(text)
        await self.voice.finish()

    async def _finish_speaking(self) -> None:
        await self.voice.finish()
        if self._drawing:
            await asyncio.wait(set(self._drawing), timeout=2.0)
        first = self.voice.first_audio_at
        if first is not None:
            self.time.mark("first_word", first)
            self._mark_useful_word(first)
        if self._caption_only:
            await asyncio.sleep(min(6.0, 1.0 + len(self.reply) / 14))

    def _mark_useful_word(self, first: float) -> None:
        skip = useful_word_index(self.reply)
        for sentence in self.voice.sentences:
            words = sentence.text.split()
            if skip < len(words):
                start, length = self.voice._guess(sentence)
                self.time.mark("useful_word", first + (start + length * skip / len(words)) / 1000)
                return
            skip -= len(words)

    # ── marks ──

    async def _draw(self, mark: Mark, sentence_id: int) -> None:
        """Now, when the voice has not started; otherwise when its sentence starts playing."""
        if self.frame is None:
            return
        box = await self.frame.find(mark, self.core.mouse())
        if box is None:
            logger.info("[turn %d] a %s was not found on the screen", self.number, mark.kind)
            return
        if self.voice.started and not await self.voice.wait_for(sentence_id):
            return
        number = len(self.marks) + 1
        if self._send("mark", id=number, kind=mark.kind, box=list(box), note=mark.note, say=sentence_id):
            self.time.mark("first_mark")
            self.marks.append({"kind": mark.kind, "box": box, "note": mark.note, "text": mark.text,
                               "element": mark.element})

    # ── tools ──

    def _view(self) -> TurnView:
        return TurnView(title=lambda: self.frame.snapshot.window if self.frame else "", look=self._look_again,
                        report=lambda **fields: self._send("tool", **fields))

    async def _look_again(self) -> Optional[ToolResult]:
        """look(): the drawings go away first, so the model never sees its own marks."""
        self._send("mark.clear", all=True)
        frame = await self.core.eyes.look()
        if frame is None or not self.live:
            return None
        self.frame = frame
        return ToolResult("ok", prompt.context_text(frame.elements_text(), frame.pointer_text()),
                          frame.image.sent_bytes, frame.media)

    # ── endings ──

    def _send(self, t: str, **fields: Any) -> bool:
        return self.live and self.core.hub.send(self.number, t, **fields)

    def _later(self, work: Any) -> None:
        task = asyncio.ensure_future(work)
        self._drawing.add(task)
        task.add_done_callback(self._done_drawing)

    def _done_drawing(self, task: asyncio.Task) -> None:
        self._drawing.discard(task)
        if not task.cancelled() and task.exception():
            logger.warning("[turn %d] drawing failed (%s)", self.number, type(task.exception()).__name__)

    def _remember(self, *, cut: bool) -> None:
        """What he said, and what he heard. A turn that was cut keeps only the words really spoken."""
        if not self.live or not self.words:
            return
        heard = self.voice.heard_text() if cut else self.reply
        if cut or heard:
            self.core.memory.add(self.words, heard, cut=cut)

    def _bill(self) -> None:
        self.time.cost_usd += self.thought.extra_cost
        if self.core.budget is not None and self.time.cost_usd > 0:
            self.core.budget.record_turn(self.time)

    def _close(self) -> None:
        """The turn ended by itself."""
        self.time.mark("end")
        self._bill()
        self._send("state", value="idle")
        self.live = False
        for task in [*self._listening, *self._drawing]:
            task.cancel()
        self.core.later(self._tidy())
        logger.info("%s", self.time.line())
        self.core.on_done(self)

    def cancel(self) -> None:
        """F9 was pressed again. Runs in one step on the loop, so nothing of this turn comes after it."""
        self._remember(cut=True)
        self.time.cut = True
        self.time.mark("end")
        self._bill()
        self.live = False
        self.core.later(self.voice.abort())           # first: silence
        for task in [self.task, *self._listening, *self._drawing]:
            if task is not None:
                task.cancel()
        self.core.later(self._tidy())
        logger.info("%s", self.time.line())
        self.core.on_done(self)

    async def _tidy(self) -> None:
        await asyncio.gather(self.thought.close(), self.transcriber.abort(), self.voice.abort(), return_exceptions=True)
        await self.core.brain.warm()


__all__ = ["Core", "Turn"]

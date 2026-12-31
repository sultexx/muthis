"""The turn: one pass, overlapping stages.

F9 down: the microphone is streamed to the transcriber, the screen is captured, the voice socket
opens and the model gets the picture early. F9 up: the words are committed and one streaming
request answers. The first clause is spoken as soon as it is complete; marks come out of the same
stream. A second model call happens only when a tool result is needed.

Every press has a number. Whatever belongs to an old number is dropped at three doors: the hub
(screen), the voice object of that turn (audio) and `Turn.live` (memory).

After the release he always gets an answer, or one short line that says what went wrong. Everything
that can end a turn goes through `Turn._answer`, so there is one place to keep that promise.
"""

from __future__ import annotations

import array
import asyncio
import json
import logging
import math
import re
import time
from typing import Any, AsyncIterator, Callable, Optional

from ..mic import BYTES_PER_SECOND
from . import flight, moves, prompt, scenes
from .front_file import is_editor
from .clauses import ClauseCutter, is_sentence_end
from .elements import mouse_position
from .hearing import NoCredit
from .hub import Hub
from .marks import Fence, Look, Mark, MarkReader, Say
from .memory import Memory
from .results import Results
from .screen import Eyes, Frame
from .timing import Timeline, useful_word_index
from .tools import Toolbox, TurnView
from .vendors.base import Brain, Context, Finished, ModelFailed, NoMoney, TextDelta, ToolCall, ToolResult
from .voice import Sentence, Voice

logger = logging.getLogger("muthis.v6.turn")

MAX_CALLS = 6                    # model calls in one turn; the last one gets no tools
HEAR_LIMIT_S = 8.0               # from the release to his words, all ways of transcribing together
SILENCE_LIMIT_S = 8.0            # a model that sends nothing for so long is left
WORK_LIMIT_S = 45.0              # for all requests and tools of a turn; then the next request is the last
MAX_WORDS = 80                   # of an answer that he did not ask to be long
ACTS = ("scene", "look")         # asked twice they act twice; the other tools run once for the same arguments
_LONG_ASKED = re.compile(r"\b[وف]?(?:اشرح|علمني|بالتفصيل|خذ وقتك|كمل)")
MAX_MARKS = 12                   # a safety limit; the stage shows three at a time
MAX_EARLY = 3                    # pictures sent before the release
FRAME_LIMIT_S = 0.6              # how long a release waits for a frame that is still being taken
FILE_GRACE_S = 0.15              # how long the first picture waits for the file in front of him
MIN_HOLD_S = 0.35
LEVEL_EVERY_S = 0.1              # how often the stage hears how loud he is

# Fixed lines he hears or reads. They never reach the model.
MIC_LINE = "المايك ما يشتغل عندي، تأكد إنه موصول."
MODEL_LINE = "ما قدرت أوصل للخدمة، جرّب بعد شوي."
BUDGET_LINE = "وصلنا حد الصرف حق اليوم."
UNHEARD_LINE = "ما سمعتك زين، عيدها."
HEARING_LINE = "ما وصلني كلامك، الخدمة بطيئة. عيدها."
CREDIT_LINE = "رصيد ElevenLabs خلص، فما أقدر أسمعك ولا أتكلم."
MONEY_LINE = "رصيد OpenAI خلص. اشحنه وأرجع لك."
EMPTY_LINE = "ما طلع عندي جواب، اسألني بطريقة ثانية."
BROKEN_LINE = "صار عندي خطأ، عيد سؤالك."
SOURCE_WORDS = "حسب {}"                      # where the model cites a result of a search
STOPPED_LINE = "وانقطع الرد عندي هنا."


def may_be_long(words: str) -> bool:
    """He asked for an explanation, or to go on."""
    plain = re.sub("[\u064b-\u0652\u0640]", "", words).translate(str.maketrans("أإآ", "ااا"))
    return bool(_LONG_ASKED.search(" ".join(plain.split())))


def loudness(block: bytes) -> float:
    """0 for a quiet room, 1 for a loud voice: the range from -55 to -15 decibels."""
    samples = array.array("h", block[:len(block) // 2 * 2])[::4]
    if not samples:
        return 0.0
    power = math.sqrt(sum(s * s for s in samples) / len(samples)) / 32768
    return round(min(1.0, max(0.0, (20 * math.log10(power) + 55) / 40)), 2) if power else 0.0


class NoAnswer(Exception):
    """The turn ends with one of the lines above."""

    def __init__(self, line: str) -> None:
        super().__init__(line)
        self.line = line


class Core:
    """Owns the parts that live between turns, and the live turn."""

    def __init__(self, *, loop: asyncio.AbstractEventLoop, hub: Hub, mic: Any, eyes: Eyes, brain: Brain,
                 toolbox: Toolbox, make_transcriber: Callable[[], Any], make_voice: Callable[..., Voice],
                 memory: Optional[Memory] = None, budget: Any = None, clock: Callable[[], float] = time.monotonic,
                 on_done: Callable[["Turn"], None] = lambda turn: None,
                 mouse: Callable[[], Optional[tuple[int, int]]] = mouse_position) -> None:
        self.loop, self.hub, self.mic, self.eyes, self.brain, self.toolbox = loop, hub, mic, eyes, brain, toolbox
        self.make_transcriber, self.make_voice = make_transcriber, make_voice
        self.memory, self.results = memory or Memory(), Results(hub)
        self.budget, self.clock, self.on_done, self.mouse = budget, clock, on_done, mouse
        self.number = 0
        self.turn: Optional[Turn] = None
        self.hearing: Any = None         # the transcriber of the current hold; the microphone feeds it
        self.refused: list[str] = []     # new looks of a scene that were not allowed, told to the model once
        self.presses, self.pressed_at = 0, 0.0
        self._cleanup: set[asyncio.Task] = set()

    # ── the key ──

    def press(self) -> None:
        """F9 down, on the keyboard thread. The microphone opens on its own thread, the rest runs on the loop."""
        self.presses, self.pressed_at = self.presses + 1, time.monotonic()
        transcriber = self.make_transcriber()
        self.hearing = transcriber
        self.loop.call_soon_threadsafe(self._begin, transcriber, self.pressed_at)
        self.mic.start(self._listener(transcriber, self.presses, self.pressed_at))

    def _listener(self, hearing: Any, number: int, pressed: float) -> Callable[[bytes], None]:
        """Every block goes to the transcriber of its own hold at once, on the thread of the sound."""
        told = 0.0

        def take(block: bytes) -> None:
            nonlocal told
            now = time.monotonic()
            if not told:
                flight.note("sound", number, ms=(now - pressed) * 1000)
            hearing.push(block)
            if now - told >= LEVEL_EVERY_S:
                told = now
                self.loop.call_soon_threadsafe(self._loud, hearing, loudness(block))
        return take

    def _loud(self, hearing: Any, level: float) -> None:
        turn = self.turn
        if turn is not None and turn.live and turn.transcriber is hearing and turn.time.released is None:
            self.hub.send(turn.number, "state", value="listening", level=level)

    def _begin(self, transcriber: Any, pressed: float) -> None:
        old, self.number = self.turn, self.number + 1
        flight.note("press", self.number, loop_ms=(time.monotonic() - pressed) * 1000)
        cut = old is not None and old.live
        if cut:
            old.cancel()
        flight.live(self.number)
        self.hub.begin(self.number, cancelled=cut)
        self.turn = Turn(self, self.number, transcriber, pressed)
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

    async def warm(self) -> None:
        """Have the connections of the next press open."""
        await self.brain.warm()
        if hasattr(self.make_transcriber, "warm"):
            await self.make_transcriber.warm()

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
        self.mic.close()
        await self.settle()
        await self.toolbox.aclose()
        if hasattr(self.make_transcriber, "aclose"):
            await self.make_transcriber.aclose()
        await self.brain.aclose()
        self.eyes.close()


class Turn:
    def __init__(self, core: Core, number: int, transcriber: Any, pressed: float) -> None:
        self.core, self.number, self.transcriber = core, number, transcriber
        self.live = True
        self.time = Timeline(number, core.clock)
        self.voice = core.make_voice(on_say=self._said, on_problem=self._voice_problem)
        self.thought = core.brain.begin(core.memory.messages(), prompt.tools(stage=core.hub.stage_ready))
        self.frame: Optional[Frame] = None
        self.words = ""                  # what he said
        self.reply = ""                  # everything the model wrote for the voice
        self.marks: list[dict] = []      # what was drawn, for the tests and the probe
        self.shelf = core.results.of(number)
        self.task: Optional[asyncio.Task] = None
        self._listening: list[asyncio.Task] = []
        self._first_frame: Optional[asyncio.Task] = None
        self._file = ""                  # the text of the file in front of him
        self._drawing: set[asyncio.Task] = set()
        self._asked_marks = 0
        self._full = self._ran_away = False                     # it is long enough; and more was coming
        self._ran: dict[str, asyncio.Task] = {}                 # tool and arguments, and its one run
        self._deadline = math.inf
        self._pictures = 0
        self._cutter = ClauseCutter(self._cited)
        self._speaking = False
        self._caption_only = False
        self._asked = False              # the question was sent
        self._answered = False           # he got words, a mark or a scene since the last tool
        self._line = ""                  # the fixed line of this turn; it never reaches the memory
        self._began = pressed            # the time of the key: a loop that was busy must not turn a question into a tap

    # ── while F9 is held ──

    def listen(self) -> None:
        self._send("state", value="listening")
        self.voice.open()
        self.transcriber.start()
        self._first_frame = asyncio.ensure_future(self._look_first())
        self._listening = [self._first_frame, asyncio.ensure_future(self._keep_looking())]

    async def _look_first(self) -> None:
        frame = await self.core.eyes.look()
        if self.live:
            self.core.toolbox.sandbox.key_down(editor=frame is not None and is_editor(frame.snapshot.window))
        if frame is None or not self.live or self.frame is not None:
            return
        reading = asyncio.ensure_future(self._read_front(frame))
        self._listening.append(reading)
        await asyncio.wait({reading}, timeout=FILE_GRACE_S)
        late = not reading.done()
        self._use(frame)
        if late:
            self._listening.append(asyncio.ensure_future(self._add_file(reading, frame)))

    async def _add_file(self, reading: asyncio.Task, frame: Frame) -> None:
        """Found after the picture went out: once more, with it."""
        await reading
        if self._file and self.frame is frame and self.time.released is None:
            self._prepare(frame, early=True)

    async def _read_front(self, frame: Frame) -> None:
        async def seen() -> list:
            return await frame.page.lines() if frame.page else []
        try:
            self._file = await self.core.toolbox.front_text(frame.snapshot.window, seen)
        except Exception as error:  # noqa: BLE001 - the model can still ask for it
            logger.info("[turn %d] the file in front was not read (%s)", self.number, type(error).__name__)

    async def _keep_looking(self) -> None:
        await asyncio.wait({self._first_frame})
        await self.core.eyes.watch(self.frame, self._use)

    def _use(self, frame: Frame) -> None:
        """A new picture of the screen: give it to the model now, before he has finished talking."""
        if not self.live or (self._asked and self.frame is not None):
            return                                           # the numbers in the answer belong to the older picture
        self.frame, self._pictures = frame, self._pictures + 1
        if self._asked:
            return                                           # too late for the model, still good for the marks
        # A screen that never rests (a film) is sent early only a few times; the last picture goes at the end.
        # After the release nothing is sent early: the preparation would stand in front of the question.
        early = self._pictures <= MAX_EARLY and self.time.released is None
        self._prepare(frame, early=early)

    def _prepare(self, frame: Frame, *, early: bool) -> None:
        self.thought.prepare(Context(
            prompt.context_text(frame.elements_text(), frame.pointer_text(), prompt.scenes_text(self.core.hub.scenes, self.core.hub.draws_results is not False),
                                self._file),
            frame.image.sent_bytes, frame.media), early=early)

    # ── after the release ──

    def released(self) -> None:
        self.time.release()
        flight.note("release", self.number, held_ms=(self.core.clock() - self._began) * 1000)
        self.task = asyncio.ensure_future(self._answer())

    async def _answer(self) -> None:
        """Every ending of a turn that was not cut."""
        line = ""
        try:
            try:
                if not await self._hear():
                    return                                   # a tap only stops the voice
                await self._think()
                await self._drawn()
                if not self._answered:
                    raise NoAnswer(EMPTY_LINE)
            except NoAnswer as end:
                line = end.line
            except ModelFailed as problem:
                logger.warning("[turn %d] the model failed: %s", self.number, problem)
                for clause in self._cutter.finish():         # what already arrived is still his
                    await self._speak(clause)
                line = MONEY_LINE if isinstance(problem, NoMoney) else STOPPED_LINE if self._answered else MODEL_LINE
            except Exception:  # noqa: BLE001 - one bad turn must not stop the app, and must not be silent
                logger.exception("[turn %d] broke", self.number)
                line = BROKEN_LINE
            if line:
                logger.info("[turn %d] ends with a fixed line: %s", self.number, _NAMES.get(line, ""))
            await self._finish_speaking(line)
            self._remember(cut=False)
        except Exception:  # noqa: BLE001 - even the ending broke: the line is still shown
            logger.exception("[turn %d] ended badly", self.number)
            self._caption(line or BROKEN_LINE)
            await asyncio.sleep(2.0)
        finally:
            if self.live:
                self._close()

    async def _hear(self) -> bool:
        """Commit the recording and get his words. False for a tap; NoAnswer when there is nothing to answer."""
        wav = await self.core.mic.stop()
        for task in self._listening[1:]:
            task.cancel()
        if wav is None:
            raise NoAnswer(MIC_LINE)
        if self.time.released - self._began < MIN_HOLD_S:
            return False
        try:
            try:
                self.words = await asyncio.wait_for(self.transcriber.finish(wav), HEAR_LIMIT_S)
            finally:
                flight.note("heard", self.number, by=getattr(self.transcriber, "way", "") or getattr(self.transcriber, "model", ""), sound_ms=len(wav) / BYTES_PER_SECOND * 1000,
                            ms=(self.core.clock() - self.time.released) * 1000, ok=bool(self.words))
        except NoCredit as problem:
            raise NoAnswer(MONEY_LINE if problem.who == "OpenAI" else CREDIT_LINE) from None
        except Exception as error:  # noqa: BLE001 - every way of transcribing failed
            logger.warning("[turn %d] no transcript (%s)", self.number, type(error).__name__)
            raise NoAnswer(HEARING_LINE) from None
        self.time.mark("transcript")
        if not self.words:
            raise NoAnswer(UNHEARD_LINE)
        there = moves.move(self.words) if self.core.hub.stage_ready else None
        if there:                                            # he moves, and that is the whole answer
            self._send("body", **there)
            return False
        self._send("heard", text=self.words)
        self._send("state", value="thinking")
        self.core.toolbox.heard(self.words)
        if self.core.budget is not None and not self.core.budget.can_afford():
            raise NoAnswer(BUDGET_LINE)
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
        self._asked, final = True, False
        self._deadline = time.monotonic() + WORK_LIMIT_S
        stream = self.thought.ask(self._question(pointer))
        while True:
            self.time.model_calls += 1
            running = await self._read(stream, tools=not final)
            if not running:
                return
            results = [(call, await task) for call, task in running]
            # «لحظة أشوف» before a tool is not an answer. A scene that changed is one.
            self._answered = any(call.name == "scene" and result.status == "ok" for call, result in results)
            final = self.time.model_calls >= MAX_CALLS - 1 or time.monotonic() >= self._deadline
            stream = self.thought.answer_tools(results, final=final)

    def _question(self, pointer: str) -> str:
        """His words, with the open scene and what his mouse is on."""
        state = self.core.hub.scene_state
        refused, self.core.refused = self.core.refused, []
        opening = json.dumps({"scene": self.core.hub.scene, "loading": True}) if self.core.hub.scene else ""      # he cut while it was coming up
        return prompt.ask_text(self.words, pointer=pointer, scene=scenes.told(state) if state else opening,
                               part=scenes.under_mouse(state), refused=refused, saved=scenes.saved(self.core.hub.parts, self.words))

    @staticmethod
    async def _alive(stream: Any) -> AsyncIterator[Any]:
        """The events of a model that keeps talking. One that hangs is left, whatever its own module waits for."""
        while True:
            try:
                event = await asyncio.wait_for(anext(stream), SILENCE_LIMIT_S)
            except StopAsyncIteration:
                return
            except TimeoutError:
                raise ModelFailed("silent for too long") from None
            yield event

    async def _read(self, stream: Any, *, tools: bool = True) -> list[tuple[ToolCall, asyncio.Task]]:
        """Speak and draw one model answer as it arrives. Tools start the moment they are asked for."""
        reader, asked, first = MarkReader(), time.monotonic(), 0.0
        running: list[tuple[ToolCall, asyncio.Task]] = []
        try:
            async for event in self._alive(stream):
                first = first or time.monotonic()
                if isinstance(event, TextDelta):
                    self.time.mark("first_token")
                    for piece in reader.feed(event.text):
                        await self._piece(piece)
                    if self._ran_away:
                        break
                elif isinstance(event, ToolCall) and tools:
                    self.time.mark("first_token")
                    self.time.tools.append(event.name)
                    running.append((event, self._run_tool(event)))
                elif isinstance(event, Finished):
                    self.time.cost_usd += event.cost_usd
                    flight.note("request", self.number, n=self.time.model_calls, model=event.served, fresh=event.fresh, cached=event.cached, written=event.written,
                                out=event.out, first_ms=(first - asked) * 1000, ms=(time.monotonic() - asked) * 1000, prepared=getattr(self.thought, "prepared", False))
            for piece in reader.finish():
                await self._piece(piece)
            for clause in self._cutter.finish():
                await self._speak(clause, flush=bool(running))
            if self._ran_away:
                logger.info("[turn %d] the answer passed %d words and was ended", self.number, MAX_WORDS)
                await stream.aclose()
                self._drop(running)
                return []
            return running
        except BaseException:
            self._drop(running)
            raise

    def _cited(self, labels: list[str]) -> str:
        """The site of the first result that the model cites, once, and not when he has already heard its name."""
        host = next((h for label in labels if (h := self.core.toolbox.session.cites.get(label))), "")
        name = max(host.split(".")[:-1], key=len, default="")
        if not name or name.casefold() in f"{self.reply} {self._cutter.pending}".casefold():
            return ""
        return SOURCE_WORDS.format(host)

    def _run_tool(self, call: ToolCall) -> asyncio.Task:
        key = f"{call.name} {json.dumps(call.args, sort_keys=True, ensure_ascii=False)}"
        task = self._ran.get(key)
        if task is None or call.name in ACTS:
            task = self._ran[key] = asyncio.ensure_future(self.core.toolbox.run(call, self._view()))
        return task

    def _drop(self, running: list[tuple[ToolCall, asyncio.Task]]) -> None:
        for _, task in running:
            task.cancel()
        if running:
            self.core.later(asyncio.gather(*(t for _, t in running), return_exceptions=True))

    async def _piece(self, piece: Any) -> None:
        if isinstance(piece, Fence):
            for clause in self._cutter.finish():
                await self._speak(clause)
            if self.core.hub.stage_ready and self.live:
                self._answered = bool(self.shelf.written(piece.language, piece.text)) or self._answered
            return
        if self._full:
            self._ran_away = self._ran_away or (isinstance(piece, Say) and bool(re.search(r"\w", piece.text)))
            return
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
        elif isinstance(piece, Look):
            for clause in self._cutter.sentence_over():
                await self._speak(clause)
            self._later(self._new_look(piece, len(self.voice.sentences) + 1))

    # ── voice ──

    async def _speak(self, text: str, *, flush: bool = False) -> None:
        if not self.live:
            return
        if self._full:
            self._ran_away = True
            return
        first = not self.reply
        self.reply, self._answered = f"{self.reply} {text}".strip(), True
        self.time.mark("first_clause")
        # The first clause is sent on its own so that the sound starts without waiting for more text.
        await self.voice.speak(text, flush=flush or first)
        if not self._speaking and self.live:
            self._speaking = True
            self._later(self._note_first_sound())
        if self._caption_only:
            self._caption(self.reply)
        self._full = len(self.reply.split()) > MAX_WORDS and is_sentence_end(text) and not may_be_long(self.words)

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
            self._caption(self._written())

    def _written(self) -> str:
        return f"{self.reply} {self._line}".strip()

    def _caption(self, text: str) -> None:
        if text:
            self._send("say", id=0, text=text, at_ms=0, dur_ms=4000)

    async def _drawn(self) -> None:
        """Marks that do not wait for the voice are on the screen, or were not found."""
        if self._drawing and not self._answered:
            await asyncio.wait(set(self._drawing), timeout=2.0)

    async def _finish_speaking(self, line: str = "") -> None:
        """Wait until everything was heard. `line` is said at the end; without a voice it is shown."""
        if line:
            self._line = line
            await self.voice.speak(line, flush=True, kept=False)
        await self.voice.finish()
        if self._drawing:
            await asyncio.wait(set(self._drawing), timeout=2.0)
        first = self.voice.first_audio_at
        if first is not None:
            self.time.mark("first_word", first)
            self._mark_useful_word(first)
        if self._caption_only:
            self._caption(self._written())
            await asyncio.sleep(min(6.0, 1.0 + len(self._written()) / 14))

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
            self._answered = True
            self.marks.append({"kind": mark.kind, "box": box, "note": mark.note, "text": mark.text,
                               "element": mark.element})

    async def _new_look(self, look: Look, sentence_id: int) -> None:
        """Like a mark: with the sentence that it belongs to."""
        if self.voice.started and not await self.voice.wait_for(sentence_id):
            return
        refused = self.core.hub.change_look(self.number, look.values)
        self.core.refused += refused
        self._answered = self._answered or (self.core.hub.stage_ready and not refused)

    # ── tools ──

    async def _change_scene(self, args: dict) -> ToolResult:
        result = await scenes.change(self.core.hub, self.number, args)
        if result.status == "ok":
            self.time.mark("first_drawing")
        return result

    def _view(self) -> TurnView:
        return TurnView(scene=self._change_scene, title=lambda: self.frame.snapshot.window if self.frame else "", look=self._look_again,
                        report=lambda **fields: self._send("tool", **fields), spend=self._spend,
                        left=lambda: self._deadline - time.monotonic(), shelf=self.shelf if self.core.hub.stage_ready else None, seen=self._text_on_screen)

    async def _text_on_screen(self) -> list[str]:
        return [line.text for line in await self.frame.page.lines()] if self.frame and self.frame.page else []

    def _spend(self, usd: float) -> None:
        self.time.cost_usd += usd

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
            self.core.memory.add(self.words, heard, cut=cut or self._ran_away)

    def _bill(self) -> None:
        self.time.cost_usd += self.thought.extra_cost + getattr(self.transcriber, "cost_usd", 0.0)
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
        self._log_end()
        self.core.on_done(self)

    def _log_end(self) -> None:
        flight.note("over", self.number, cut=self.time.cut, calls=self.time.model_calls, usd=self.time.cost_usd, line=_NAMES.get(self._line),
                    marks=len(self.marks), ms=(self.time.after_release("end") or 0) * 1000)
        flight.live(0)

    def cancel(self) -> None:
        """F9 was pressed again. Runs in one step on the loop, so nothing of this turn comes after it."""
        self.voice.hush()                                               # first: silence
        self._remember(cut=True)
        self.time.cut = True
        self.time.mark("end")
        self.live = False
        self.core.later(self._silence(self.core.pressed_at))
        for task in [self.task, *self._listening, *self._drawing]:
            if task is not None:
                task.cancel()
        self.core.later(self._tidy())
        self._log_end()
        self.core.later(self._books())

    async def _books(self) -> None:
        """What nobody waits for: the ledger on the disk and the line in the console."""
        self._bill()
        logger.info("%s", self.time.line())
        self.core.on_done(self)

    async def _silence(self, pressed: float) -> None:
        await self.voice.abort()
        flight.note("silence", self.number, ms=(time.monotonic() - pressed) * 1000)

    async def _tidy(self) -> None:
        await asyncio.gather(self.thought.close(), self.transcriber.abort(), self.voice.abort(), *self._listening, *self._drawing,
                             return_exceptions=True)
        self._let_go()
        await self.core.warm()

    def _let_go(self) -> None:
        """A question holds the pictures of the screen, 7 MB, and itself in circles: its tasks and its voice know it. The collector
        counts objects and not their size, so half an hour of questions stayed in the memory."""
        if self.frame is not None and self.frame.page is not None:
            self.frame.page.cancel()
        self.voice.let_go()
        self.frame = self.task = self._first_frame = self._cutter = None
        self._listening, self._drawing, self._ran, self._file = [], set(), {}, ""


_NAMES = {value: name for name, value in list(globals().items()) if name.endswith("_LINE")}

__all__ = ["Core", "Turn"]

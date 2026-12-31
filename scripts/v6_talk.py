"""One conversation with the real v6 core in typed words, for `v6_rows.py`: several turns that remember each other.

Real: the model, the tools, the loop, the memory and, when a row needs it, the stage of `stage/` with windows that never
appear. Stand-in: the ears (his words are typed), the voice (silence at the measured speed), and the screen (a generated
page, never his own)."""

from __future__ import annotations

import asyncio
import json
import re
import time
from pathlib import Path
from typing import Any, Callable, Optional

from v6_voice import DEMO, REPO, StandInVoice, still_eyes

from muthis.v6 import app
from muthis.v6.stage_process import ELECTRON, SWITCHES, StageProcess, tie_to_us
from muthis.v6.stage_server import StageServer
from muthis.v6.voice import Voice

HEARING_S = 0.42                 # the median wait of the real transcriber after the release
FIRST_SOUND_S = 0.35             # and of the real voice before its first sound


class Ears:
    model = "typed"

    def __init__(self, words: str) -> None:
        self.words = words

    def push(self, pcm: bytes) -> None: ...

    def start(self) -> None: ...

    async def finish(self, wav: Any = None) -> str:
        await asyncio.sleep(HEARING_S)
        return self.words

    async def abort(self) -> None: ...


class QuickVoice(StandInVoice):
    """The stand-in voice, `speed` times faster, so that a row that only looks at behaviour ends sooner."""
    speed = 1.0

    async def feed(self, text: str, *, flush: bool = False) -> None:
        times, keep = self._on_times, self._audio_s
        self._on_times = lambda chars, starts, lengths: times(
            chars, [int(keep * 1000 + (s - keep * 1000) / self.speed) for s in starts], [max(1, int(n / self.speed)) for n in lengths])
        await super().feed(text, flush=flush)
        self._on_times, self._audio_s = times, keep + (self._audio_s - keep) / self.speed


class Silence:
    """A microphone in a silent room."""

    def __init__(self, on_block: Callable[..., None]) -> None:
        self._on_block = on_block

    def start(self) -> None:
        self._on_block(b"\1\0" * 16000)

    def stop(self) -> None: ...

    close = stop


def try_words(path: str) -> int:
    """Other instructions for one run: a JSON list of [old, new]. The program itself is not touched. Returns their length."""
    from muthis.v6 import prompt
    from muthis.v6.vendors import anthropic_models, openai_models
    system = prompt.SYSTEM
    for old, new in json.loads(Path(path).read_text(encoding="utf-8")):
        tools = [t for t in (*prompt.TOOLS, prompt.SCENE) if old in t["description"]]
        beside = [k for k in ("FRONT_FILE", "ELEMENTS_HEAD", "SCENES_HEAD") if old in getattr(prompt, k)]
        labels = [k for k, text in prompt.RESULTS.items() if text == old]
        assert (old in system) + len(tools) + len(beside) + len(labels) == 1, f"not there exactly once: {old[:60]!r}"
        prompt.RESULTS.update(dict.fromkeys(labels, new))
        for k in beside:
            setattr(prompt, k, getattr(prompt, k).replace(old, new))
        system = system.replace(old, new)
        for tool in tools:
            tool["description"] = tool["description"].replace(old, new)
    prompt.SYSTEM = openai_models.SYSTEM = anthropic_models.SYSTEM = system
    return prompt.fixed_characters(stage=False)


class Talk:
    """`async with Talk(...) as talk: turn = await talk.say("...")`"""

    def __init__(self, shots: dict, *, model: str, purse: Any, screen: str, file: str = "", stage: bool = False,
                 speed: float = 8.0, toolbox: Any = None, hold_s: float = 1.2, visible: bool = False, **parts: Any) -> None:
        """`parts` go to `app.build` in place of the stand-ins; None takes the stand-in away, so that the real part is built."""
        self.shots, self.stage, self.speed, self.hold_s, self.visible = shots, stage, speed, hold_s, visible
        self.words, self.messages, self.tools, self.ran, self.sessions = "", [], [], [], []
        self.started = time.monotonic()
        stand_ins = {"open_microphone": Silence, "eyes": still_eyes(shots[screen], file), "make_transcriber": lambda: Ears(self.words),
                     "make_voice": self._voice, "toolbox": toolbox, **parts}
        self.core = app.build(asyncio.get_running_loop(), model=model, screen=(1920, 1080), budget=purse,
                              **{name: part for name, part in stand_ins.items() if part is not None})
        self.core.mouse = lambda: (960, 1000)
        self.core.hub.add(self)
        self.hub, self.server, self.process = self.core.hub, None, None
        self._listen()

    def _voice(self, **callbacks: Any) -> Voice:
        def session(on_times: Any) -> QuickVoice:
            self.sessions.append(QuickVoice(on_times, [FIRST_SOUND_S]))
            self.sessions[-1].speed = self.speed
            return self.sessions[-1]
        return Voice(session, **callbacks)

    def _listen(self) -> None:
        """Keep every tool call with its result, and what really went into the sandbox."""
        box = self.core.toolbox
        run, sandbox = box.run, box._in_sandbox

        async def noted(call: Any, view: Any) -> Any:
            row = {"name": call.name, "args": call.args, "status": "cut", "data": "", "turn": self.core.number}
            self.tools.append(row)
            result = await run(call, view)
            row.update(status=result.status, data=result.data)
            return result

        async def watched(args: dict) -> Any:
            outcome = await sandbox(args)
            self.ran.append({"code": args.get("code"), "files": [f["name"] for f in args.get("files") or []],
                             "exit": outcome.exit_code, "out": outcome.stdout_tail, "err": outcome.stderr_tail, "turn": self.core.number})
            return outcome
        box.run, box._in_sandbox = noted, watched

    def deliver(self, t: str, turn: int, fields: dict) -> None:
        if t == "result" and "data" in fields["body"]:                       # a record keeps the size of a picture, not the picture
            fields = {**fields, "body": {**fields["body"], "data": len(fields["body"]["data"])}}
        self.messages.append((round(time.monotonic() - self.started, 3), turn, t, fields))

    async def __aenter__(self) -> "Talk":
        if self.stage:
            await self._open_stage()
        await self.core.brain.warm()
        await asyncio.sleep(0.6)
        return self

    async def _open_stage(self) -> None:
        folder = REPO / "stage"

        async def hidden(_: Path, env: dict) -> Any:
            process = await asyncio.create_subprocess_exec(str(folder / ELECTRON), *SWITCHES, str(REPO / "scripts/v6_hidden_stage.cjs"),
                                                           env=env, cwd=str(folder), stdin=-3, stdout=-3, stderr=-3)
            tie_to_us(process.pid)
            return process
        self.server = StageServer(self.hub)
        await self.server.start()
        self.process = StageProcess(self.server, folder, **({} if self.visible else {"start": hidden}))
        self.process.start()
        await until(lambda: self.hub.stage_ready, 20)
        if not self.visible and (folder / "desktop" / "results.mjs").exists():
            self.hub.result_drawn()                      # a hidden window paints no frame, so this stage cannot say that it shows results

    async def __aexit__(self, *_: Any) -> None:
        if self.process:
            await self.process.close()
        await self.core.aclose()
        if self.server:
            await self.server.close()

    # ── what he does ──

    def look_at(self, screen: str, file: str = "") -> None:
        self.core.eyes = still_eyes(self.shots[screen], file)

    async def open(self, scene: str, **values: Any) -> None:
        """A scene that is already open when the row begins."""
        hub = self.hub
        hub.begin(hub.live, cancelled=False)
        hub.scene, hub.scene_state = scene, None
        hub.send(hub.live, "scene.open", scene=scene, set=values)
        await until(lambda: hub.scene_state, 20)

    async def press(self, words: str) -> Any:
        """F9 down, the question, F9 up. Returns the turn while it is still working."""
        self.words = words
        self.core.press()
        await asyncio.sleep(self.hold_s)
        self.core.release()
        return self.core.turn

    async def say(self, words: str) -> dict:
        turn = await self.press(words)
        await self.core.settle()
        await asyncio.sleep(0.15 if self.stage else 0)         # the last message of the stage
        return self.told(turn)

    def told(self, turn: Any) -> dict:
        """Everything a judge looks at."""
        n = turn.number
        return {"asked": turn.words, "reply": turn.reply, "line": turn._line, "cut": turn.time.cut,
                "heard": turn.voice.heard_text() if turn.time.cut else turn.reply,
                "marks": [{**m, "box": list(m["box"])} for m in turn.marks], "calls": turn.time.model_calls,
                "tools": [{k: v for k, v in t.items() if k != "turn"} for t in self.tools if t["turn"] == n],
                "ran": [{k: v for k, v in r.items() if k != "turn"} for r in self.ran if r["turn"] == n],
                "messages": [(at, t, f) for at, m, t, f in self.messages if m == n and not (t == "state" and "level" in f)],
                "scene": self.hub.scene_state, "refused": list(self.core.refused),
                "times": {k: round(turn.time.after_release(k), 3) for k in turn.time.at if turn.time.released},
                "cost_usd": round(turn.time.cost_usd, 6)}


async def until(ready: Callable[[], Any], limit_s: float) -> bool:
    end = time.monotonic() + limit_s
    while not ready():
        if time.monotonic() > end:
            return False
        await asyncio.sleep(0.005)
    return True


# ── what a judge reads ──

_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩٫", "0123456789.")
_ONES = {"صفر": 0, "واحد": 1, "وحده": 1, "اثنين": 2, "ثنين": 2, "ثلاثه": 3, "ثلاث": 3, "اربعه": 4, "اربع": 4, "خمسه": 5, "خمس": 5,
         "سته": 6, "ست": 6, "سبعه": 7, "سبع": 7, "ثمانيه": 8, "ثماني": 8, "ثمان": 8, "تسعه": 9, "تسع": 9, "عشره": 10, "عشر": 10,
         "عشرين": 20, "ثلاثين": 30, "اربعين": 40, "خمسين": 50, "ستين": 60, "سبعين": 70, "ثمانين": 80, "تسعين": 90, "ميه": 100,
         "ثانيتين": 2, "فولتين": 2, "امبيرين": 2}
_FORMS = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ة": "ه", "ى": "ي", "ـ": None})


def same(text: str) -> str:
    """One spelling: digits, alef, ta marbuta, no vowel signs, lower case."""
    return re.sub("[\u064b-\u0652]", "", text.translate(_DIGITS).translate(_FORMS)).casefold()


def numbers(text: str) -> list[float]:
    """The numbers of a sentence, in digits or in simple words («صفر فاصلة سبعة»)."""
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", same(text))
    found = [float(n) for n in re.findall(r"(?<![\w.])\d+(?:\.\d+)?", text)]
    words = [w[1:] if w.startswith("و") and w[1:] in _ONES else w for w in re.findall(r"\w+", text)]
    i = 0
    while i < len(words):
        if words[i] not in _ONES:
            i += 1
            continue
        value, i = float(_ONES[words[i]]), i + 1
        while i < len(words) and words[i] in _ONES and _ONES[words[i]] >= 20 and value < 10:
            value, i = value + _ONES[words[i]], i + 1
        if i + 1 < len(words) and words[i] == "فاصله" and words[i + 1] in _ONES:
            i, tail = i + 1, ""
            while i < len(words) and words[i] in _ONES:
                tail, i = tail + str(_ONES[words[i]]), i + 1
            value = float(f"{int(value)}.{tail}")
        found.append(value)
    return found


def near(said: float, known: float) -> bool:
    """The same number, rounded the way it was said."""
    places = len(str(said).split(".")[1]) if said != int(said) else 0
    return abs(said - known) <= 0.5 * 10 ** -places + 1e-9 or abs(said - known) <= 0.02 * abs(known)


def sentences(text: str) -> list[str]:
    text = re.sub(r"\.\s+(حسب [\w-]+(?:\.[\w-]+)+)", r"، \1", text)               # the site that the program names belongs to the sentence before it
    return [s for s in re.split(r"(?<!\d)[.!?؟]+(?=\s|$)|(?<=\d)[.](?=\s|$)|\n", text) if re.search(r"\w", s)]


__all__ = ["DEMO", "Talk", "near", "numbers", "same", "sentences", "until"]

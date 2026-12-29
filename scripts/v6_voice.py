"""Drives the real v6 core with recorded clips, one held F9 at a time, and prints one line of times for each turn.

    python scripts/v6_voice.py free pointing search cut            one turn of each kind, silent stand-in voice
    python scripts/v6_voice.py free pointing --times 20 --voice real --model gpt-6-luna/none
    python scripts/v6_voice.py --estimate free pointing search --times 20

What is real: the transcriber, the model, the tools, the timing and, with `--voice real`, the ElevenLabs voice and
the speakers. The microphone is a clip played at its own speed. The screen is a generated page (`race_screens.py`),
never the user's own: `--screen still` hands its picture to the core, `--screen live` shows it full screen in a
private Edge window, so that the capture, the element tree and the text recognition run for real.

The stand-in voice waits as long as the real one did before its first sound (`--first-sound`), then plays silence at the
measured speed. Every line and every record says which voice was used.

Clips and records stay in `~/Desktop/muthis_voice`, outside the public repository. The script has its own spending
limit and leaves the daily ledger alone. It never attaches the durable log.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import random
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO / "src"), str(REPO / "scripts")]

from dotenv import load_dotenv  # noqa: E402
from PIL import Image  # noqa: E402

import race_screens  # noqa: E402
from muthis.v6 import app, vendors  # noqa: E402
from muthis.v6.elements import Element, ElementReader, RawTree  # noqa: E402
from muthis.v6.memory import Memory  # noqa: E402
from muthis.v6.screen import Eyes, thumb  # noqa: E402
from muthis.v6.voice import CHARS_PER_S, TimedSession, Voice  # noqa: E402
from muthis.voice_probe import ClipStreamFactory, clip_refusal, read_clip  # noqa: E402

HOME = Path.home() / "Desktop" / "muthis_voice"
RESULTS = HOME / "results" / "v6"
SCREENS = Path.home() / "Desktop" / "muthis_v6_race" / "screens"
ROLES = {"menu item": "menu", "item": "item", "row": "row", "switch": "switch"}

# kind -> the clip, the page that is on the screen, the box that a correct mark hits
KINDS = {
    "free": ("b0_toolfree.wav", "form2", ""),
    "pointing": ("b0_pointing.wav", "form4", "save"),
    "code": ("b0_code.wav", "code1", ""),
    "search": ("b0_search.wav", "form2", ""),
    "cut": ("b0_code.wav", "code1", ""),
}
# USD for one turn, for the estimate printed before a run: measured on 29 December 2026, rounded up.
EXPECTED = {"free": 0.004, "pointing": 0.004, "code": 0.006, "search": 0.02, "cut": 0.006}


class Limit:
    """This run's own purse, in the place of the daily ledger."""

    def __init__(self, usd: float) -> None:
        self.usd, self.spent = usd, 0.0

    def can_afford(self) -> bool:
        return self.spent < self.usd

    def record_turn(self, row: Any) -> None:
        self.spent += row.cost_usd


class RealVoice(TimedSession):
    """The product's session. It only notes when the sound stopped after a cut."""
    silent_at: Optional[float] = None

    async def abort(self) -> None:
        await super().abort()
        self.silent_at = self.silent_at or time.monotonic()


class StandInVoice:
    """Silence with the times of a real voice. It costs nothing."""

    def __init__(self, on_times: Any, first_sound: list[float]) -> None:
        self._on_times, self._first = on_times, random.choice(first_sound)
        self._started: Optional[float] = None
        self._audio_s, self._stopped, self.silent_at = 0.0, None, None

    async def open(self) -> None:
        await asyncio.sleep(0.4)

    async def feed(self, text: str, *, flush: bool = False) -> None:
        now = time.monotonic()
        self._started = self._started or now + self._first
        self._audio_s = max(self._audio_s, now - self._started)
        step = 1000 / CHARS_PER_S
        base = self._audio_s * 1000
        self._on_times(list(text), [int(base + i * step) for i in range(len(text))], [int(step)] * len(text))
        self._audio_s += len(text) / CHARS_PER_S

    def played_seconds(self) -> float:
        if self._started is None:
            return 0.0
        return max(0.0, min((self._stopped or time.monotonic()) - self._started, self._audio_s))

    async def close(self) -> None:
        while self._started is not None and self._stopped is None and self.played_seconds() < self._audio_s:
            await asyncio.sleep(0.01)

    async def abort(self) -> None:
        self._stopped = self.silent_at = self._stopped or time.monotonic()


def load_screens() -> dict[str, dict]:
    if not (SCREENS / "screens.json").is_file():
        race_screens.make_screens(SCREENS)
    return {s["id"]: s for s in json.loads((SCREENS / "screens.json").read_text(encoding="utf-8"))}


def still_eyes(shot: dict) -> Eyes:
    """The generated page as a picture, with the element list its page declares."""
    picture = Image.open(SCREENS / f"{shot['id']}.png").convert("RGB")
    elements = [Element(ROLES.get(e["role"], e["role"]), e["name"], tuple(round(v) for v in e["box"]),
                        3 if e["role"] == "text" else 1)
                for e in shot["elements"] if e["name"]]
    tree = RawTree(f"{shot['title']} - Microsoft Edge", elements, None)
    return Eyes(ElementReader(screen=picture.size, backend=lambda _: tree, mouse=lambda: (960, 1000)),
                grab=lambda: thumb(picture))


class Drive:
    def __init__(self, args: argparse.Namespace) -> None:
        self.args, self.limit = args, Limit(args.budget)
        self.shots = load_screens()
        self.eyes: dict[str, Eyes] = {}
        self.records: list[dict] = []
        self.sessions: list[Any] = []
        self.done: Optional[Any] = None
        self.messages: list[tuple] = []

    def make_voice(self, hub: Any):
        def build(**callbacks: Any) -> Voice:
            def session(on_times: Any) -> Any:
                if self.args.voice == "real":
                    made = RealVoice(on_times=on_times, api_key=os.environ["ELEVENLABS_API_KEY"],
                                     voice_id=os.getenv("ELEVENLABS_VOICE_ID") or app.DEFAULT_VOICE_ID,
                                     model_id=os.getenv("ELEVENLABS_MODEL_ID") or app.DEFAULT_MODEL_ID,
                                     voice_settings=app.voice_settings())
                else:
                    made = StandInVoice(on_times, self.args.first_sound)
                self.sessions.append(made)
                return made
            return Voice(session, **callbacks)
        return build

    def deliver(self, t: str, turn: int, fields: dict) -> None:
        self.messages.append((turn, t, fields))

    async def run(self) -> None:
        loop = asyncio.get_running_loop()
        plan = [kind for _ in range(self.args.times) for kind in self.args.kinds]
        clips = {kind: read_clip(HOME / KINDS[kind][0]) for kind in self.args.kinds}
        microphone = ClipStreamFactory(b"")
        core = app.build(loop, model=self.args.model, open_microphone=microphone, screen=(1920, 1080),
                         on_done=self._finished, budget=self.limit, make_voice=None, eyes=None)
        core.make_voice = self.make_voice(core.hub)
        core.hub.add(self)
        window = None
        if self.args.screen == "live":
            window = race_screens.Window()
            await window.open()
            core.eyes = Eyes(ElementReader(screen=(1920, 1080)))
            core.eyes._elements.warm()
        await core.brain.warm()
        await asyncio.sleep(1.0)
        try:
            for index, kind in enumerate(plan):
                if not self.limit.can_afford():
                    print(f"stopped: {self.limit.spent:.3f} USD spent")
                    break
                page = KINDS[kind][1]
                if window:
                    await window.show(page)
                else:
                    core.eyes = self.eyes.setdefault(page, still_eyes(self.shots[page]))
                core.memory = Memory()
                microphone._pcm = clips[kind]
                await self._turn(core, microphone, kind, index)
                await asyncio.sleep(self.args.pause)
        finally:
            await core.aclose()
            if window:
                await window.close()

    def _finished(self, turn: Any) -> None:
        self.done = turn

    async def _turn(self, core: Any, microphone: ClipStreamFactory, kind: str, index: int) -> None:
        self.messages.clear()
        await asyncio.to_thread(core.press)
        await asyncio.to_thread(microphone.last.delivered.wait)
        core.release()
        turn, silence = core.turn, None
        if kind == "cut":
            end = time.monotonic() + 25
            while turn.live and turn.voice.position_ms() < 1500 and time.monotonic() < end:
                await asyncio.sleep(0.005)
            session, pressed = self.sessions[-1], time.monotonic()
            await asyncio.to_thread(core.press)
            while session.silent_at is None and time.monotonic() - pressed < 3:
                await asyncio.sleep(0.001)
            silence = session.silent_at - pressed if session.silent_at else None
            core.release()                            # a tap: it only stops the voice
        await core.settle()
        self._record(turn, kind, index, silence)

    def _record(self, turn: Any, kind: str, index: int, silence: Optional[float]) -> None:
        target = KINDS[kind][2]
        box = self.shots[KINDS[kind][1]]["boxes"].get(target) if target else None
        hits = [bool(box) and box[0] <= (m["box"][0] + m["box"][2]) / 2 <= box[2]
                and box[1] <= (m["box"][1] + m["box"][3]) / 2 <= box[3] for m in turn.marks]
        times = {name: round(turn.time.after_release(name), 3) for name in turn.time.at if turn.time.released}
        row = {"kind": kind, "index": index, "times": times, "cost_usd": round(turn.time.cost_usd, 6),
               "calls": turn.time.model_calls, "tools": turn.time.tools, "cut": turn.time.cut, "hit": hits,
               "prepared": getattr(turn.thought, "prepared", None), "words": len(turn.reply.split()),
               "characters": turn.voice.characters, "line": turn._line, "hearing": turn.transcriber.model,
               "silence_s": silence and round(silence, 4), "reply": turn.reply, "heard": turn.words}
        self.records.append(row)
        print(f"{kind:9} {turn.time.line()}" + (f" | marks {hits}" if turn.marks or box else "")
              + (f" | F9 to silence {silence * 1000:.0f} ms" if silence is not None else ""))
        print(f"          he said: {turn.words}\n          answer:  {turn.reply}"
              + (f"\n          line:    {turn._line}" if turn._line else ""), flush=True)

    def summary(self) -> None:
        print(f"\nvoice: {self.args.voice}, screen: {self.args.screen}, model: {self.args.model}, "
              f"{self.limit.spent:.4f} USD, {sum(r['characters'] for r in self.records)} characters spoken")
        print(f"{'':10}{'n':>3}" + "".join(f"{name:>20}" for name in ("transcript", "first_token", "first_word", "useful_word",
                                                                       "first_mark", "end")) + "     (median / P95, s)")
        for kind in dict.fromkeys(r["kind"] for r in self.records):
            rows = [r for r in self.records if r["kind"] == kind]
            cells = ""
            for name in ("transcript", "first_token", "first_word", "useful_word", "first_mark", "end"):
                values = [r["times"][name] for r in rows if name in r["times"]]
                cells += f"{(f'{statistics.median(values):.2f} / {p95(values):.2f}' if values else '-'):>20}"
            print(f"{kind:10}{len(rows):>3}{cells}")
            silence = [r["silence_s"] for r in rows if r["silence_s"]]
            if silence:
                print(f"{'':13}F9 to silence: {statistics.median(silence) * 1000:.0f} / {p95(silence) * 1000:.0f} ms")

    def save(self) -> Path:
        RESULTS.mkdir(parents=True, exist_ok=True)
        path = RESULTS / f"{datetime.now():%Y-%m-%d_%H%M%S}_{self.args.model.replace('/', '-')}_{self.args.voice}.json"
        path.write_text(json.dumps({"model": self.args.model, "voice": self.args.voice, "screen": self.args.screen,
                                    "first_sound_s": self.args.first_sound, "spent_usd": self.limit.spent,
                                    "turns": self.records}, ensure_ascii=False, indent=1), encoding="utf-8")
        return path


def p95(values: list[float]) -> float:
    """The value that 95 of 100 stay under; with fewer than 20 values that is the slowest one."""
    return sorted(values)[min(len(values) - 1, int(0.95 * len(values)))]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("kinds", nargs="+", choices=list(KINDS))
    parser.add_argument("--times", type=int, default=1)
    parser.add_argument("--model", default=vendors.DEFAULT)
    parser.add_argument("--voice", choices=("stand-in", "real"), default="stand-in")
    parser.add_argument("--screen", choices=("still", "live"), default="still")
    parser.add_argument("--first-sound", type=float, nargs="+", default=[0.35],
                        help="measured waits for the first sound; the stand-in picks one for each turn")
    parser.add_argument("--budget", type=float, default=2.0)
    parser.add_argument("--pause", type=float, default=0.5)
    parser.add_argument("--estimate", action="store_true", help="print the expected cost and stop")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()
    load_dotenv(REPO / ".env")
    expected = args.times * sum(EXPECTED[kind] for kind in args.kinds)
    print(f"{args.times * len(args.kinds)} turns, expected cost {expected:.3f} USD, stops at {args.budget} USD", flush=True)
    if args.estimate:
        return 0
    for kind in args.kinds:
        problem = clip_refusal(HOME / KINDS[kind][0])
        if problem:
            print(problem)
            return 2
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING, format="          %(name)s %(message)s",
                        stream=sys.stdout)
    for name in app.QUIET + ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)
    sys.stdout.reconfigure(encoding="utf-8")
    drive = Drive(args)
    asyncio.run(drive.run())
    drive.summary()
    print("saved", drive.save())
    return 0


if __name__ == "__main__":
    sys.exit(main())

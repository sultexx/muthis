"""Thirty minutes without a person and without a paid call: the program itself, with a scripted model, looked at by the flight recorder.

    python scripts/v6_alone.py --minutes 35 python scripts/v6_endure.py
    python scripts/v6_alone.py python scripts/v6_endure.py --minutes 3        a short one, to try the script itself
    python scripts/v6_alone.py python scripts/v6_endure.py --only cut 30       F9 while he speaks, thirty times: how soon it is silent
    python scripts/v6_alone.py python scripts/v6_endure.py --only run 15       how soon the result stands on the way to the screen after the run

Real: the core, the visible stage, the screen capture with its element list and text recognition, the voice of Windows (without sound,
`--aloud` to hear it), Docker, the files. Stand-in: the model (a script, at the speed of the real one), the microphone (recorded clips),
the hearing (the words of the clip, after a delay that was really measured), and the closed Docker (its address is a wrong one for one turn).
Nothing leaves the laptop. The page on the screen is generated. Records stay in `~/Desktop/muthis_voice/results/endure`.
"""

from __future__ import annotations

import argparse
import array
import asyncio
import json
import logging
import os
import random
import sys
import time
from datetime import datetime
from pathlib import Path
from statistics import median
from typing import Any

sys.path[:0] = [str(Path(__file__).resolve().parent)]

import race_screens  # noqa: E402
import v6_flight  # noqa: E402
from v6_joint import commit, with_files  # noqa: E402
from v6_talk import Talk, until  # noqa: E402
from v6_voice import RESULTS, Limit, load_screens, p95, read_clip, spoken_clip  # noqa: E402

from muthis.v6 import app, flight, windows_voice  # noqa: E402
from muthis.v6.elements import ElementReader  # noqa: E402
from muthis.v6.player import Player  # noqa: E402
from muthis.v6.screen import Eyes  # noqa: E402
from muthis.v6.stage_process import pids, tie_to_us  # noqa: E402
from muthis.v6.vendors.base import Finished, Price, Setting, TextDelta, ToolCall  # noqa: E402
from muthis.v6.voice import Voice  # noqa: E402
from muthis.v6.windows_voice import WindowsSession  # noqa: E402
from muthis.voice_probe import ClipStreamFactory  # noqa: E402

HOME = RESULTS.parent / "endure"
FIRST_TOKEN_S, CHARS_A_SECOND = 0.65, 400.0                 # the real model on this laptop, medians of the saved records
HEARD_S = (0.42, 0.55, 0.61, 0.74, 0.98, 1.6)               # delays of the real hearing after a release

PRIMES = "count = sum(all(n % d for d in range(2, int(n ** .5) + 1)) for n in range(2, 10000))\nprint(count)"
BROKEN = 'total = 0\nfor n in range(5):\n    total += n\npritn(total)'
LONG = ("هذي دائرة فيها أربع مقاومات ومصدرين. نبدأ من المصدر الأول، التيار يطلع منه ويمر بالمقاومة الأولى. بعدها يوصل عند النقطة ألف وينقسم قسمين. "
        "قسم ينزل للأرض، وقسم يكمل للمقاومة الثانية. وكل ما كبرت المقاومة قل التيار اللي يمر فيها.")
FENCE = "كتبت لك دالة تحسب الوسيط.\n```python\ndef median(values):\n    rows = sorted(values)\n    return rows[len(rows) // 2]\n```\n"


def call(name: str, /, **args: Any) -> ToolCall:
    return ToolCall(f"call-{random.random():.12f}", name, args)


# kind -> (the clip, what the model writes in each request, the page, what must have happened)
KINDS: dict[str, tuple[str, list[list[Any]], str, str]] = {
    "point": ("وين زر الدفع؟", [["هنا [[circle e3]] زر الدفع تحت."]], "form2", "spoke"),
    "plain": ("كم يوم في السنة الكبيسة؟", [["فيها ثلاثمية وستة وستين يوم."]], "form2", "spoke"),
    "run": ("شغل لي هذا الكود وورني النتيجة", [[call("run_code", code=PRIMES)], ["طلع العدد ألف ومئتين وتسعة وعشرين."]], "code1", "ran"),
    "error": ("وش الغلط هنا؟", [[call("run_code", code=BROKEN)], ["الاسم مكتوب غلط، صححته لك."]], "code2", "ran"),
    "write": ("اكتب كود بايثون يحسب كم عدد أولي تحت عشرة آلاف، وشغله، وقل لي الجواب", [[FENCE]], "code3", "shown"),
    "open": ("افتح لي الدائرة الكهربائية", [[call("scene", do="open", name="circuit")], ["فتحت لك الدائرة."]], "form2", "opened"),
    "change": ("غير المقاومة الثانية إلى ستة آلاف أوم، وقل لي كم صار الجهد", [[call("scene", do="set", set={"R2": 6000})], ["تغيرت المقاومة ونزل الجهد."]], "form2", "opened"),
    "close": ("تمام، شكرا لك", [[call("scene", do="close")], ["العفو."]], "form2", "closed"),
    "long": ("اشرح لي الدائرة بالتفصيل، خطوة خطوة", [[LONG]], "form4", "spoke"),
}
SCENES = ("circuit", "engine", "servo", "gears", "cpu", "rc", "esp32_s3")
SAVED = ("servo", "esp32_s3")
PHASES = ("hearing", "thinking", "tool", "speaking", "scene")


def plan(turns: int, cuts: int, restarts: int) -> list[dict]:
    """The same mixture for every length: a third opens a scene, a third closes it, the rest asks, runs and writes. The cuts take turns
    through the phases."""
    mixture = ["open", "close", "run", "open", "close", "point", "open", "change", "close", "error", "open", "close", "long", "open", "close", "write", "open", "close"]
    rows = [{"kind": mixture[n % len(mixture)]} for n in range(turns)]
    for n, row in enumerate([row for row in rows if row["kind"] == "open"]):
        row["scene"] = SCENES[n % len(SCENES)]
    for row, following in zip(rows, rows[1:]):
        if following["kind"] == "change":
            row["scene"] = "circuit"
    places = {"tool": ("run", "error"), "scene": ("open",), "speaking": ("long",)}
    for n in range(cuts):
        phase = PHASES[n % len(PHASES)]
        free = [i for i, row in enumerate(rows) if "cut" not in row and row["kind"] in places.get(phase, ("point", "write", "change", "run"))
                and i * cuts >= n * turns * 0.8]
        if free:
            rows[free[0]]["cut"] = phase
    for n in range(restarts):
        rows[(n + 1) * turns // (restarts + 1)]["restart"] = True
    runs = [row for row in rows[turns // 2:] if row["kind"] == "run" and "cut" not in row]
    if runs:
        runs[0]["docker"] = "closed"
    return rows


class ScriptedModel:
    """Writes what the plan says, at the speed of the real one. Costs nothing."""
    setting = Setting("script", "script", "none", Price(0, 0, 0, 0, "", ""))

    def __init__(self) -> None:
        self.script: list[list[Any]] = []

    def begin(self, history: Any, tools: Any = ()) -> "ScriptedThought":
        return ScriptedThought(self)

    async def warm(self) -> None: ...

    aclose = warm


class ScriptedThought:
    extra_cost, prepared = 0.0, True

    def __init__(self, model: ScriptedModel) -> None:
        self._model = model

    def prepare(self, context: Any, *, early: bool = True) -> None: ...

    async def _write(self) -> Any:
        await asyncio.sleep(random.uniform(0.8, 1.6) * FIRST_TOKEN_S)
        for piece in self._model.script.pop(0) if self._model.script else ["تمام."]:
            if isinstance(piece, str):
                for i in range(0, len(piece), 6):
                    yield TextDelta(piece[i:i + 6])
                    await asyncio.sleep(6 / CHARS_A_SECOND)
            else:
                yield piece
        yield Finished(0.0, "script")

    def ask(self, words: str) -> Any:
        return self._write()

    def answer_tools(self, results: Any, *, final: bool = False) -> Any:
        return self._write()

    async def close(self) -> None: ...


class Heard:
    """The words of the clip, as late as the real hearing brought them."""
    model = "recorded"

    def __init__(self, words: str) -> None:
        self.words = words

    def push(self, pcm: bytes) -> None: ...

    def start(self) -> None: ...

    async def finish(self, wav: Any = None) -> str:
        await asyncio.sleep(random.choice(HEARD_S))
        return self.words

    async def abort(self) -> None: ...


class Whisper(Player):
    """The player of the program, 40 times quieter: the device, the clock and the queue work, and nobody has to listen for half an hour."""

    def feed(self, pcm: bytes) -> None:
        super().feed(array.array("h", (v // 40 for v in array.array("h", pcm))).tobytes())


class Endure(Talk):
    def __init__(self, shots: dict, aloud: bool) -> None:
        self.microphone, self.model, self.silent_at = ClipStreamFactory(b""), ScriptedModel(), 0.0
        player = (lambda: Player(windows_voice.RATE)) if aloud else (lambda: Whisper(windows_voice.RATE))
        super().__init__(shots, model="gpt-6-luna/none", purse=Limit(1.0), screen="form2", stage=True, visible=True, open_microphone=self.microphone,
                         make_transcriber=lambda: Heard(self.words), eyes=Eyes(ElementReader(screen=(1920, 1080))), brain=self.model,
                         make_voice=lambda **events: Voice(lambda on_times: WindowsSession(on_times=on_times, player_factory=player), **events))
        abort = WindowsSession.abort

        async def noted(session: Any) -> None:
            await abort(session)
            self.silent_at = self.silent_at or time.monotonic()
        WindowsSession.abort = noted

    async def down(self) -> None:
        """F9 goes down in its own thread, like the keyboard's."""
        self.pressed_at, self.silent_at, before = time.monotonic(), 0.0, self.microphone.last
        await asyncio.to_thread(self.core.press)
        await until(lambda: self.microphone.last is not before, 5)

    async def press(self, words: str) -> Any:
        self.words, self.microphone._pcm = words, read_clip(spoken_clip(words, "joint"))
        await self.down()
        await asyncio.to_thread(self.microphone.last.delivered.wait)
        self.core.release()
        return self.core.turn


async def cut(talk: Endure, turn: Any, phase: str) -> dict:
    """F9 in the middle of `phase`. What it was cut in, how soon it was silent, and what the old turn still sent."""
    mine = lambda name: any(n == turn.number and t == name for _, n, t, _ in talk.messages)     # noqa: E731
    ready = {"hearing": lambda: True, "thinking": lambda: bool(turn.words), "tool": lambda: mine("tool"),
             "speaking": lambda: turn.voice.heard_text().count(" ") >= 5, "scene": lambda: mine("scene.open")}[phase]
    reached = await until(lambda: ready() or not turn.live, 20) and turn.live
    if phase == "tool":
        await asyncio.sleep(0.25)                           # the container is up
    sounding, sent = turn.voice.heard_text() != "", len(talk.messages)
    talk.microphone._pcm = b"\0\0" * 3200                   # a tap: it says nothing and only stops him
    await talk.down()
    at = time.monotonic()
    talk.core.release()
    await until(lambda: talk.silent_at, 1.0)
    await talk.core.settle()
    await asyncio.sleep(1.5)                                # whatever is late may come now
    late = [t for when, n, t, _ in talk.messages[sent:] if n == turn.number and when > at - talk.started + 0.02 and t != "turn.cancel"]
    return {"reached": bool(reached), "late": late, **({"silence_s": round(talk.silent_at - talk.pressed_at, 4)} if sounding and talk.silent_at else {})}


def right(row: dict, turn: dict, open_now: str) -> tuple[bool, str]:
    kind, want = row["kind"], KINDS[row["kind"]][3]
    if row.get("cut"):
        return row["reached"] and not row["late"] and row.get("silence_s", 0) <= 0.1, f"cut in {row['cut']}: reached {row['reached']}, late {row['late']}, silent after {row.get('silence_s')}"
    if row.get("docker"):
        return all(r["exit"] is None for r in turn["ran"]) and bool(turn["reply"]), f"closed Docker: {[t['status'] for t in turn['tools']]}"
    spoke = bool(turn["reply"]) and turn["heard"] == turn["reply"]
    done = {"spoke": True, "ran": [r["exit"] for r in turn["ran"]] == [1 if kind == "error" else 0], "opened": open_now == ("part" if row.get("scene") in SAVED else row.get("scene", "circuit")), "closed": not open_now,
            "shown": any(t == "result" for _, t, _ in turn["messages"])}[want]
    return spoke and done, f"spoke {spoke}, {want} {done}" + (f" {[t['status'] for t in turn['tools']]}" if turn["tools"] else "")


async def run(args: argparse.Namespace, path: Path) -> list[dict]:
    window, rows = with_files(race_screens.Window()), args.rows or plan(args.turns, args.cuts, args.restarts)
    for words, *_ in KINDS.values():
        spoken_clip(words, "joint")
    flight.start(HOME / "flight" / path.stem, model="script", commit=commit())
    await windows_voice.warm()
    await window.open()
    tie_to_us(window._edge.pid)                             # it covers his whole screen: it must never outlive this script
    done, docker_host = [], os.environ.get("DOCKER_HOST")
    try:
        page = "form2"
        await shown(window, page)
        async with Endure(load_screens(), args.aloud) as talk:
            app.record(talk.core, talk.server)
            talk.core.eyes._elements.warm()
            await asyncio.sleep(1.5)
            began = time.monotonic()
            for n, row in enumerate(rows):
                await asyncio.sleep(max(0.0, began + n * args.minutes * 60 / len(rows) - time.monotonic()))
                words, script, wanted, _ = KINDS[row["kind"]]
                if wanted != page:
                    page, row["behind"] = wanted, not await shown(window, wanted)
                if row.get("restart"):
                    old, scene = set(pids()), talk.hub.scene
                    talk.process._process.kill()
                    row["back_s"] = await back(talk, old)
                    row["scene_back"] = await until(lambda: talk.hub.scene == scene, 5) and scene              # noqa: B023
                if row.get("docker"):
                    os.environ["DOCKER_HOST"] = "npipe:////./pipe/muthis-nobody"
                talk.model.script = [[call("scene", do="open", name=row["scene"])], script[1]] if row.get("scene") else [list(part) for part in script]
                row["at_s"] = round(time.monotonic() - began, 1)
                try:
                    turn = await talk.press(words)
                    if row.get("cut"):
                        row.update(await cut(talk, turn, row["cut"]))
                    else:
                        await asyncio.wait_for(talk.core.settle(), 60)
                        await asyncio.sleep(0.5)
                    told = talk.told(turn)
                    row["right"], row["why"] = right(row, told, talk.hub.scene)
                    row["times"], row["line"] = told["times"], told["line"]
                    sheets = [when for when, t, _ in told["messages"] if t == "result"]
                    if told["ran"] and sheets:
                        row["shown_after_s"] = round(sheets[0] - told["ran"][0]["at"], 4)
                except Exception as error:  # noqa: BLE001 - a turn that broke is a finding, and the next one must still work
                    logging.getLogger("endure").exception("turn %d broke", n + 1)
                    row["right"], row["why"] = False, f"broke: {type(error).__name__} {error}"
                finally:
                    if row.get("docker"):
                        os.environ.pop("DOCKER_HOST", None) if docker_host is None else os.environ.update(DOCKER_HOST=docker_host)
                done.append(row)
                path.write_text(json.dumps({"commit": commit(), "minutes": args.minutes, "rows": done}, ensure_ascii=False, indent=1), encoding="utf-8")
                print(f"{row['at_s'] / 60:5.1f} min {'ok  ' if row['right'] else 'FAIL'} {n + 1:2} {row['kind']:6} {row['why']}"
                      + (f", stage back after {row['back_s']:.1f} s, its scene {row['scene_back'] or 'none was open' if row['scene_back'] is not False else 'lost'}" if row.get("back_s") else "")
                      + (", another window in front" if row.get("behind") else ""), flush=True)
            await asyncio.sleep(max(0.0, began + args.minutes * 60 - time.monotonic()))
        return done
    finally:
        await window.close()
        flight.stop()


async def shown(window: Any, page: str) -> bool:
    """False when Windows keeps something in front, like an open panel: the page is on the screen, only the list of its elements is not read."""
    try:
        await window.show(page)
        return True
    except RuntimeError:
        return False


async def back(talk: Endure, old: set[int]) -> float:
    """Seconds until a new stage is ready."""
    since = time.monotonic()
    await until(lambda: not talk.hub.stage_ready, 5)
    await until(lambda: talk.hub.stage_ready and set(pids()) - old, 25)
    return round(time.monotonic() - since, 2)


def memory(events: list[dict], minutes: float) -> str:
    """Core and stage in the fifth minute and in the last one."""
    loads = [e for e in events if e["t"] == "load"]
    if not loads or minutes < 10:
        return "memory: needs at least ten minutes"
    start, out = min(e["at"] for e in loads), []
    for name in ("core_mb", "stage_mb", "threads", "handles", "tasks"):
        early, late = ([e[name] for e in loads if a <= (e["at"] - start) / 1000 < b and e.get(name) is not None] for a, b in ((240, 360), (minutes * 60 - 120, minutes * 60 + 60)))
        if early and late:
            out.append(f"{name} {median(early):.0f} -> {median(late):.0f} ({median(late) / max(1, median(early)) - 1:+.0%})")
    return "minute 5 against the last: " + ", ".join(out)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--minutes", type=float, default=30.0)
    parser.add_argument("--turns", type=int, default=0, help="60 in thirty minutes")
    parser.add_argument("--cuts", type=int, default=-1)
    parser.add_argument("--restarts", type=int, default=-1)
    parser.add_argument("--aloud", action="store_true")
    parser.add_argument("--only", nargs=2, metavar=("WHAT", "TIMES"), help="`cut 30` or `run 15`")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    args.rows = []
    if args.only:
        what, times = args.only[0], int(args.only[1])
        args.rows = [{"kind": "long", "cut": "speaking"} if what == "cut" else {"kind": "run"} for _ in range(times)]
        args.minutes, args.turns, args.cuts, args.restarts = times * 5 / 60, times, times * (what == "cut"), 0
    args.turns = args.turns or max(6, round(args.minutes * 2))
    args.cuts = args.cuts if args.cuts >= 0 else round(args.turns / 4)
    args.restarts = args.restarts if args.restarts >= 0 else round(args.turns / 12)
    logging.basicConfig(level=logging.WARNING, format="   %(name)s %(message)s", stream=sys.stdout)
    random.seed(7)                                          # the same half hour every time
    path = HOME / f"{datetime.now():%Y-%m-%d_%H%M%S}.json"
    HOME.mkdir(parents=True, exist_ok=True)
    print(f"{args.turns} turns in {args.minutes:.0f} minutes, {args.cuts} cuts, {args.restarts} restarts of the stage, no paid call", flush=True)
    rows = asyncio.run(run(args, path))
    events = v6_flight.sessions(v6_flight.read((HOME / "flight" / path.stem).glob("*.jsonl")))[-1]
    print("\n" + v6_flight.page(events) + "\n\n" + memory(events, args.minutes))
    late = [row["shown_after_s"] for row in rows if "shown_after_s" in row]
    if late:
        print(f"result sent after the run ended: median {median(late) * 1000:.0f} ms, P95 {p95(late) * 1000:.0f}, worst {max(late) * 1000:.0f}, n {len(late)}")
    silences = [row["silence_s"] for row in rows if "silence_s" in row]
    if silences:
        print(f"F9 to silence: median {median(silences) * 1000:.0f} ms, P95 {p95(silences) * 1000:.0f}, worst {max(silences) * 1000:.0f}, n {len(silences)}")
    print(f"{sum(r['right'] for r in rows)} of {len(rows)} right, saved {path.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

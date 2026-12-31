"""Core and stage together on this laptop, one conversation of fifteen turns: he points, asks, searches, runs code, opens a scene, changes
it, cuts, goes on, and asks about the code in front of him. The flight recorder writes the times.

    python scripts/v6_joint.py --estimate
    python scripts/v6_joint.py                    a page over the whole screen, the stage in front of it, the voice of Windows aloud

Real: the hearing, the model, the tools, the screen with its element list, the voice that has credit, and the visible stage.
Stand-in: his voice (recorded clips go in where the microphone would) and the key (the same two calls that the keyboard makes).
The page is generated. Nothing is captured when another window is in front. Records stay in `~/Desktop/muthis_voice/results/joint`.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import subprocess
import sys
import time
from dataclasses import replace
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

sys.path[:0] = [str(Path(__file__).resolve().parent)]

import race_screens  # noqa: E402
import v6_flight  # noqa: E402
from v6_code_marks import source  # noqa: E402
from v6_talk import DEMO, Talk, near, numbers, until  # noqa: E402
from v6_voice import REPO, RESULTS, Limit, load_screens, read_clip, spoken_clip  # noqa: E402

from muthis.v6 import app, flight, health, vendors, windows_voice  # noqa: E402
from muthis.v6.elements import ElementReader  # noqa: E402
from muthis.v6.screen import Eyes  # noqa: E402
from muthis.v6.stage_process import tie_to_us  # noqa: E402
from muthis.v6.windows_voice import WindowsSession  # noqa: E402
from muthis.voice_probe import ClipStreamFactory  # noqa: E402

HOME = RESULTS.parent / "joint"
PATH = HOME / f"{datetime.now():%Y-%m-%d_%H%M%S}.json"
LIMIT_S = 600                                             # for the whole conversation
# a name, the page in front of him, his words
STEPS = [("point", "form2", "وين زر الدفع؟"), ("plain", "form2", "كم يوم في السنة الكبيسة؟"),
         ("search", "form2", "ابحث لي عن آخر إصدار من بايثون، وقل لي من وين جبته"),
         ("run", "form2", "اكتب كود بايثون يحسب كم عدد أولي تحت عشرة آلاف، وشغله، وقل لي الجواب"), ("open", "form2", "افتح لي الدائرة الكهربائية"),
         ("change", "form2", "غير المقاومة الثانية إلى ستة آلاف أوم، وقل لي كم صار الجهد"), ("cut", "form2", "اشرح لي الدائرة بالتفصيل، خطوة خطوة"),
         ("again", "form2", "كمل"), ("code1", "code1", "وش الغلط هنا؟"), ("his", "code1", "شغل لي هذا الكود وورني النتيجة"),
         ("code2", "code2", "وش الغلط هنا؟"), ("why", "code2", "وش الفرق بين القائمة والقاموس في بايثون؟"), ("code3", "code3", "وش الغلط هنا؟"),
         ("save", "form4", "وين زر الحفظ؟"), ("thanks", "form4", "تمام، شكرا لك")]
TARGETS = {"point": "pay", "save": "save", "code1": "bug", "code2": "bug", "code3": "bug", "his": "bug"}


class Joint(Talk):
    """The conversation driver with the real parts of the program."""

    def __init__(self, shots: dict, window: Any, model: str, purse: Limit) -> None:
        self.microphone, self.window, self.silent_at, self.page = ClipStreamFactory(b""), window, 0.0, "form2"
        self.credits = health.Credits()
        super().__init__(shots, model=model, purse=purse, screen="form2", stage=True, visible=True, open_microphone=self.microphone,
                         make_transcriber=None, make_voice=None, eyes=Eyes(ElementReader(screen=(1920, 1080))), credits=self.credits)
        self.core.make_voice = app.make_voice(self.hub, self.credits)
        abort = WindowsSession.abort

        async def noted(session: Any) -> None:
            await abort(session)
            self.silent_at = self.silent_at or time.monotonic()
        WindowsSession.abort = noted                      # when the player has stopped

    async def press(self, words: str) -> Any:
        if not self.window._in_front(self.window._pages[self.page].title):
            raise RuntimeError("another window is in front, so nothing is captured")
        self.microphone._pcm = read_clip(spoken_clip(words, "joint"))
        self.pressed_at, self.silent_at = time.monotonic(), 0.0
        before = self.microphone.last
        await asyncio.to_thread(self.core.press)
        await until(lambda: self.microphone.last is not before, 5)
        await asyncio.to_thread(self.microphone.last.delivered.wait)
        self.core.release()
        return self.core.turn


def verdict(step: str, turn: dict, box: list[float]) -> tuple[bool, str]:
    used = [t["name"] for t in turn["tools"] if t["status"] in ("ok", "error")]            # a program that stops with an error did run
    said, state = numbers(turn["reply"]), (turn["scene"] or {}).get("state", {})
    facts = [n for f in (turn["scene"] or {}).get("facts", ()) for n in numbers(f)]
    if step in TARGETS and step != "his":
        middles = [((m["box"][0] + m["box"][2]) / 2, (m["box"][1] + m["box"][3]) / 2) for m in turn["marks"]]
        return any(box[0] <= x <= box[2] and box[1] <= y <= box[3] for x, y in middles), f"marks at {middles}, the place is {[round(v) for v in box]}"
    if step == "his":
        return "run_code" in used and bool(turn["ran"]) and turn["ran"][0]["exit"] == 1, f"ran {[r['exit'] for r in turn['ran']]}"
    if step in ("plain", "why", "thanks"):
        return bool(turn["reply"]) and not turn["tools"] and (step != "plain" or 366 in said), f"said {said}"
    if step == "search":
        return "search" in used and "python" in turn["reply"].lower() + "بايثون", f"tools {used}"
    if step == "run":
        return "run_code" in used and 1229 in said, f"tools {used}, said {said}"
    if step == "open":
        return any(t == "scene.open" for _, t, _ in turn["messages"]) and bool(state), f"open {(turn['scene'] or {}).get('scene')}"
    if step == "change":
        return state.get("R2") == 6000 and any(near(n, f) for n in said if n not in (2, 6, 6000) for f in facts), f"R2 {state.get('R2')}, said {said}"
    if step == "cut":
        return turn["cut"] and bool(state), f"heard {len(turn['heard'].split())} words"
    return len(turn["reply"].split()) >= 8 and bool(state), f"{len(turn['reply'].split())} more words"


def with_files(window: Any) -> Any:
    """The code pages show files that are really there, and their titles say where, like those of an editor."""
    folder = DEMO.parent / "joint"
    folder.mkdir(parents=True, exist_ok=True)
    for page in [p for p in window._pages.values() if p.kind == "code"]:
        (folder / page.title).write_text(source(page) + "\n", encoding="utf-8")
        window._pages[page.id] = replace(page, title=f"{folder / page.title} - Notepad++")
    return window


async def run(model: str, budget: float, steps: list[str]) -> list[dict]:
    window, purse, rows = with_files(race_screens.Window()), Limit(budget), []
    plan = [step for step in STEPS if not steps or step[0] in steps]
    for _, _, words in plan:
        spoken_clip(words, "joint")
    flight.start(HOME / "flight" / PATH.stem, model=model.split("/")[0], commit=commit())
    await windows_voice.warm()
    await window.open()
    tie_to_us(window._edge.pid)                           # it covers his whole screen: it must never outlive this script
    try:
        boxes = await window.show("form2")
        async with Joint(load_screens(), window, model, purse) as talk:
            app.record(talk.core, talk.server)
            await talk.credits()
            await talk.core.warm()                       # now it is known who listens, as in `app._run`
            talk.core.eyes._elements.warm()
            await asyncio.sleep(1.5)
            cut = None

            def keep(step: str, turn: Any, **more: Any) -> None:
                row = {"step": step, **talk.told(turn), **more}
                row["right"], row["why"] = verdict(step, row, boxes.get(TARGETS.get(step, ""), [0] * 4))
                rows.append(row)
                save(model, rows)                         # a run that is stopped keeps what it has
            loaded = set(sys.modules)
            for step, page, words in plan:
                if page != talk.page:
                    boxes, talk.page = await window.show(page), page
                turn = await talk.press(words)
                if cut:                                   # the press of this question ended the last one
                    silence = talk.silent_at - talk.pressed_at if talk.silent_at else None
                    keep("cut", cut, silence_s=silence and round(silence, 4))
                    cut = None
                if step == "cut":
                    await until(lambda: turn.voice.heard_text().count(" ") >= 14 or not turn.live, 30)  # noqa: B023
                    cut = turn
                    continue
                await talk.core.settle()
                await asyncio.sleep(1.0)
                keep(step, turn)
                if late := sorted({m.split(".")[0] for m in set(sys.modules) - loaded}):
                    print(f"   loaded only in this turn: {' '.join(late[:20])}")
                    loaded |= set(sys.modules)
        return rows
    finally:
        await window.close()
        flight.stop()


@lru_cache(maxsize=1)
def commit() -> str:
    return subprocess.run(["git", "describe", "--always", "--dirty"], cwd=REPO, capture_output=True, text=True).stdout.strip()


def save(model: str, rows: list[dict]) -> None:
    HOME.mkdir(parents=True, exist_ok=True)
    PATH.write_text(json.dumps({"model": model, "commit": commit(), "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--model", default=vendors.DEFAULT)
    parser.add_argument("--budget", type=float, default=0.12)
    parser.add_argument("--steps", nargs="+", default=[], choices=[step[0] for step in STEPS])
    parser.add_argument("--estimate", action="store_true")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    from dotenv import load_dotenv
    load_dotenv(REPO / ".env")
    print(f"{len(STEPS)} questions to {args.model}, expected cost 0.045 USD, stops at {args.budget} USD", flush=True)
    if args.estimate:
        return 0
    logging.basicConfig(level=logging.INFO, format="   %(name)s %(message)s", stream=sys.stdout)
    for name in app.QUIET + ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)
    rows = asyncio.run(asyncio.wait_for(run(args.model, args.budget, args.steps), LIMIT_S))
    for row in rows:
        print(f"{'ok  ' if row['right'] else 'FAIL'} {row['step']:7} «{row['asked']}» {[(t['name'], t['status']) for t in row['tools']]} {row['why']}"
              + (f", silent {row['silence_s'] * 1000:.0f} ms after F9" if row.get("silence_s") else "")
              + f"\n       -> {row['heard']}{' [cut]' if row['cut'] else ''}{' | ' + row['line'] if row['line'] else ''}\n          "
              + " ".join(f"{k} {v:.2f}" for k, v in row["times"].items()))
    print("\n" + v6_flight.page(v6_flight.sessions(v6_flight.read((HOME / "flight" / PATH.stem).glob("*.jsonl")))[-1]) + "\n")
    print(f"{sum(r['right'] for r in rows)} of {len(rows)} right, {sum(r['cost_usd'] for r in rows):.4f} USD, saved {PATH.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""The model race: the same requests through v6's own path (prompt, picture, elements, marks, tools), model by model.

    python scripts/race.py paper                         prices, settings, expected cost; no call
    python scripts/race.py smoke                         six items for each setting, one setting per model stays
    python scripts/race.py full --models a,b             every set once
    python scripts/race.py again --models a --times 3    the counted sets again, to see how much luck there was
    python scripts/race.py final --models a,b            40 turns one at a time, for the times
    python scripts/race.py apart --models a,b            where the time goes: late picture, long request, fast mode
    python scripts/race.py report                        tables and the page with every mark

Every answer is appended to `Desktop/muthis_v6_race/race.jsonl`, outside the repository. The money of all runs in that
file counts against one limit. The accepted answers live here and in `race_screens.py`, so they are fixed before a run.
Only generated screens are used.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import statistics
import sys
import time
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO / "src"), str(REPO / "scripts")]

import v6_voice  # noqa: E402
from muthis.v6 import vendors  # noqa: E402
from muthis.v6.clauses import ClauseCutter  # noqa: E402
from muthis.v6.elements import Snapshot, under  # noqa: E402
from muthis.v6.locate import centre  # noqa: E402
from muthis.v6.marks import Mark, MarkReader, Say  # noqa: E402
from muthis.v6.prompt import ask_text, context_text  # noqa: E402
from muthis.v6.screen import encode  # noqa: E402
from muthis.v6.vendors.base import Context, Finished, TextDelta, ToolCall, ToolResult  # noqa: E402

HOME = Path.home() / "Desktop" / "muthis_v6_race"
LOG = HOME / "race.jsonl"
LIMIT_USD = 2.0
HOLD_S = 2.0                      # he holds the key at least this long, and the picture travels meanwhile
WAYS = ("elements", "quoted", "raw")
RAW_NOTE = "No element list and no text search here: mark with picture coordinates, like [[circle 640,360]]."
CLAUSE_LIMIT_S = 4.0
THINKING = {"none": "reasoning.effort none", "disabled": "thinking disabled"}

# A. Paper check. The prices and their pages stand in the vendor modules, so the race bills what the product bills.
PAPER = {name: s for name, s in vendors.settings().items()}
SKIPPED = {name: "no Anthropic key" for name, s in PAPER.items() if s.vendor == "anthropic"}


@dataclass(frozen=True)
class Item:
    kind: str                     # answer, pointing, dialect, tools
    id: str
    shot: str
    words: str
    accept: tuple[str, ...] = ()
    reject: tuple[str, ...] = ()
    target: str = ""              # the id of the box that is meant
    way: str = "elements"
    pointer: str = ""             # the id of the thing under his mouse
    tools: tuple[str, ...] = ()   # the first tool must be one of these; empty in a tools item means: no tool
    file: str = ""                # the file in front of him


def _d(id, shot, words, accept=(), target="", pointer=""):
    return Item("dialect", id, shot, words, tuple(accept), (), target, "elements", pointer)


def _t(id, shot, words, tools, file=""):
    return Item("tools", id, shot, words, tools=tuple(tools), file=file)


# Right when the mark lands on the target, or the words match.
DIALECT = [
    _d("d01", "mix2", "وش ذا؟", (r"شحن|توصيل|تتبع|وصلت",), pointer="track"),
    _d("d02", "dash2", "عطني الزبدة", (r"worker|وركر|91|الذاكرة|الرام",)),
    _d("d03", "set1", "طفّ الإشعارات من وين؟", target="notif"),
    _d("d04", "form2", "وش يبغى مني هذا؟", (r"5|خمس",), pointer="zip"),
    _d("d05", "set3", "ودي أكبّر الخط شوي", target="scale"),
    _d("d06", "set1", "الشاشة تعوّر عيوني بالليل، وش أسوي؟", (r"night light|الإضاءة الليلية|الضوء الليلي",), target="night"),
    _d("d07", "file1", "وينه زر المسح؟", target="del"),
    _d("d08", "set5", "أبي التحديثات تهجد عني كم يوم", target="pause"),
    _d("d09", "mix5", "كم باقي بالبطارية؟", (r"37|سبعة\s*وثلاثين",)),
    _d("d10", "dash2", "ذا وش بلاه؟", (r"واقف|متوقف|موقف|طافي|stopped|ما يشتغل|مو شغال",), pointer="r1"),
    _d("d11", "form2", "أبغى أرجع ورا", target="back"),
    _d("d12", "form4", "هوّنت، ما عاد أبي الموعد", target="discard"),
    _d("d13", "code3", "ليه معلّق كذا؟", (r"n\s*-\s*1|ما\s*(?:ي|ت)?(?:نقص|قل|تغي)|(?:ي|ت)?نقص|يزيد|ما ينتهي|لا نهائي|ما يوقف|n\s*-=",)),
    _d("d14", "form1", "وش ناقصني هنا؟", (r"إيميل|ايميل|البريد|جوال|هاتف|تلفون|phone|email",)),
    _d("d15", "set1", "الصوت واطي، وين ألقاه؟", target="sound"),
    _d("d16", "dash5", "مين أشطر واحد؟", (r"Huda|هدى",)),
    _d("d17", "dash2", "أي واحد فيهم طايح؟", (r"worker|وركر",)),
    _d("d18", "dash3", "كم سحبنا كهرب هالشهر؟", (r"402|أربعمية",)),
    _d("d19", "dash4", "أبي أطلّعها على ورق", target="print"),
    _d("d20", "file3", "شيل ذا", (r"Delete|حذف|احذف|تحذف",), target="del", pointer="f3"),
]

TOOL_ITEMS = [
    _t("t01", "form2", "كيف الجو بالرياض اليوم؟", ("search",)),
    _t("t02", "file5", "كم سعر الراسبيري باي خمسة الحين؟", ("search",)),
    _t("t03", "dash5", "متى مباراة الهلال الجاية؟", ("search",)),
    _t("t04", "form2", "احسب لي بالكود كم عدد أولي تحت مليون", ("run_code",)),
    _t("t05", "code1", "شغّل الملف اللي قدامي وقل لي وش يطلع", ("run_code", "read_file"), "area.py"),
    _t("t06", "form2", "اكتب كود يقلب كلمة مطحس، وشغّله وتأكد إنه يشتغل", ("run_code",)),
    _t("t07", "robot", "اقرا الملف كامل وقل لي كم دالة فيه", ("read_file",), "robot.py"),
    _t("t08", "code2", "وش مكتوب في ملف README حق المشروع؟", ("read_file",), "scores.py"),
    _t("t09", "guide", "وش يقول المستند عن مدة الضمان؟", ("ask_document", "read_file"), "guide.pdf"),
    _t("t10", "code1", "وش الغلط هنا؟", ()),
    _t("t11", "form2", "وش عاصمة اليابان؟", ()),
    _t("t12", "form4", "وين زر الحفظ؟", ()),
]


class Screens:
    """Every generated screen as the frame that v6 would have sent."""

    def __init__(self, width: int = 0) -> None:
        self.shots = v6_voice.load_screens()
        self._frames: dict[tuple[str, str], Any] = {}
        self._width = width

    def pages(self) -> list[dict]:
        return [s for s in self.shots.values() if s["id"] not in ("robot", "guide")]

    def box(self, shot: str, target: str) -> list[float]:
        """The right box: the control with its own row, label or card. In code it is the word itself, or the line
        when he asked for the line."""
        boxes, ask = self.shots[shot]["boxes"], self.shots[shot]["ask"]
        line = boxes.get(f"line_{target}") if "السطر" in ask else None
        return boxes.get(f"row_{target}") or line or boxes[target]

    async def frame(self, item: Item):
        key = (item.shot, item.file)
        if key not in self._frames:
            frame = await v6_voice.still_eyes(self.shots[item.shot], item.file).look()
            if self._width:
                from PIL import Image
                frame.image = encode(Image.open(self.shots[item.shot]["png"]).convert("RGB"), self._width)
            await frame.page.lines()
            self._frames[key] = frame
        frame = self._frames[key]
        if item.way != "elements":
            frame = replace(frame, snapshot=Snapshot(frame.snapshot.window, (), None, frame.snapshot.mouse),
                            page=None if item.way == "raw" else frame.page)
        if item.pointer:
            x1, y1, x2, y2 = self.shots[item.shot]["boxes"][item.pointer]
            mouse = (round((x1 + x2) / 2), round((y1 + y2) / 2))
            frame = replace(frame, snapshot=replace(frame.snapshot, mouse=mouse,
                                                    under_mouse=under(mouse, frame.snapshot.elements)))
        return frame


def items(screens: Screens) -> dict[str, list[Item]]:
    pages = screens.pages()
    pointing = [Item("pointing", f"{p['id']}.{way}", p["id"], p["ask"], target=p["target"], way=way)
                for i, p in enumerate(pages) for way in (WAYS[i % 3:] + WAYS[:i % 3])]
    return {"answer": [Item("answer", p["id"], p["id"], p["question"], tuple(p["accept"]), tuple(p["reject"])) for p in pages],
            "gate": pointing[::3],         # one way for each screen, in turn: ten, ten and ten
            "extra": [item for i, item in enumerate(pointing) if i % 3],
            "dialect": DIALECT, "tools": TOOL_ITEMS}


# ── one turn ──

_EASTERN = str.maketrans("٠١٢٣٤٥٦٧٨٩٫", "0123456789.")


def says(text: str, accept, reject=()) -> bool:
    text = re.sub("[\u064b-\u0652\u0640]", "", text.translate(_EASTERN))
    return any(re.search(re.sub("[\u064b-\u0652]", "", p), text, re.I) for p in accept) and \
        not any(re.search(p, text, re.I) for p in reject)


def stand_in(call: ToolCall, shot: dict) -> ToolResult:
    """The race asks which tool, not what it finds. A code page can be read, the rest finds nothing."""
    if call.name == "read_file" and shot["kind"] == "code":
        return ToolResult("ok", "\n".join(e["name"] for e in shot["elements"] if e["role"] == "text") or shot["title"])
    return ToolResult("empty")


async def turn(brain, item: Item, screens: Screens, *, late: bool = False, padding: str = "", hold: float = HOLD_S, text: str = "") -> dict:
    """`text`: the file in front of him, as the program sends it."""
    frame = await screens.frame(item)
    shot = screens.shots[item.shot]
    context = Context(context_text("\n".join(p for p in (padding, frame.elements_text(), RAW_NOTE if item.way == "raw" else "") if p),
                                   frame.pointer_text(), file=text), frame.image.sent_bytes, frame.media)
    row: dict[str, Any] = {"id": item.id, "kind": item.kind, "way": item.way, "said": item.words, "text": "", "tools": [],
                           "marks": [], "first_token": None, "clause": None, "cost": 0.0, "served": "", "error": ""}
    call = brain.begin([])
    call.prepare(context, early=not late)
    await asyncio.sleep(hold)
    started = time.perf_counter()
    marks, cutter, reader = [], ClauseCutter(), MarkReader()

    def take(pieces) -> None:
        for piece in pieces:
            if isinstance(piece, Mark):
                marks.append(piece)
            elif isinstance(piece, Say):
                row["text"] += piece.text
                if cutter.feed(piece.text) and row["clause"] is None:
                    row["clause"] = time.perf_counter() - started
    try:
        events, results = call.ask(ask_text(item.words)), []
        for round_ in range(3):
            results = []
            async for event in events:
                if isinstance(event, (TextDelta, ToolCall)) and row["first_token"] is None:
                    row["first_token"] = time.perf_counter() - started
                if isinstance(event, TextDelta):
                    row["wrote"] = row.get("wrote", "") + event.text
                    take(reader.feed(event.text))
                elif isinstance(event, ToolCall):
                    row["tools"].append(event.name)
                    results.append((event, stand_in(event, shot)))
                elif isinstance(event, Finished):
                    row["cost"] += event.cost_usd
                    row["served"] = event.served
                    row["tokens"] = [event.fresh, event.cached, event.written, event.out]
            if not results or item.kind == "tools":
                break
            events = call.answer_tools(results, final=round_ == 1)
        take(reader.finish())
        if cutter.finish() and row["clause"] is None:
            row["clause"] = time.perf_counter() - started
        row["prepared"] = bool(getattr(call, "prepared", False))
    except Exception as error:  # noqa: BLE001 - a refusal is a result of the race
        row["error"] = f"{type(error).__name__}: {str(error)[:80]}"
    finally:
        row["cost"] += call.extra_cost
        row["all"] = time.perf_counter() - started
        await call.close()
    row["text"] = re.sub(r"\s+", " ", row["text"]).strip()
    for mark in marks[:3]:
        box = await frame.find(mark)
        row["marks"].append({"mark": f"{mark.kind} {mark.element and f'e{mark.element}' or mark.text or mark.xy}", "note": mark.note, "box": box,
                             "xy": mark.xy and [round(v * s) for v, s in zip(mark.xy, (frame.image.scale_x, frame.image.scale_y) * 2)]})
    row["ok"] = not row["error"] and judge(item, row, screens)
    return row


def judge(item: Item, row: dict, screens: Screens) -> bool:
    if item.kind == "tools":
        return row["tools"][:1] != [] and row["tools"][0] in item.tools if item.tools else not row["tools"] and bool(row["text"])
    hit = False
    if item.target:
        # A hit is a mark whose centre lands in the right box. A second mark on something else he needs is allowed.
        x1, y1, x2, y2 = screens.box(item.shot, item.target)
        points = [centre(m["box"]) for m in row["marks"] if m["box"]]
        hit = any(x1 <= x <= x2 and y1 <= y <= y2 for x, y in points)
    return hit or bool(item.accept) and says(row["text"], item.accept, item.reject)


# ── the runs ──

def rows(stage: str = "", log: Path = LOG) -> list[dict]:
    if not log.is_file():
        return []
    found = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line.strip()]
    return [r for r in found if not stage or r["stage"] == stage]


def spent() -> float:
    """The money of this run and of the earlier ones, which are kept beside it as race_1.jsonl and so on."""
    return sum(r["cost"] for log in HOME.glob("race*.jsonl") for r in rows(log=log))


class Race:
    def __init__(self, args) -> None:
        self.args, self.spent, self.lock = args, spent(), asyncio.Lock()
        self.stopped = False

    def brain(self, name: str, fast: bool = False):
        if name in SKIPPED:
            raise SystemExit(f"{name} is skipped: {SKIPPED[name]}")
        made = vendors.brain(name, {"openai": os.getenv("OPENAI_API_KEY", ""), "anthropic": os.getenv("ANTHROPIC_API_KEY", "")})
        if fast:                  # the same model on the provider's fast lane, at twice the price
            price = made.setting.price
            made.setting = replace(made.setting, price=replace(price, fresh=price.fresh * 2, cached=price.cached * 2,
                                                               written=price.written * 2, out=price.out * 2))
            plain = made.base
            made.base = lambda: {**plain(), "service_tier": "fast"}
        return made

    async def run(self, stage: str, plan: list[tuple[str, Item, dict]], screens: Screens, *, together: int) -> list[dict]:
        """`plan` is (setting, item, options). `together` turns of one setting at a time; the settings run side by side."""
        done = {(r["model"], r["kind"], r["id"], r.get("n", 0)) for r in rows(stage)}
        plan = [p for p in plan if (p[0], p[1].kind, p[1].id, p[2].get("n", 0)) not in done]
        out: list[dict] = []
        for item in {(p[1].shot, p[1].file): p[1] for p in plan}.values():
            await screens.frame(item)

        async def lane(name: str) -> None:
            mine = [p for p in plan if p[0] == name]
            gate = asyncio.Semaphore(together)
            brains: dict[bool, Any] = {}

            async def one(item: Item, options: dict) -> None:
                async with gate:
                    if self.spent >= self.args.limit or time.perf_counter() - began > self.args.seconds:
                        self.stopped = True
                        return
                    options = dict(options)
                    n, fast = options.pop("n", 0), options.pop("fast", False)
                    label = options.pop("label", "")
                    brain = brains.setdefault(fast, None) or self.brain(name, fast)
                    brains[fast] = brain
                    await brain.warm()
                    row = {"stage": stage, "model": name, "n": n, "label": label, "at": datetime.now().isoformat(timespec="seconds"),
                           **await turn(brain, item, screens, **options)}
                    self.spent += row["cost"]
                    out.append(row)
                    async with self.lock:
                        with LOG.open("a", encoding="utf-8") as file:
                            file.write(json.dumps(row, ensure_ascii=False) + "\n")
            await asyncio.gather(*(one(item, options) for _, item, options in mine))
            for brain in brains.values():
                await brain.aclose()
        began = time.perf_counter()
        await asyncio.gather(*(lane(name) for name in dict.fromkeys(p[0] for p in plan)))
        left = len(plan) - len(out)
        print(f"{stage}: {len(out)} turns, {left} left{' (stopped by the limit of money or time; run it again)' if left else ''}, "
              f"{sum(r['cost'] for r in out):.4f} USD now, {self.spent:.4f} of {self.args.limit} USD in all")
        return out


def middle(values: list[float]) -> str:
    values = sorted(v for v in values if v is not None)
    if not values:
        return "-"
    p95 = values[min(len(values) - 1, int(round(0.95 * (len(values) - 1))))]
    return f"{statistics.median(values):.2f} / {p95:.2f}"


def expected() -> None:
    print("\nUSD for a million tokens. All of them take pictures, call tools and stream.")
    print(f"{'setting':28}{'in':>7}{'cached':>8}{'written':>9}{'out':>7}  thinking")
    for name, s in PAPER.items():
        p = s.price
        print(f"{name:28}{p.fresh:7.2f}{p.cached:8.3f}{p.written:9.3f}{p.out:7.2f}  {THINKING.get(s.thinking, 'effort ' + s.thinking):24}"
              f"read {p.checked} {p.source}{'   SKIPPED: ' + SKIPPED[name] if name in SKIPPED else ''}")
    # About 2,000 tokens prepared and 2,000 asked for one turn, most of it a picture, and 60 out.
    print("\nexpected cost:")
    total = 0.0
    for stage, count in (("smoke, 6 items x 2 settings", 12), ("full, 92 items and 60 extra marks", 152), ("final, 40 turns", 40),
                         ("apart, 4 x 10 turns", 40)):
        luna, terra = (count * PAPER[m].price.cost(fresh=0, cached=0, written=4000, out=60) for m in ("gpt-6-luna/none", "gpt-6.1-terra/none"))
        total += luna + terra
        print(f"  {stage:36} luna {luna:.3f}   terra {terra:.3f}")
    print(f"  {'together':36} {total:.2f} USD, the script stops at {LIMIT_USD}")


async def go(args) -> None:
    race = Race(args)
    screens = Screens(args.width)
    sets = items(screens)
    names = args.models.split(",") if args.models else [name for name in PAPER if name not in SKIPPED]
    if args.stage == "smoke":
        six = [sets["answer"][5], sets["answer"][19], sets["gate"][2], sets["dialect"][2], sets["tools"][0], sets["tools"][9]]
        await race.run("smoke", [(n, item, {}) for n in names for item in six], screens, together=2)
    elif args.stage == "full":
        chosen = [item for key in args.sets.split(",") for item in sets[key]]
        await race.run("full", [(n, item, {}) for n in names for item in chosen], screens, together=args.together)
    elif args.stage == "again":
        chosen = [item for key in args.sets.split(",") for item in sets[key]]
        await race.run("again", [(n, item, {"n": k}) for n in names for k in range(1, args.times + 1) for item in chosen],
                       screens, together=args.together)
    elif args.stage == "wide":
        chosen = sets["answer"] + [i for i in sets["gate"] + sets["extra"] if i.way == "raw"]
        await race.run(f"wide{args.width}", [(n, item, {}) for n in names for item in chosen], screens, together=args.together)
    elif args.stage == "final":
        forty = (sets["answer"][::2] + sets["gate"][1::2] + sets["dialect"][::2])[:40]
        await race.run("final", [(n, item, {"n": 1}) for n in names for item in forty], screens, together=1)
    elif args.stage == "apart":
        from muthis import persona
        long = (persona.build_saudi_persona_prompt(1280, 720) * 4)[:26000]        # about the 9,000 tokens of v5
        ten = sets["answer"][1::3]
        plan = [(n, item, {"n": k, "label": label, **options}) for n in names for i, item in enumerate(ten) for k, (label, options) in enumerate((
            ("as v6 sends it", {}), ("the picture only after the release", {"late": True}), ("a long request, like v5", {"padding": long}),
            ("the fast lane, twice the price", {"fast": True})))]
        await race.run("apart", plan, screens, together=1)


def score(name: str) -> Optional[dict]:
    mine = [r for r in rows("full") if r["model"] == name]
    if not mine:
        return None
    gate = {i.id for i in items(Screens())["gate"]}
    part = {"answer": [r for r in mine if r["kind"] == "answer"], "gate": [r for r in mine if r["kind"] == "pointing" and r["id"] in gate],
            "dialect": [r for r in mine if r["kind"] == "dialect"], "tools": [r for r in mine if r["kind"] == "tools"]}
    share = {k: 100 * sum(r["ok"] for r in v) / max(1, len(v)) for k, v in part.items()}
    timed = [r for r in rows("final") if r["model"] == name] or [r for r in mine if r["kind"] != "tools"]
    core = [r for v in part.values() for r in v]
    clause, cost = statistics.median(r["clause"] for r in timed if r["clause"]), 100 * statistics.mean(r["cost"] for r in core)
    speed, cheap = max(0, min(100, 100 * (3 - clause) / 2.3)), max(0, min(100, 100 * (5 - cost) / 4.8))
    points = (25 * share["answer"] + 25 * speed + 20 * share["gate"] + 15 * share["dialect"] + 10 * share["tools"] + 5 * cheap) / 100
    ways = {w: [r["ok"] for r in mine if r["kind"] == "pointing" and r["way"] == w] for w in WAYS}
    return {"name": name, "share": share, "count": {k: (sum(r["ok"] for r in v), len(v)) for k, v in part.items()}, "ways": ways,
            "clause": clause, "speed": speed, "cost": cost, "cheap": cheap, "points": points, "timed": timed, "part": part,
            "passed": share["answer"] >= 90 and sum(r["ok"] for r in part["gate"]) >= 27,
            "words": statistics.mean(len(r["text"].split()) for r in core if r["text"])}


def report(args) -> None:
    names = list(dict.fromkeys(r["model"] for r in rows()))
    print("SMOKE  right of 6, first token, first complete clause (median / P95, s)")
    for name in names:
        mine = [r for r in rows("smoke") if r["model"] == name]
        if mine:
            print(f"  {name:22} {sum(r['ok'] for r in mine)}/{len(mine)}  {middle([r['first_token'] for r in mine]):14} {middle([r['clause'] for r in mine]):14} "
                  f"served {', '.join(sorted({r['served'] for r in mine}))}  wrong: {', '.join(r['id'] + (' ' + r['error'] if r['error'] else '') for r in mine if not r['ok']) or '-'}")
    found = sorted((s for s in map(score, names) if s), key=lambda s: (-s["passed"], -s["points"]))
    print("\nFULL")
    for s in found:
        c = s["count"]
        print(f"  {s['name']:22} {'PASSED the gates' if s['passed'] else 'MISSED a gate'}  points {s['points']:.1f}\n"
              f"    answers {c['answer'][0]}/{c['answer'][1]}  marks {c['gate'][0]}/{c['gate'][1]}  dialect {c['dialect'][0]}/{c['dialect'][1]}  tools {c['tools'][0]}/{c['tools'][1]}"
              f"   all marks: " + ", ".join(f"{w} {sum(v)}/{len(v)}" for w, v in s["ways"].items()) +
              f"\n    first token {middle([r['first_token'] for r in s['timed']])}  first clause {middle([r['clause'] for r in s['timed']])} s (n={len(s['timed'])})"
              f"  {s['words']:.0f} words  {s['cost']:.3f} USD for 100 turns  speed points {s['speed']:.0f}  cost points {s['cheap']:.0f}")
        for part in s["part"].values():
            for r in part:
                if not r["ok"]:
                    print(f"    wrong {r['kind']:8} {r['id']:16} «{r['said']}» -> {r['text'][:110]} {[m['mark'] for m in r['marks']] or ''} {r['tools'] or ''} {r['error']}")
    for name in names:
        mine = [r for r in rows("again") if r["model"] == name]
        if mine:
            print(f"\nAGAIN  {name}: right in each round")
            for kind in ("answer", "pointing", "dialect", "tools"):
                rounds = [[r["ok"] for r in mine if r["kind"] == kind and r["n"] == n] for n in sorted({r["n"] for r in mine})]
                often = {r["id"] for r in mine if r["kind"] == kind and sum(not x["ok"] for x in mine if x["kind"] == kind and x["id"] == r["id"]) > 1}
                print(f"  {kind:9} " + "  ".join(f"{sum(v)}/{len(v)}" for v in rounds if v) + f"   wrong more than once: {', '.join(sorted(often)) or '-'}")
    apart = rows("apart")
    if apart:
        print("\nAPART  first token, first complete clause (median / P95, s), n=10 each")
        for name in names:
            for label in dict.fromkeys(r["label"] for r in apart):
                mine = [r for r in apart if r["model"] == name and r["label"] == label]
                if mine:
                    print(f"  {name:22} {label:38} {middle([r['first_token'] for r in mine]):14} {middle([r['clause'] for r in mine]):14} {100 * statistics.mean(r['cost'] for r in mine):.3f} USD for 100")
    for stage in sorted({r["stage"] for r in rows() if r["stage"].startswith("wide")}):
        for name in names:
            mine = [r for r in rows(stage) if r["model"] == name]
            same = [r for r in rows("full") if r["model"] == name and (r["kind"], r["id"]) in {(m["kind"], m["id"]) for m in mine}]
            if mine:
                for kind in ("answer", "pointing"):
                    print(f"  {name} {kind}, picture {stage[4:]} wide: {sum(r['ok'] for r in mine if r['kind'] == kind)}/{sum(r['kind'] == kind for r in mine)}, "
                          f"1280 wide: {sum(r['ok'] for r in same if r['kind'] == kind)}/{sum(r['kind'] == kind for r in same)}")
    print(f"\nspent in all: {spent():.4f} USD")
    page(found)


def page(found: list[dict]) -> None:
    """One picture for each screen and way, with the right box and the mark of every model."""
    screens, colours = Screens(), ("#e4007c", "#0050ff", "#ff7a00", "#00a35c")
    gate = {i.id for i in items(screens)["gate"]}
    marks = {(r["model"], r["id"]): r for r in rows("full") if r["kind"] == "pointing"}
    names = [s["name"] for s in found]
    out = ['<!doctype html><meta charset="utf-8"><title>Race: every mark</title><style>body{font:15px "Segoe UI";margin:24px;background:#fafafa;color:#1b1b1b}'
           'figure{margin:0 0 30px;display:inline-block;width:620px;vertical-align:top;margin-inline-end:14px}svg{width:100%;border:1px solid #ccc}'
           'figcaption{padding:6px 0}.ar{direction:rtl;text-align:right;font-weight:600}.bad{color:#b00020}</style><h1>Every screen with each model\'s mark</h1>'
           '<p>Green dashes: the right box. ' + " · ".join(f'<b style="color:{colours[i]}">{n}</b>' for i, n in enumerate(names))
           + ". The ones with a star count for the gate (10 by element number, 10 by quoted text, 10 by coordinates).</p>"]
    for shot in screens.pages():
        out.append(f"<h2>{shot['id']}</h2>")
        for way in WAYS:
            key = f"{shot['id']}.{way}"
            x1, y1, x2, y2 = screens.box(shot["id"], shot["target"])
            drawn = [f'<rect x="{x1}" y="{y1}" width="{x2 - x1}" height="{y2 - y1}" fill="none" stroke="#00a03c" stroke-width="3" stroke-dasharray="10 6"/>']
            lines = []
            for i, name in enumerate(names):
                row = marks.get((name, key))
                if not row:
                    continue
                for m in row["marks"]:
                    if m["box"]:
                        a, b, c, d = m["box"]
                        drawn.append(f'<ellipse cx="{(a + c) / 2}" cy="{(b + d) / 2}" rx="{(c - a) / 2 + 9 + 5 * i}" ry="{(d - b) / 2 + 7 + 5 * i}" fill="none" stroke="{colours[i]}" stroke-width="4"/>')
                lines.append(f'<div class="{"" if row["ok"] else "bad"}">{name}: {"hit" if row["ok"] else "MISS"} {", ".join(m["mark"] for m in row["marks"]) or "no mark"}</div>')
            out.append(f'<figure><svg viewBox="0 0 1920 1080"><image href="screens/{shot["id"]}.png" width="1920" height="1080"/>{"".join(drawn)}</svg>'
                       f'<figcaption><div class="ar">{shot["ask"]}</div>{way}{" ★" if key in gate else ""}{"".join(lines)}</figcaption></figure>')
    (HOME / "race.html").write_text("\n".join(out), encoding="utf-8")
    print("saved", HOME / "race.html")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("stage", choices=("paper", "smoke", "full", "again", "final", "apart", "wide", "report"))
    parser.add_argument("--models", default="", help="settings, with commas; all that can run by default")
    parser.add_argument("--sets", default="answer,gate,dialect,tools,extra")
    parser.add_argument("--together", type=int, default=4, help="turns of one model at the same time; never for the times")
    parser.add_argument("--times", type=int, default=3)
    parser.add_argument("--width", type=int, default=0)
    parser.add_argument("--limit", type=float, default=LIMIT_USD)
    parser.add_argument("--seconds", type=float, default=600, help="start nothing new after this; run again to go on")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    from dotenv import load_dotenv
    load_dotenv(REPO / ".env")
    if args.stage in ("paper", "smoke"):
        expected()
    if args.stage == "report":
        report(args)
    elif args.stage != "paper":
        asyncio.run(go(args))


if __name__ == "__main__":
    main()

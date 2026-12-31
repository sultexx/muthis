"""Marks on code: the five code screens of the race and ten more, with long lines, line numbers, the same word twice and
Arabic comments.

    python scripts/v6_code_marks.py --rounds 3                              gpt-6-luna/none, element list and text of the screen
    python scripts/v6_code_marks.py --model gpt-6.1-terra/none --rounds 1
    python scripts/v6_code_marks.py --ways raw                              coordinates only: no list, no text
    python scripts/v6_code_marks.py --plan read text --hard --rounds 3 --ways elements       does the text of the file belong into the first request

Two plans. `read`: the model may ask for the file with `read_file`. `text`: the file is there with the picture, as in the program.

Two ways are what the program really has: `elements` (the list of the window and the text of the screen) and `quoted` (only the
text). A mark is right when its middle is on the wrong word, or when it goes around that word inside its own statement.
Records stay in `~/Desktop/muthis_voice/results/code`.
"""

from __future__ import annotations

import argparse
import asyncio
import html
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from statistics import median

sys.path[:0] = [str(Path(__file__).resolve().parent)]

import race  # noqa: E402
import race_screens as pages  # noqa: E402
from v6_voice import RESULTS, p95, read_screens  # noqa: E402

from muthis.v6 import vendors  # noqa: E402
from muthis.v6.prompt import front_text, says  # noqa: E402
from muthis.v6.vendors.base import ToolCall, ToolResult  # noqa: E402

HOME = RESULTS.parent / "code"
ASK = "وش الغلط هنا؟ علّم لي عليه"
OLD = ("code1", "code2", "code3", "code4", "code5")


def code(id: str, file: str, text: str, term: str, ask: str = ASK, **more) -> pages.Page:
    return pages.editor(id, file, [file, "README.md", "notes.txt"], text, term, ask, "bug", "", (), **more)


TEN = [
    code("long1", "stats.py", '''
from tools import compute_average, read_rows

raw = "88, 92, 79, 95, 61, 74, 83"
rows = read_rows("scores_of_the_second_term_final_version.csv", encoding="utf-8", separator=",")
result = compute_average(values=[float(v) for v in raw.split(",") if v.strip()], weights=None, <<bug|roundto>>=2)
print("average of the second term:", result, "from", len(rows), "rows in the file")
''', "$ python stats.py\nTypeError: compute_average() got an unexpected keyword argument 'roundto'. Did you mean 'round_to'?"),
    code("twice1", "mean.py", '''
def mean(values):
    total = 0
    for value in values:
        total += value
    return total / len(<<bug|value>>)


print(mean([4, 8, 15, 16, 23, 42]))
''', "$ python mean.py\n  File \"mean.py\", line 5, in mean\nTypeError: object of type 'int' has no len()"),
    code("lines1", "robot.py", "\n".join(f"SPEED_{n} = {n * 5}" for n in range(1, 14)) + "\nstart = SPEED_4 + <<bug|SPED_9>>\n"
         + "\n".join(f"limit_{n} = SPEED_{n} * 2" for n in range(1, 9)) + "\nprint(start)",
         "$ python robot.py\n  File \"robot.py\", line 14, in <module>\nNameError: name 'SPED_9' is not defined", "ليش يطلع خطأ في السطر 14؟ علّم على السبب"),
    code("arabic1", "age.py", '''
# يقرأ العمر من المستخدم
age = int(input("كم عمرك؟ "))

# لو عمره ثمانية عشر أو أكثر يدخل
if age <<bug|=>>> 18:
    print("تفضل")
else:
    print("انتظر ولي أمرك")   # ما يدخل لحاله
''', "$ python age.py\n  File \"age.py\", line 5\n    if age => 18:\n           ^^\nSyntaxError: invalid syntax"),
    code("arabic2", "sensor.ino", '''
// يقرأ الحساس كل نصف ثانية
const int SENSOR = 34;

void setup() {
  Serial.begin(115200);       // سرعة الاتصال
  Serial.println("جاهز");
}

void loop() {
  int value = analogRead(SENSOR);   // من صفر إلى 4095
  Serial.<<bug|printn>>(value);
  delay(500);
}
''', "sensor.ino:11:10: error: 'class HardwareSerial' has no member named 'printn'; did you mean 'println'?"),
    code("twice2", "users.js", '''
const users = [{ id: 1, name: "Sara" }, { id: 2, name: "Omar" }];

function find(id) {
  const user = users.find(u => u.id === id);
  if (!user) return "nobody";
  return <<bug|users>>.name;
}

console.log(find(2));
''', "$ node users.js\nundefined"),
    code("long2", "report.sql", '''
-- products that cost more than one hundred, the most expensive first, with the name of their supplier and city
SELECT p.name, p.price, s.name AS supplier, s.city FROM products p JOIN suppliers s ON s.id = p.supplier <<bug|WERE>> p.price > 100
ORDER BY p.price DESC
LIMIT 20;
''', "ERROR:  syntax error at or near \"p\"\nLINE 2: ...ppliers s ON s.id = p.supplier WERE p.price > 100"),
    code("lines2", "orders.py", '''
def total(order):
    price = order["price"]
    count = order["count"]
    tax_rate = 0.15
    before = price * count
    return before + before * <<bug|tax_rat>>


def show(order):
    print(order["name"], total(order))
''', "$ python orders.py\n  File \"orders.py\", line 1047, in total\nNameError: name 'tax_rat' is not defined. Did you mean: 'tax_rate'?", start=1042, status="Ln 1047, Col 30"),
    code("case1", "profile.js", '''
export function greet(userName) {
  const clean = userName.trim();
  if (clean.length === 0) {
    return "Hello, stranger";
  }
  return "Hello, " + <<bug|username>>.trim();
}
''', "ReferenceError: username is not defined\n    at greet (profile.js:6:22)"),
    code("arabic3", "cart.py", '''
items = [12, 30, 8]

# يطبع المجموع ثم العدد ثم المتوسط
print("المجموع:", sum(items), "ريال، والعدد:", len(<<bug|item>>), "قطع في السلة")
print("المتوسط:", sum(items) / len(items))
''', "$ python cart.py\nNameError: name 'item' is not defined. Did you mean: 'items'?"),
]


WRONG = "النتيجة تطلع غلط، وين الخطأ؟ علّم لي عليه"
# Nothing on the screen names these: the program runs, and what it does is wrong. (page, what an answer that found it says)
HARD = [
    (code("hard1", "together.py", '''
scores = [88, 92, 79, 95]

total = 0
for i in range(<<bug|1>>, len(scores)):
    total += scores[i]

print("all four together:", total)
''', "$ python together.py\nall four together: 266", WRONG), r"\b0\b|صفر|أول|اول"),
    (code("hard2", "reader.py", '''
import time

READ_EVERY_MS = 500


def watch(read):
    while True:
        print("temperature:", read())
        time.sleep(<<bug|READ_EVERY_MS>>)


watch(lambda: 21.4)
''', "$ python reader.py\ntemperature: 21.4", "يقرأ مرة وحدة وبعدها يوقف، وين الخطأ؟ علّم لي عليه"), r"1000|ألف|الف|ثاني|ثوان|ميلي|ms"),
    (code("hard3", "distance.ino", '''
const int TRIG = 5;
const int ECHO = 18;

void setup() {
  Serial.begin(115200);
  pinMode(TRIG, OUTPUT);
  pinMode(ECHO, INPUT);
}

void loop() {
  digitalWrite(TRIG, HIGH);
  delayMicroseconds(10);
  digitalWrite(TRIG, LOW);
  long time = pulseIn(<<bug|TRIG>>, HIGH);
  Serial.println(time * 0.0343 / 2);
  delay(200);
}
''', "0.00\n0.00\n0.00", "المسافة دايم صفر، وين الخطأ؟ علّم لي عليه"), r"(?i)echo"),
    (code("hard4", "counter.py", '''
import threading

count = 0


def work():
    global count
    for _ in range(200_000):
        value = count
        <<bug|count>> = value + 1


threads = [threading.Thread(target=work) for _ in range(4)]
for t in threads:
    t.start()
for t in threads:
    t.join()
print("expected 800000, got", count)
''', "$ python counter.py\nexpected 800000, got 271845", WRONG), r"(?i)lock|لوك|قفل|race|سباق|بنفس الوقت|نفس اللحظ|تزامن|خيوط|خيط|thread"),
    (code("hard5", "ball.py", '''
SPEED = 20.0      # m/s, up
G = 9.81


def height(t):
    return SPEED * t <<bug|+>> 0.5 * G * t ** 2


print("after two seconds:", round(height(2), 1), "m")
''', "$ python ball.py\nafter two seconds: 59.6 m", "المفروض تطلع عشرين متر تقريبا، وين الخطأ؟ علّم لي عليه"), r"ناقص|سالب|طرح|minus|إشار|اشار|−|-"),
]
FOUND = {page.id: words for page, words in HARD}
ALSO = {"hard5": "G = 9.81"}         # a negative G repairs it as well as a minus in the formula


def first_line(page: pages.Page) -> int:
    """The number beside the first line that the editor shows."""
    found = re.match(r" *(\d+)  ", html.unescape(re.sub(r"<[^>]+>", "", re.search(r"<pre>(.*?)</pre>", page.body, re.S)[1])))
    return int(found[1]) if found else 1


def source(page: pages.Page) -> str:
    """The code of a screen, without the numbers beside its lines."""
    body = re.search(r"<pre>(.*?)</pre>", page.body, re.S)[1]
    return "\n".join(re.sub(r"^ *\d+  ", "", html.unescape(re.sub(r"<[^>]+>", "", line))) for line in body.split("\n"))


SHOWN = {page.title: page for page in [*(p for p in pages.PAGES if p.id in OLD), *TEN, *(page for page, _ in HARD)]}
SOURCES = {title: source(page) for title, page in SHOWN.items()}


def stand_in(call: ToolCall, shot: dict) -> ToolResult:
    """`read_file` gives the code in front of him, in the words of the real tool. The other tools find nothing."""
    text = SOURCES.get(shot["title"].split(" - ")[0].strip())
    if call.name != "read_file" or text is None:
        return ToolResult("empty")
    count = text.count("\n") + 1
    return ToolResult("ok", f"{says('lines', shot['title'].split(' - ')[0], 1, count, count)}\n{text}")


race.stand_in = stand_in


def front(shot: dict) -> str:
    """The file in front of him in the words of the program."""
    name = shot["title"].split(" - ")[0].strip()
    rows, first = SOURCES[name].split("\n"), first_line(SHOWN[name])
    return front_text(name, first, first + len(rows) - 1, first + len(rows) - 1, "\n".join(f"{n} {row}" for n, row in enumerate(rows, first)))


class Screens(race.Screens):
    """The fifteen screens. The box of a mark may be the word or its whole statement."""

    def __init__(self, hard: bool = False) -> None:
        super().__init__()
        folder, made = race.HOME / "code", [*TEN, *(page for page, _ in HARD)]
        stamp = json.dumps([p.body for p in made], ensure_ascii=False)
        if not (folder / "made.txt").is_file() or (folder / "made.txt").read_text(encoding="utf-8") != stamp:
            pages.make_screens(folder, made)
            (folder / "made.txt").write_text(stamp, encoding="utf-8")
        extra = read_screens(folder)
        self.shots = {**{k: self.shots[k] for k in OLD}, **{k: extra[k] for k in [p.id for p in TEN]}, **({k: extra[k] for k in FOUND} if hard else {})}


def right(row: dict, shot: dict) -> bool:
    word, line = shot["boxes"][shot["target"]], shot["boxes"][f"line_{shot['target']}"]
    for mark in row["marks"]:
        if not mark["box"]:
            continue
        x1, y1, x2, y2 = mark["box"]
        middle = word[0] - 4 <= (x1 + x2) / 2 <= word[2] + 4 and word[1] - 4 <= (y1 + y2) / 2 <= word[3] + 4
        around = line[0] - 8 <= x1 <= word[0] + 4 and word[2] - 4 <= x2 <= line[2] + 8 and y1 >= line[1] - 14 and y2 <= line[3] + 14                   # a circle around a bare coordinate is 44 high
        if middle or around:
            return True
    return False


async def run(args: argparse.Namespace, screens: Screens) -> list[dict]:
    keys = {"openai": os.environ["OPENAI_API_KEY"], "anthropic": ""}
    brains = {plan: vendors.brain(args.model, keys) for plan in args.plan}
    out, gate = [], asyncio.Semaphore(args.together)

    async def one(id: str, way: str, n: int, plan: str) -> None:
        brain = brains[plan]
        shot = screens.shots[id]
        item = race.Item("pointing", f"{id}.{way}", id, shot["ask"], target=shot["target"], way=way)
        async with gate:
            await brain.warm()
            row = {"screen": id, "n": n, "plan": plan, **await race.turn(brain, item, screens, hold=1.0, text=front(shot) if plan == "text" else "")}
        row["marked"] = right(row, shot) or id in ALSO and any(ALSO[id] in m["mark"] or m["mark"].endswith(" G") for m in row["marks"])
        row["ok"] = not row["error"] and row["marked"] and (id not in FOUND or bool(re.search(FOUND[id], row["text"] + " ".join(m.get("note") or "" for m in row["marks"]))))
        out.append(row)
    for id in screens.shots:                                     # the text of a screen is read once, before the clock
        await screens.frame(race.Item("pointing", id, id, ""))
    await asyncio.gather(*(one(id, way, n, plan) for n in range(args.rounds) for id in screens.shots for way in args.ways for plan in args.plan))
    for brain in brains.values():
        await brain.aclose()
    return sorted(out, key=lambda r: (r["way"], r["plan"], list(screens.shots).index(r["screen"]), r["n"]))


async def again(path: Path, screens: Screens) -> list[dict]:
    """The answers of an earlier run, placed by the code of today. No call."""
    rows = json.loads(path.read_text(encoding="utf-8"))["rows"]
    for row in rows:
        frame = await screens.frame(race.Item("pointing", row["id"], row["screen"], "", way=row["way"]))
        reader = race.MarkReader()
        marks = [p for p in reader.feed(row.get("wrote", "")) + reader.finish() if isinstance(p, race.Mark)]
        row["marks"] = [{"mark": f"{m.kind} {m.element and f'e{m.element}' or m.text or m.xy}", "box": await frame.find(m),
                         "xy": m.xy and [round(v * s) for v, s in zip(m.xy, (frame.image.scale_x, frame.image.scale_y) * 2)]} for m in marks]
        row["ok"] = not row["error"] and right(row, screens.shots[row["screen"]])
    return rows


def report(rows: list[dict]) -> None:
    for way in dict.fromkeys((r["way"], r.get("plan", "read"), r["screen"] in FOUND) for r in rows):
        mine = [r for r in rows if (r["way"], r.get("plan", "read"), r["screen"] in FOUND) == way]
        times = [r["clause"] for r in mine if r["clause"]]
        firsts = sorted(r["first_token"] for r in mine if r["first_token"])
        print(f"\n{way[0]}, plan {way[1]}{', the harder ones' if way[2] else ''}: {sum(r['ok'] for r in mine)} of {len(mine)} right, requests {sum(len(r['tools']) > 0 for r in mine) / len(mine) + 1:.1f}, first token {firsts[len(firsts) // 2]:.2f}, first clause {sorted(times)[len(times) // 2]:.2f} / {p95(times):.2f} s, "
              f"{sum(r['cost'] for r in mine):.4f} USD")
        for screen in dict.fromkeys(r["screen"] for r in mine):
            some = [r for r in mine if r["screen"] == screen]
            bad = [f"{[m['mark'] for m in r['marks']] or r['error'] or 'no mark'} «{r['text'][:90]}»" for r in some if not r["ok"]]
            print(f"   {screen:8} {sum(r['ok'] for r in some)}/{len(some)}" + "".join(f"\n       {b}" for b in bad))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--model", default=vendors.DEFAULT)
    parser.add_argument("--rounds", type=int, default=1)
    parser.add_argument("--ways", nargs="+", default=["elements", "quoted"], choices=race.WAYS)
    parser.add_argument("--plan", nargs="+", default=["read"], choices=["read", "text"])
    parser.add_argument("--hard", action="store_true", help="five more screens whose fault no message names")
    parser.add_argument("--only-hard", action="store_true")
    parser.add_argument("--together", type=int, default=10)
    parser.add_argument("--label", default="")
    parser.add_argument("--again", nargs="+", default=[], help="saved runs to place again, without a call")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    from dotenv import load_dotenv
    load_dotenv(race.REPO / ".env")
    if args.again:
        screens = Screens()
        report([row for name in args.again for row in asyncio.run(again(HOME / name, screens))])
        return 0
    screens = Screens(args.hard or args.only_hard)
    if args.only_hard:
        screens.shots = {k: screens.shots[k] for k in FOUND}
    each = len(screens.shots) * args.rounds * len(args.ways)
    price = each * len(args.plan) * (0.005 if "terra" in args.model else 0.0004)
    print(f"{each * len(args.plan)} questions to {args.model}, expected cost {price:.3f} USD", flush=True)
    began = time.monotonic()
    rows = asyncio.run(run(args, screens))
    report(rows)
    HOME.mkdir(parents=True, exist_ok=True)
    path = HOME / f"{datetime.now():%Y-%m-%d_%H%M%S}_{args.model.replace('/', '-')}_{args.label or 'run'}.json"
    path.write_text(json.dumps({"model": args.model, "label": args.label, "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    off = [(abs(m["xy"][0] - (m["box"][0] + m["box"][2]) / 2), abs(m["xy"][1] - (m["box"][1] + m["box"][3]) / 2))
           for r in rows if r["ok"] and r["way"] != "raw" for m in r["marks"][:1] if m["xy"] and m["box"] and m["box"][3] - m["box"][1] < 40]
    if off:
        print(f"\nits own coordinates beside a found word, {len(off)} marks: median {median(x for x, _ in off):.0f} across and "
              f"{median(y for _, y in off):.0f} up or down, P95 {p95([x for x, _ in off]):.0f} and {p95([y for _, y in off]):.0f} pixels")
    print(f"\n{sum(r['cost'] for r in rows):.4f} USD, {time.monotonic() - began:.0f} s, saved {path.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

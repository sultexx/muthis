"""The ways to hear without ElevenLabs, on the same clips at the same moment: the delay after the release, and the words.

    python scripts/v6_ears.py --estimate
    python scripts/v6_ears.py --rounds 3 --label compare
    python scripts/v6_ears.py --show <record.json>            a saved run again, no call

upload      the whole recording after the release, over a connection that opened while he talks
turn        the sound goes out while he talks, `gpt-transcribe` writes when the turn is committed
live-*      the same with `gpt-live-transcribe`, which writes while he talks; the word after the dash is its delay setting
The clips are played at the speed of speech. Those of a real person are counted apart from those of a computer voice.
Records stay in `~/Desktop/muthis_voice/results/ears`.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
import time
import wave
from datetime import datetime
from pathlib import Path
from statistics import median

sys.path[:0] = [str(Path(__file__).resolve().parent)]

from v6_joint import STEPS  # noqa: E402
from v6_talk import same  # noqa: E402
from v6_voice import RESULTS, p95, spoken_clip  # noqa: E402

from muthis.v6 import live_hearing  # noqa: E402
from muthis.v6.hearing import OpenAIEars  # noqa: E402
from muthis.v6.net import tls  # noqa: E402

CLIPS = Path.home() / "Desktop" / "muthis_voice"
HOME = RESULTS.parent / "ears"
WAYS = {"upload": ("", ""), "turn": ("gpt-transcribe", ""), "live-minimal": ("gpt-live-transcribe", "minimal"), "live-low": ("gpt-live-transcribe", "low")}
PAUSE_S = 0.4                    # between two clips


def seconds(clip: Path) -> float:
    with wave.open(str(clip)) as sound:
        return sound.getnframes() / sound.getframerate()


def clips() -> dict[Path, str]:
    """Every clip with the words that were really said; empty for a real person, whose words nobody wrote down."""
    made = {spoken_clip(words, "joint"): words for _, _, words in STEPS}
    return {**{clip: "" for clip in sorted(CLIPS.glob("b0_*.wav"))}, **dict(list(made.items())[:10])}


def words_of(text: str) -> list[str]:
    return re.findall(r"\w+", same(text))


def wrong_words(said: str, heard: str) -> tuple[int, int]:
    """(words to change, add or take away, words that were said)"""
    a, b = words_of(said), words_of(heard)
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        before, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            before, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, before + (x != y))
    return row[-1], len(a)


async def ask(clip: Path, way: str, line: live_hearing.Line | None, upload: OpenAIEars, start: asyncio.Event) -> dict:
    with wave.open(str(clip)) as sound:
        pcm = sound.readframes(sound.getnframes())
    wav, words, error, cost = clip.read_bytes(), "", "", 0.0
    hold = line.hold(asyncio.get_running_loop()) if line else None
    await start.wait()
    began = time.perf_counter()
    if hold:
        hold.start()
    for i in range(0, len(pcm), 640):                              # 20 ms
        await asyncio.sleep(max(0.0, began + i / 32000 - time.perf_counter()))
        if hold:
            hold.push(pcm[i:i + 640])
    await asyncio.sleep(max(0.0, began + len(pcm) / 32000 - time.perf_counter()))
    released = time.perf_counter()
    try:
        if hold:
            words, cost = await asyncio.wait_for(hold.finish(), 12), hold.cost_usd
        else:
            words, cost = await upload(wav), upload.price(wav)
    except Exception as problem:  # noqa: BLE001 - a refusal is a result
        error = f"{type(problem).__name__} {problem}"[:120]
    return {"clip": clip.name, "way": way, "delay_s": round(time.perf_counter() - released, 3), "words": words, "error": error, "cost_usd": cost}


async def run(args: argparse.Namespace) -> list[dict]:
    key, rows, some = os.environ["OPENAI_API_KEY"], [], clips()
    tls()                                                          # as the app does at its start, before any time limit
    lines = {way: live_hearing.Line(key, model=WAYS[way][0], delay=WAYS[way][1]) for way in args.ways if WAYS[way][0]}
    upload = OpenAIEars(key)
    await asyncio.gather(*(line.socket() for line in lines.values()))
    for n in range(args.rounds):
        for clip in some:
            start, warm = asyncio.Event(), asyncio.ensure_future(upload.warm())
            tasks = [asyncio.ensure_future(ask(clip, way, lines.get(way), upload, start)) for way in args.ways]
            await asyncio.sleep(0.05)
            start.set()
            rows += [{**row, "round": n, "said": some[clip]} for row in await asyncio.gather(*tasks)]
            await asyncio.gather(warm, return_exceptions=True)
            await asyncio.sleep(PAUSE_S)
    for line in lines.values():
        await line.aclose()
    return rows


def report(rows: list[dict]) -> None:
    for clip in dict.fromkeys(r["clip"] for r in rows):
        mine = [r for r in rows if r["clip"] == clip]
        print(f"\n{clip}   {mine[0]['said']}")
        for way in dict.fromkeys(r["way"] for r in mine):
            print(f"   {way:13}" + " | ".join(dict.fromkeys(r["words"] or r["error"] for r in mine if r["way"] == way)))
    print()
    for way in dict.fromkeys(r["way"] for r in rows):
        for who, some in (("a real person", [r for r in rows if r["way"] == way and not r["said"]]), ("computer voice", [r for r in rows if r["way"] == way and r["said"]])):
            delays = [r["delay_s"] for r in some if r["words"]]
            if not delays:
                print(f"{way:13} {who:14} no words")
                continue
            wrong = [wrong_words(r["said"], r["words"]) for r in some if r["said"]]
            print(f"{way:13} {who:14} median {median(delays):.2f} s, P95 {p95(delays):.2f}, worst {max(delays):.2f}, {len(delays)} of {len(some)} answered"
                  + (f", {sum(w for w, _ in wrong)} of {sum(n for _, n in wrong)} words wrong" if wrong else "") + f", {sum(r['cost_usd'] for r in some):.4f} USD")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--rounds", type=int, default=1)
    parser.add_argument("--ways", nargs="+", default=list(WAYS), choices=list(WAYS))
    parser.add_argument("--label", default="run")
    parser.add_argument("--estimate", action="store_true")
    parser.add_argument("--show", default="")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    if args.show:
        report(json.loads(Path(args.show).read_text(encoding="utf-8"))["rows"])
        return 0
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    minutes = sum(seconds(clip) for clip in clips()) * args.rounds / 60
    price = sum(live_hearing.USD_PER_MINUTE[WAYS[way][0] or OpenAIEars.MODEL] for way in args.ways) * minutes
    print(f"{len(clips())} clips, {args.rounds} rounds, {len(args.ways)} ways, {minutes:.1f} minutes of sound for each, expected cost {price:.3f} USD", flush=True)
    if args.estimate:
        return 0
    rows = asyncio.run(run(args))
    HOME.mkdir(parents=True, exist_ok=True)
    path = HOME / f"{datetime.now():%Y-%m-%d_%H%M%S}_{args.label}.json"
    path.write_text(json.dumps({"rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    report(rows)
    print(f"{sum(r['cost_usd'] for r in rows):.4f} USD, saved {path.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""The reserve for hearing, `gpt-transcribe`, on the clips in `~/Desktop/muthis_voice`: its delay after the release, and its words.

    python scripts/v6_ears.py --times 2

Warm is how the program uses it: the connection opens while he talks. Records stay in `~/Desktop/muthis_voice/results/ears`.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from statistics import median

sys.path[:0] = [str(Path(__file__).resolve().parent)]

from v6_voice import RESULTS, p95  # noqa: E402

from muthis.v6.hearing import OpenAIEars  # noqa: E402

CLIPS = Path.home() / "Desktop" / "muthis_voice"
HOME = RESULTS.parent / "ears"


async def ask(clip: Path, warm: bool) -> dict:
    ears = OpenAIEars(os.environ["OPENAI_API_KEY"])
    if warm:
        await ears.warm()
        await asyncio.sleep(0.5)
    wav, began = clip.read_bytes(), time.perf_counter()
    try:
        words, error = await ears(wav), ""
    except Exception as problem:  # noqa: BLE001 - a refusal is a result
        words, error = "", f"{type(problem).__name__} {getattr(problem, 'status_code', '')}".strip()
    return {"clip": clip.name, "warm": warm, "delay_s": round(time.perf_counter() - began, 3), "words": words, "error": error, "cost_usd": ears.price(wav)}


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--times", type=int, default=1)
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    clips = [*sorted(CLIPS.glob("b0_*.wav")), *sorted((CLIPS / "spoken").glob("*.wav"))]
    price = sum(OpenAIEars("").price(clip.read_bytes()) for clip in clips) * args.times * 2
    print(f"{len(clips)} clips, {args.times} times warm and cold, expected cost {price:.4f} USD", flush=True)
    rows = [await ask(clip, warm) for _ in range(args.times) for clip in clips for warm in (True, False)]     # one at a time: this is about delay
    for clip in clips:
        print(f"   {clip.name}: " + " | ".join(dict.fromkeys(r["words"] or r["error"] for r in rows if r["clip"] == clip.name)))
    for warm in (True, False):
        delays = [r["delay_s"] for r in rows if r["warm"] == warm and not r["error"]]
        print(f"{'warm' if warm else 'cold'}: median {median(delays):.2f} s, P95 {p95(delays):.2f} s, {len(delays)} of {len(clips) * args.times} answered")
    HOME.mkdir(parents=True, exist_ok=True)
    path = HOME / f"{datetime.now():%Y-%m-%d_%H%M%S}_gpt-transcribe.json"
    path.write_text(json.dumps({"rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{sum(r['cost_usd'] for r in rows):.4f} USD, saved {path.name}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))

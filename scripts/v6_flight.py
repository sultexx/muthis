"""One page about the last session of Mut'his: its turns, its longest standstills with their cause, its load.

    python scripts/v6_flight.py                 the last session
    python scripts/v6_flight.py --session 2     the one before it
    python scripts/v6_flight.py <file.jsonl>    a saved record

There are no words, no answers and no names of files in it, so it can be sent as it is.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from statistics import median
from typing import Any, Iterable, Optional

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "src")]

from muthis.v6.flight import folder  # noqa: E402


def read(paths: Iterable[Path]) -> list[dict]:
    rows = []
    for path in paths:
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                rows.append(json.loads(line))
            except ValueError:
                continue                          # the laptop went off in the middle of a line
    return sorted(rows, key=lambda r: r["at"])


def sessions(rows: list[dict]) -> list[list[dict]]:
    out: list[list[dict]] = []
    for row in rows:
        if row["t"] == "session" or not out:
            out.append([])
        out[-1].append(row)
    return out


def p95(values: list[float]) -> float:
    return sorted(values)[min(len(values) - 1, int(0.95 * len(values)))]


def spread(values: list[float], unit: str = "ms") -> str:
    return f"{median(values):.0f} / {p95(values):.0f} / {max(values):.0f} {unit} (n {len(values)})" if values else "-"


def turns(rows: list[dict]) -> dict[int, dict[str, Any]]:
    """Every turn as one dictionary: its steps in seconds after the release, its tools and requests, how it ended."""
    out: dict[int, dict[str, Any]] = defaultdict(lambda: {"steps": {}, "tools": [], "requests": [], "began": 0.0})
    for row in rows:
        turn = out[row["turn"]] if row.get("turn") else None
        if turn is None:
            continue
        if row["t"] == "press":
            turn["began"] = row["at"]
        elif row["t"] == "step":
            turn["steps"][row["name"]] = row["ms"] / 1000
        elif row["t"] == "tool" and row["state"] == "finished":
            turn["tools"].append(row)
        elif row["t"] == "request":
            turn["requests"].append(row)
        elif row["t"] in ("heard", "over", "sound", "silence", "hook"):
            turn[row["t"]] = row
    return {n: t for n, t in out.items() if t["began"]}


def clock(at: float) -> str:
    return f"{datetime.fromtimestamp(at / 1000):%H:%M:%S}"


def _turn(number: int, turn: dict) -> str:
    steps, over = turn["steps"], turn.get("over", {})
    cell = lambda name: f"{steps[name]:6.2f}" if name in steps else "     -"                         # noqa: E731
    tools = " ".join(f"{t['name']}:{t['status']}:{t['ms'] / 1000:.1f}" for t in turn["tools"])
    end = "cut" if over.get("cut") else over.get("line") or ""
    return (f"{number:>4} {clock(turn['began'])} {turn.get('heard', {}).get('by', '-')[:12]:12} " + " ".join(map(cell, NAMES))
            + f" {len(turn['requests']):>3} {over.get('usd', 0):.4f} {tools} {end}".rstrip())


NAMES = ("transcript", "first_token", "useful_word", "first_mark", "end")


def stalls(rows: list[dict]) -> list[dict]:
    return sorted((r for r in rows if r["t"] == "stall"), key=lambda r: -r["ms"])


def why(row: dict) -> str:
    if row.get("asleep_ms", 0) > 1000:
        return "the laptop slept"
    said = row.get("where") or row.get("about") or "no cause seen"
    return said + (" (no thread of the core ran: the whole laptop was busy, or one call kept Python)" if row.get("all_threads") else "")


def page(rows: list[dict]) -> str:
    head, loads = rows[0], [r for r in rows if r["t"] == "load"]
    done = turns(rows)
    out = [f"Mut'his, {datetime.fromtimestamp(rows[0]['at'] / 1000):%Y-%m-%d %H:%M} to {clock(rows[-1]['at'])}, {head.get('commit', '')} {head.get('model', '')}"
           + ("" if rows[-1]["t"] == "closed" else ", no regular end")]
    ready = {r["what"]: r["ms"] / 1000 for r in reversed(rows) if r["t"] == "ready"}          # the first one: a stage may come again
    out.append("ready after " + ", ".join(f"{what} {s:.1f} s" for what, s in ready.items()) if ready else "")
    out += ["", f"TURNS, {len(done)}: seconds after the release, requests, USD, tools (status, seconds)",
            f"{'':>4} {'':8} {'heard by':12} {'words':>6} {'token':>6} {'said':>6} {'mark':>6} {'end':>6}"]
    out += [_turn(n, t) for n, t in list(done.items())[-40:]]
    for title, name in (("words ready", "transcript"), ("first useful word", "useful_word"), ("first mark", "first_mark")):
        out.append(f"{title}: {spread([t['steps'][name] * 1000 for t in done.values() if name in t['steps']])}   median / P95 / worst")
    out.append(f"key callback: {spread([t['hook']['ms'] for t in done.values() if 'hook' in t])}; key to the first sound block: "
               f"{spread([t['sound']['ms'] for t in done.values() if 'sound' in t])}; key to silence: {spread([t['silence']['ms'] for t in done.values() if 'silence' in t])}")
    drawn: dict[str, list[float]] = defaultdict(list)
    for r in rows:
        if r["t"] == "seen" and r["name"] != "say":              # a sentence arrives long before it is spoken
            drawn[r["name"]].append(r["ms"])
    out.append("drawn after its arrival at the stage: " + (", ".join(f"{name} {spread(v)}" for name, v in drawn.items()) or "not measured by this stage"))
    worst = stalls(rows)
    out += ["", f"STANDSTILLS over 100 ms: {len(worst)}"]
    out += [f"{r['ms']:8.0f} ms {clock(r['at'])} turn {r.get('turn', '-')!s:>3} {r['who']:5} {why(r)}" for r in worst[:10]]
    out += ["", "LOAD, the first and the last line"]
    out += [f"{clock(r['at'])} " + " ".join(f"{k} {v:.0f}" for k, v in r.items() if k not in ("at", "t", "turn")) for r in (loads[:1] + loads[-1:] if loads else [])]
    return "\n".join(out)


def last(which: int = 1, home: Optional[Path] = None) -> list[dict]:
    paths = sorted((home or folder()).glob("*.jsonl"), key=lambda p: p.stat().st_mtime)[-3:]
    found = sessions(read(paths))
    return found[-which] if len(found) >= which else []


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("file", nargs="?", default="")
    parser.add_argument("--session", type=int, default=1, help="1 is the last one")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    rows = sessions(read([Path(args.file)]))[-args.session] if args.file else last(args.session)
    print(page(rows) if rows else f"nothing was recorded yet in {folder()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

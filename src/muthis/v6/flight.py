"""The flight recorder: what happened, when, and what held the program, so that a standstill can be explained afterwards.

One JSON line for each event in `%LOCALAPPDATA%\\Muthis\\flight\\<date>.jsonl`. `note` may be called from any thread and only puts
a tuple in a queue; one thread of its own cleans, writes and deletes. Every event has a closed list of fields, and every word a
closed list of values, so his words, the answer and the names of files, windows and sites cannot come into the file.

    at      milliseconds since 1970        t     the event, see EVENTS        turn     the number of the press
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import queue
import re
import sys
import threading
import time
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Optional

from . import contract, machine

logger = logging.getLogger("muthis.v6.flight")

ENV = "MUTHIS_FLIGHT"
KEEP_DAYS = 7
KEEP_BYTES = 20 * 1024 * 1024
FILE_BYTES = KEEP_BYTES // 2          # a day that writes more goes on in <date>.1.jsonl
GATHER_S = 0.5                       # events of this long are written together
BEAT_S = 0.05
LATE_S = 0.1                          # a beat later than this is a standstill
LOOK_S = 0.05                        # how often the second thread looks at the loop
LOAD_IN_TURN_S, LOAD_IDLE_S = 5.0, 60.0

STEPS = ("transcript", "first_token", "first_clause", "first_word", "useful_word", "first_mark", "first_drawing", "end")
STATUS = ("ok", "empty", "missing", "refused", "failed", "timeout", "too_big", "unsupported", "no_text", "error", "stopped", "cut")
TOOLS = ("search", "open_page", "run_code", "read_file", "ask_document", "look", "scene")
EARS = ("scribe_v3_live", "scribe_v2_realtime", "gpt-transcribe", "gpt-live-transcribe", "stand-in", "typed")
SPOKEN = ("MIC_LINE", "MODEL_LINE", "BUDGET_LINE", "UNHEARD_LINE", "HEARING_LINE", "CREDIT_LINE", "MONEY_LINE", "EMPTY_LINE", "BROKEN_LINE", "STOPPED_LINE")
SCENES = ("part", "engine", "gears", "circuit", "rc", "cpu")
_CODE = re.compile(r"[\w.<>]{1,120}:\d+(?: < [\w.<>]{1,120}:\d+){0,3}")
_MODEL = re.compile(r"(?:gpt|claude|scribe)[\w.-]{1,50}")
_COMMIT = re.compile(r"(?:(?:v6|stage)-m?\d\w?(?:-\d+-g[0-9a-f]{7,12})?|[0-9a-f]{7,12})(?:-dirty)?")

Check = Callable[[Any], Any]


def _number(value: Any) -> Any:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError
    return value if isinstance(value, int) else round(value, 5 if abs(value) < 0.1 else 1)


def _yes(value: Any) -> bool:
    return bool(value)


def _word(*allowed: str) -> Check:
    return lambda value: value if isinstance(value, str) and value in allowed else "other"


def _like(shape: re.Pattern) -> Check:
    return lambda value: value if isinstance(value, str) and shape.fullmatch(value) else "other"


_KNOWN = {*contract.CORE_TO_STAGE, *contract.STYLES, *SCENES, "pen", "model", "first"}


def _about(value: Any) -> str:
    """What the stage was doing: only the names of messages, scenes and styles."""
    return " ".join(w for w in str(value).replace(",", " ").split() if w in _KNOWN)


N, T = _number, _word(*contract.CORE_TO_STAGE)
EVENTS: dict[str, dict[str, Check]] = {
    "session": {"commit": _like(_COMMIT), "model": _like(_MODEL), "pid": N, "zoom": N, "ram_mb": N},
    "ready": {"ms": N, "what": _word("stage", "voice", "model", "key", "tree")},
    "closed": {},
    # ── the turn ──
    "press": {"loop_ms": N}, "hook": {"ms": N}, "sound": {"ms": N},     # until the loop knew, the callback of the key, the first block of sound
    "release": {"held_ms": N},
    "heard": {"by": _word(*EARS), "sound_ms": N, "ms": N, "ok": _yes, "reserve": _yes},
    "picture": {"ms": N, "grab_ms": N, "tree_ms": N, "encode_ms": N, "elements": N, "tree": _word("ok", "empty", "late", "busy", "failed"), "kb": N},
    "prepared": {"ms": N, "fresh": N, "cached": N, "written": N, "ok": _yes},
    "request": {"n": N, "model": _like(_MODEL), "fresh": N, "cached": N, "written": N, "out": N, "first_ms": N, "ms": N, "prepared": _yes},
    "tool": {"name": _word(*TOOLS), "state": _word("started", "finished"), "status": _word(*STATUS), "ms": N},
    "docker": {"what": _word("wake", "spare", "used", "normal", "left"), "ms": N, "ok": _yes},
    "step": {"name": _word(*STEPS), "ms": N},                                    # after the release
    "over": {"cut": _yes, "calls": N, "usd": N, "line": _word(*SPOKEN), "ms": N, "marks": N},
    "silence": {"ms": N},                                                       # from the key to the last sample
    # ── the stage ──
    "sent": {"name": T, "seq": N, "bytes": N, "waiting": N},
    "seen": {"name": T, "seq": N, "ms": N, "back_ms": N},                       # ms: from its arrival to its first frame; back_ms: until we knew
    "stage": {"what": _word("connected", "gone", "late_frames", "memory_mb"), "value": N},
    # ── what stood still ──
    "stall": {"who": _word("core", "stage", "key"), "ms": N, "where": _like(_CODE), "about": _about, "all_threads": _yes, "asleep_ms": N},
    "load": {k: N for k in ("core_mb", "stage_mb", "free_mb", "commit_free_mb", "threads", "handles", "tasks", "player", "hub", "ears", "containers",
                            "cpu", "core_cpu")},
}


def clean(event: str, facts: dict) -> Optional[dict]:
    """Only what EVENTS allows. None for an unknown event."""
    fields, out = EVENTS.get(event), {}
    if fields is None:
        return None
    for key, value in facts.items():
        if key in fields and value is not None:
            try:
                out[key] = fields[key](value)
            except (ValueError, TypeError):
                continue
    return out


def folder() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "Muthis" / "flight"


class Recorder:
    def __init__(self, home: Path, *, today: Callable[[], str] = lambda: f"{datetime.now():%Y-%m-%d}") -> None:
        self._home, self._today = home, today
        self._queue: queue.SimpleQueue = queue.SimpleQueue()
        self._zero = time.time() - time.perf_counter()          # one clock for all lines, also when Windows corrects its own
        self._thread = threading.Thread(target=self._run, name="muthis-flight", daemon=True)
        self.turn, self.broken, self.lines = 0, False, 0
        self._out: Any = None
        self._path: Optional[Path] = None
        self.gauges: dict[str, Callable[[], Any]] = {}           # read on the loop, so they must be quick
        self.slow_gauges: dict[str, Callable[[], Any]] = {}      # read on the thread of the recorder
        self._thread.start()

    def note(self, event: str, turn: Optional[int], facts: dict) -> None:
        if not self.broken:
            self._queue.put((time.perf_counter(), event, self.turn if turn is None else turn, facts))

    def close(self) -> None:
        self.note("closed", 0, {})
        self._queue.put(None)
        self._thread.join(2.0)

    # ── its own thread ──

    def _run(self) -> None:
        try:
            self._tidy()
            going = True
            while going:
                batch = [self._queue.get()]
                time.sleep(GATHER_S if batch[0] is not None else 0)
                while not self._queue.empty():
                    batch.append(self._queue.get())
                going = None not in batch
                self._write("".join(self._line(*item) for item in batch if item is not None))
        except Exception as error:  # noqa: BLE001 - the recorder must never cost him the program
            self.broken = True
            logger.warning("[flight] cannot write (%s), going on without the recorder", type(error).__name__)
        finally:
            if self._out is not None:
                self._out.close()

    def _line(self, when: float, event: str, turn: int, facts: dict) -> str:
        if event == "load":
            facts = {**facts, **machine.load(), **{name: _quiet(read) for name, read in self.slow_gauges.items()}}
        kept = clean(event, facts)
        if kept is None:
            return ""
        self.lines += 1
        return json.dumps({"at": round((self._zero + when) * 1000, 1), "t": event, **({"turn": turn} if turn else {}), **kept},
                          separators=(",", ":")) + "\n"

    def _write(self, text: str) -> None:
        if not text:
            return
        path = self._home / f"{self._today()}.jsonl"
        if self._out is not None and (self._path != path or self._out.tell() > FILE_BYTES):
            self._out.close()
            self._out = None
        if self._out is None:
            if path.is_file() and path.stat().st_size > FILE_BYTES:
                path.replace(path.with_suffix(".1.jsonl"))
                self._tidy()
            self._out, self._path = open(path, "ab"), path          # stays open: opening it for every line costs more than all the rest
        self._out.write(text.encode())
        self._out.flush()

    def _tidy(self) -> None:
        self._home.mkdir(parents=True, exist_ok=True)
        size, oldest = 0, time.time() - KEEP_DAYS * 86400
        for path in sorted(self._home.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True):
            size += path.stat().st_size
            if path.stat().st_mtime < oldest or size > KEEP_BYTES:
                path.unlink()


def _quiet(read: Callable[[], Any]) -> Any:
    try:
        return read()
    except Exception:  # noqa: BLE001 - one number that is missing
        return None


# ── what held the loop ──

def where(frame: Any) -> str:
    """The innermost functions, ours and those of a library: `screen.changed:130 < screen.watch:177`. Names of code, never data."""
    names: list[str] = []
    while frame is not None and len(names) < 12:
        module = frame.f_globals.get("__name__", "?").rsplit(".", 1)[-1]
        names.append(f"{module}.{frame.f_code.co_name}:{frame.f_lineno}")
        ours = str(frame.f_globals.get("__name__", "")).startswith("muthis")
        if ours and len(names) > 2:
            break
        frame = frame.f_back
    # the innermost one, and the nearest functions of ours around it
    return " < ".join(names if len(names) <= 4 else [*names[:2], *names[-2:]])


class Heart:
    """A beat every 50 ms on the loop. A second thread looks what the loop does when a beat does not come."""

    def __init__(self, recorder: Recorder, loop: asyncio.AbstractEventLoop) -> None:
        self._recorder, self._loop = recorder, loop
        self._id = threading.get_ident()
        self._beat_at = time.perf_counter()
        self._awake = machine.awake_s()
        self._load_at = 0.0
        self._places: Counter = Counter()
        self._thread_late = 0.0
        self._stop = threading.Event()
        self._timer = loop.call_later(BEAT_S, self._beat)
        threading.Thread(target=self._watch, name="muthis-flight-watch", daemon=True).start()

    def _beat(self) -> None:
        now, awake = time.perf_counter(), machine.awake_s()
        late = now - self._beat_at - BEAT_S
        if late > LATE_S:
            asleep = (now - self._beat_at) - (awake - self._awake)
            place = self._places.most_common(1)
            self._recorder.note("stall", None, {"who": "core", "ms": late * 1000, "where": place[0][0] if place else None,
                                                "all_threads": self._thread_late > late / 2, "asleep_ms": asleep * 1000 if asleep > 1 else None})
        self._beat_at, self._awake = now, awake
        self._thread_late = 0.0
        if self._places:
            self._places = Counter()
        if now - self._load_at >= (LOAD_IN_TURN_S if self._recorder.turn else LOAD_IDLE_S):
            self._load_at = now
            self._recorder.note("load", None, {"tasks": len(asyncio.all_tasks(self._loop)), "threads": threading.active_count(),
                                               **{name: _quiet(read) for name, read in self._recorder.gauges.items()}})
        self._timer = self._loop.call_later(BEAT_S, self._beat)

    def _watch(self) -> None:
        last = time.perf_counter()
        wait = LOOK_S
        while not self._stop.wait(wait):
            now = time.perf_counter()
            self._thread_late = max(self._thread_late, now - last - wait)
            last = now
            held = now - self._beat_at > BEAT_S + LATE_S / 2
            wait = LOOK_S / 4 if held else LOOK_S              # closer while something holds it, rarely otherwise
            if held:
                frame = sys._current_frames().get(self._id)
                if frame is not None:
                    self._places[where(frame)] += 1

    def stop(self) -> None:
        self._stop.set()
        self._timer.cancel()


# ── the one recorder of the program ──

_recorder: Optional[Recorder] = None
_heart: Optional[Heart] = None


def start(home: Optional[Path] = None, **session: Any) -> Optional[Recorder]:
    """On the loop. MUTHIS_FLIGHT=0 switches it off, a folder there takes the place of the usual one."""
    global _recorder, _heart
    chosen = os.getenv(ENV, "")
    if chosen == "0" or _recorder is not None:
        return _recorder
    _recorder = Recorder(home or (Path(chosen) if len(chosen) > 1 else folder()))
    _heart = Heart(_recorder, asyncio.get_running_loop())
    note("session", 0, pid=os.getpid(), **machine.about(), **session)
    return _recorder


def stop() -> None:
    global _recorder, _heart
    if _heart is not None:
        _heart.stop()
    if _recorder is not None:
        _recorder.close()
    _recorder = _heart = None


def note(event: str, turn: Optional[int] = None, /, **facts: Any) -> None:
    """One event. Without `turn` it belongs to the live turn. Costs microseconds, from any thread, and nothing when it is off."""
    if _recorder is not None:
        _recorder.note(event, turn, facts)


def live(turn: int) -> None:
    """The number of the live turn; 0 when he is waiting for nothing."""
    if _recorder is not None:
        _recorder.turn = turn


def gauge(name: str, read: Callable[[], Any], *, slow: bool = False) -> None:
    if _recorder is not None:
        (_recorder.slow_gauges if slow else _recorder.gauges)[name] = read


__all__ = ["EVENTS", "Heart", "Recorder", "clean", "folder", "gauge", "live", "note", "start", "stop", "where"]

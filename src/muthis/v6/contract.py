"""The messages between the core and the stage, version 1. Small JSON, checked in both directions.

    {"v":1, "turn":12, "seq":340, "t":"<name>", ...}

Unknown keys are dropped, numbers are clamped, text is made plain. No code, HTML or file path travels.
"""

from __future__ import annotations

import base64
import binascii
import json
import math
import re
from dataclasses import dataclass
from typing import Any, Callable, Optional

VERSION = 1
STATES = ("idle", "listening", "thinking", "speaking")
# `correct` strikes a word out and writes `note` over it by hand, `bracket` holds lines together beside `note`, `number` is step 1 to 3.
# `trace` follows `paths`, such as every wire of one node; its `box` goes around them.
KINDS = ("circle", "underline", "arrow", "point", "correct", "bracket", "number", "trace")
TOOL_STATES = ("started", "finished", "failed")
SERVICES = ("mic", "voice", "model", "search", "docker", "documents")
# The last word of a failed tool's `detail`. `HTTP 403` and the like stand beside these.
REASONS = ("not running", "missing", "refused", "timeout", "too_big", "unsupported", "no_text", "no_credit", "failed")
STYLES = ("ink", "plan", "real", "xray")
LOOKS = ("ink", "line", "real", "xray", "off")      # what one part can wear
# Where a result comes from. Only the program that produced it may say `executed`, `calculated` or `extracted`. What the model wrote
# itself is `generated`, or `predicted` when it is the output it expects. `failed`: nothing was produced. A program that ran and
# stopped with an error was executed: its `exit` says how it ended.
ORIGINS = ("executed", "calculated", "extracted", "generated", "predicted", "failed")
PLACES = ("left", "right", "top", "bottom", "away", "here", "home")     # away: out of his work, here: beside his pointer
MOODS = ("quiet", "natural", "playful")
FEELINGS = ("greet", "puzzled", "sorry", "proud")                        # only from something that happened, never from the model
BUILD_ENDS = ("ready", "failed", "cut")
CAN = ("results", "timed", "trace", "steps", "live", "guide", "recipes")     # timed: it holds a mark until its sentence. live: `result.more`
MEASURES = ("visible", "stall", "late_frames", "memory_mb")
MAX_PARTS = 64
MAX_BYTES = 64 * 1024
RESULT_BYTES = 768 * 1024                           # one `result`, because it can hold a picture. Every other message: MAX_BYTES
_NAME = re.compile(r"^[A-Za-z][\w.-]{0,39}$")
_PATH = re.compile(r"(?:[A-Za-z]:|\\\\|(?<![\w:/])/|~)[\\/]?(?:[^\\/\s\"'<>|]+[\\/])+([^\\/\s\"'<>|]*)")

Check = Callable[[Any], Any]


class Bad(ValueError):
    """This value cannot be used at all."""


def plain_text(value: Any, limit: int = 400) -> str:
    """No tags, no paths (only the file name stays), one line, a fixed length."""
    if not isinstance(value, (str, int, float)) or isinstance(value, bool):
        raise Bad("text")
    text = re.sub(r"<[!/?A-Za-z][^<>]*>", " ", str(value))
    text = _PATH.sub(lambda m: m[1], text)
    text = " ".join("".join(c if c.isprintable() else " " for c in text).split())
    return text if len(text) <= limit else text[:limit - 1] + "…"


def text(limit: int) -> Check:
    return lambda value: plain_text(value, limit)


def block(limit: int) -> Check:
    """Text with its lines, such as code or an output, letter for letter. It is data: the stage writes it as text, never as HTML."""
    def check(value: Any) -> str:
        if not isinstance(value, str):
            raise Bad("text")
        kept = "".join(c if c.isprintable() or c in "\n\t" else " " for c in value.replace("\r\n", "\n"))
        return kept if len(kept) <= limit else kept[:limit - 1] + "…"
    return check


def picture(value: Any) -> str:
    """A PNG, JPEG or WebP that the core has drawn again itself, in base64."""
    if not isinstance(value, str) or len(value) > 700_000:
        raise Bad("picture")
    try:
        start = base64.b64decode(value, validate=True)[:12]
    except (binascii.Error, ValueError):
        raise Bad("picture") from None
    if not (start.startswith((b"\x89PNG", b"\xff\xd8\xff")) or (start[:4], start[8:]) == (b"RIFF", b"WEBP")):
        raise Bad("picture")
    return value


def number(low: float, high: float, *, whole: bool = False) -> Check:
    def check(value: Any):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise Bad("number")
        value = min(max(value, low), high)
        return int(round(value)) if whole else value
    return check


def one_of(*allowed: str) -> Check:
    def check(value: Any):
        if value not in allowed:
            raise Bad("choice")
        return value
    return check


def flag(value: Any) -> bool:
    if not isinstance(value, bool):
        raise Bad("flag")
    return value


def name(value: Any) -> str:
    if not isinstance(value, str) or not _NAME.match(value):
        raise Bad("name")
    return value


def box(value: Any) -> list[int]:
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        raise Bad("box")
    side = number(-32768, 32767, whole=True)
    x1, y1, x2, y2 = (side(v) for v in value)
    return [min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)]


def point(value: Any) -> list[int]:
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise Bad("point")
    side = number(-32768, 32767, whole=True)
    return [side(v) for v in value]


def list_of(check: Check, limit: int) -> Check:
    def run(value: Any) -> list:
        if not isinstance(value, (list, tuple)):
            raise Bad("list")
        return [check(v) for v in value[:limit]]
    return run


def simple(value: Any) -> Any:
    """A scene value: a number, a flag, a short word, nothing, or a short list of those."""
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return number(-1e9, 1e9)(value)
    if isinstance(value, str):
        return plain_text(value, 60)
    if isinstance(value, (list, tuple)):
        if any(isinstance(v, (list, tuple, dict)) for v in value):
            raise Bad("value")
        return [simple(v) for v in value[:16]]
    raise Bad("value")


def looks(value: Any) -> dict:
    """`look`: a flat map from part names to looks. An empty map gives every part the look of the scene."""
    return _looks(value)[0]


def _looks(value: Any) -> tuple[dict, list[str]]:
    """The usable entries, and the names of the others. Bad when nothing can be used."""
    if not isinstance(value, dict):
        raise Bad("look")
    good = {part: worn for part, worn in value.items()
            if isinstance(part, str) and _NAME.match(part) and isinstance(worn, str) and worn in LOOKS}
    good = dict(list(good.items())[:MAX_PARTS])
    if value and not good:
        raise Bad("look")
    return good, [f"look.{str(part)[:30]}" for part in value if part not in good]


# Keys every scene shares. Pause is speed 0.
SHARED: dict[str, Check] = {
    "style": one_of(*STYLES), "sel": simple, "speed": number(0, 4), "explode": number(0, 1),
    "iso": simple, "look": looks, "cam": simple, "step": number(0, 999, whole=True),
}


LOOK_KEYS = tuple(SHARED)          # what an explanation may change by itself: none of them changes a number


def scene_values(value: Any, known: Optional[set[str]] = None) -> tuple[dict, list[str]]:
    """A scene change. `known` is the open scene's own keys; None means the stage will judge them."""
    if not isinstance(value, dict):
        raise Bad("set")
    clean, dropped = {}, []
    for key, item in value.items():
        check = SHARED.get(key) or (simple if isinstance(key, str) and _NAME.match(key)
                                    and (known is None or key in known) else None)
        try:
            if check is None:
                raise Bad("key")
            if check is looks:
                clean[key], lost = _looks(item)
                dropped += lost
                continue
            clean[key] = check(item)
            if clean[key] != item and isinstance(item, (int, float)) and not isinstance(item, bool):
                dropped.append(f"{key}: clamped to {clean[key]}")
        except Bad:
            dropped.append(str(key)[:40])
    return clean, dropped


def _set(value: Any) -> dict:
    return scene_values(value)[0]


def _scene_line(value: Any) -> dict:
    if not isinstance(value, dict):
        raise Bad("scene")
    return {"name": name(value.get("name")), "about": plain_text(value.get("about", ""), 120)}


def _part_line(value: Any) -> dict:
    """One saved model and the names he may call it by."""
    if not isinstance(value, dict):
        raise Bad("part")
    return {"id": name(value.get("id")), "names": list_of(text(40), 12)(value.get("names", []))}


def _trace_step(value: Any) -> dict:
    """One moment of a program that ran: the line it is at, what its names hold, and what it has printed since the step before."""
    if not isinstance(value, dict):
        raise Bad("step")
    names = [[plain_text(pair[0], 40), block(80)(pair[1])] for pair in value.get("vars", [])[:12]
             if isinstance(pair, (list, tuple)) and len(pair) == 2]
    return {"line": LINE(value.get("line")), "vars": names, **({"out": block(200)(value["out"])} if value.get("out") else {})}


def _body(value: Any) -> dict:
    """The body of a result. Its rules depend on `kind`: see RESULT_BODIES."""
    raise Bad("body")


ID = number(0, 10 ** 9, whole=True)
LINE = number(1, 10 ** 6, whole=True)
SIDE = number(1, 8192, whole=True)
MS = number(0, 3_600_000, whole=True)
STAMP = number(0, 2 ** 53, whole=True)          # milliseconds since 1970
Fields = dict[str, tuple[Check, bool]]          # field -> (check, required)

# One mechanism for everything a tool or a calculation shows. A new kind is one entry here and one component on the stage.
RESULT_BODIES: dict[str, Fields] = {
    # `text` starts at line `from`; `marks` are the lines that matter: the one that failed, or the ones that changed.
    "code": {"text": (block(20_000), False), "from": (LINE, False), "marks": (list_of(LINE, 40), False),
             "out": (block(8_000), False), "err": (block(4_000), False), "exit": (number(-2 ** 31, 2 ** 31, whole=True), False),
             "steps": (list_of(_trace_step, 200), False)},           # measured while it ran, `result.step` moves through them
    "table": {"head": (list_of(text(80), 12), False), "rows": (list_of(list_of(text(80), 12), 60), True)},
    "image": {"data": (picture, True), "w": (SIDE, True), "h": (SIDE, True), "box": (box, False)},   # box: what matters in it
}

CORE_TO_STAGE: dict[str, Fields] = {
    "turn.start": {}, "turn.cancel": {},
    "state": {"value": (one_of(*STATES), True), "level": (number(0, 1), False)},     # level: how loud he is
    "heard": {"text": (text(2000), True)},
    "say": {"id": (ID, True), "text": (text(1000), True), "at_ms": (MS, True), "dur_ms": (MS, True)},
    # With `say` the core sends it as soon as it knows the place, and the stage starts early enough that the pen arrives with the sentence.
    # `step`: its place in an explanation. The one that is spoken is strong, the ones before it stay and are pale.
    # `on`: it stands on the picture of this result and not on the screen; `box` and `paths` are then in the pixels of that picture.
    "mark": {"id": (ID, True), "kind": (one_of(*KINDS), True), "box": (box, True), "note": (text(60), False),
             "say": (ID, False), "order": (number(1, 3, whole=True), False), "step": (number(1, 30, whole=True), False), "on": (ID, False),
             "paths": (list_of(list_of(point, 64), 40), False)},
    "mark.clear": {"ids": (list_of(ID, 64), False), "all": (flag, False)},
    "tool": {"id": (ID, True), "name": (text(40), True), "state": (one_of(*TOOL_STATES), True),
             "detail": (text(80), False), "ms": (MS, False)},
    # Shown at once, or with the sentence `say`. `of` is the earlier result it is compared with; both stay visible.
    "result": {"id": (ID, True), "kind": (one_of(*RESULT_BODIES), True), "origin": (one_of(*ORIGINS), True), "title": (text(80), True),
               "body": (_body, True), "note": (text(200), False), "of": (ID, False), "say": (ID, False), "ms": (MS, False), "open": (flag, False)},
    "result.more": {"id": (ID, True), "text": (block(4_000), False), "end": (flag, False)},    # `open`: the text still comes, in these
    "result.step": {"id": (ID, True), "n": (number(1, 200, whole=True), True), "say": (ID, False)},
    "result.close": {"ids": (list_of(ID, 16), False), "all": (flag, False)},
    "body": {"to": (one_of(*PLACES), False), "mood": (one_of(*MOODS), False)},     # he told the character to move or to calm down
    "feel": {"value": (one_of(*FEELINGS), True)},
    "guide": {},                                                                   # he asked what Mut'his can do
    # A new object, made while he watches. Each `line` is one line of a recipe (branch proof/recipe): data that the stage checks, never code.
    "build.start": {"id": (ID, True), "title": (text(80), True), "eta_ms": (MS, False)},
    "build.line": {"id": (ID, True), "line": (block(8_000), True)},
    "build.end": {"id": (ID, True), "state": (one_of(*BUILD_ENDS), True)},
    "scene.open": {"scene": (name, True), "set": (_set, False)},
    "scene.set": {"scene": (name, True), "set": (_set, True)},
    "undo": {}, "redo": {}, "scene.close": {}, "sync": {},
    "health": {"service": (one_of(*SERVICES), True), "ok": (flag, True), "checked_ms": (STAMP, True),
               "hint": (text(120), True)},
}
STAGE_TO_CORE: dict[str, Fields] = {
    # `can`: what this stage does of the newer messages, so that the core never has to guess: CAN.
    "hello": {"scenes": (list_of(_scene_line, 40), True), "parts": (list_of(_part_line, 200), False), "can": (list_of(name, 20), False)},
    "scene.state": {"scene": (name, True), "state": (_set, True), "keys": (list_of(name, 60), False),
                    "facts": (list_of(text(160), 20), False), "selected": (simple, False),
                    "pointing": (simple, False), "dropped": (list_of(text(80), 40), False)},
    "scene.set": {"scene": (name, True), "set": (_set, True)},
    "scene.close": {"scene": (name, True)},                                  # he closed it, or it broke
    "result.close": {"id": (ID, True)},                                      # he closed it by hand
    "build.state": {"id": (ID, True), "parts": (number(0, 200, whole=True), True), "state": (one_of("building", *BUILD_ENDS), True),
                    "part": (name, False), "problem": (text(120), False)},   # `part`, once it is saved: its id in the library
    # visible: ms from the arrival of message `ref` to the first frame that shows it. stall: ms without a frame, over 100, while
    # something had to move. late_frames: frames over 33 ms in this turn. memory_mb: the whole stage, once a turn.
    "measure": {"name": (one_of(*MEASURES), True), "value": (number(0, 10 ** 9), True), "ref": (ID, False), "about": (text(80), False)},
    "pace": {"value": (number(0.5, 2.0), True)},                             # the pen
    "setting": {"key": (one_of("voice"), True), "value": (number(0.7, 1.2), True)},    # the speed of the voice
    "error": {"about": (text(80), True), "message": (text(300), True)},
    "sync": {},
}


@dataclass(frozen=True)
class Message:
    t: str
    fields: dict
    turn: int = 0
    seq: int = 0
    dropped: tuple[str, ...] = ()


def _object(value: Any) -> dict:
    if not isinstance(value, dict):
        raise Bad("object")
    return value


def check(table: dict[str, Fields], t: str, fields: dict) -> tuple[dict, list[str]]:
    """The clean fields and the names of what was dropped. Raises Bad when a required field is unusable."""
    if t not in table:
        raise Bad(f"unknown message {str(t)[:40]}")
    clean, dropped = {}, [str(k)[:40] for k in fields if k not in table[t]]
    for key, (rule, required) in table[t].items():
        if key not in fields:
            if required:
                raise Bad(f"{t}: {key} is missing")
            continue
        try:
            if rule is _set or rule is _body:
                clean[key], lost = scene_values(fields[key]) if rule is _set else check(RESULT_BODIES, clean["kind"], _object(fields[key]))
                dropped += lost
            else:
                clean[key] = rule(fields[key])
        except Bad as problem:
            if required:
                raise Bad(f"{t}: {key} ({problem})") from None
            dropped.append(key)
    return clean, dropped


def pack(t: str, turn: int, seq: int, fields: dict) -> str:
    return json.dumps({"v": VERSION, "turn": turn, "seq": seq, "t": t, **fields}, ensure_ascii=False,
                      separators=(",", ":"))


def unpack(raw: str | bytes, table: dict[str, Fields] = STAGE_TO_CORE) -> Message:
    """One incoming message, checked. Raises Bad."""
    if len(raw) > MAX_BYTES:
        raise Bad("too long")
    try:
        data = json.loads(raw)
    except ValueError:
        raise Bad("not JSON") from None
    if not isinstance(data, dict) or data.pop("v", None) != VERSION:
        raise Bad("version")
    whole = number(0, 2 ** 53, whole=True)
    try:
        t, turn, seq = data.pop("t"), whole(data.pop("turn")), whole(data.pop("seq"))
    except KeyError as missing:
        raise Bad(f"{missing.args[0]} is missing") from None
    clean, dropped = check(table, t, data)
    return Message(t, clean, turn, seq, tuple(dropped))


__all__ = ["Bad", "CAN", "CORE_TO_STAGE", "KINDS", "LOOKS", "LOOK_KEYS", "MAX_BYTES", "MEASURES", "MOODS", "Message", "ORIGINS", "PLACES", "REASONS",
           "RESULT_BODIES", "RESULT_BYTES", "FEELINGS", "SERVICES", "SHARED", "STAGE_TO_CORE", "STATES", "TOOL_STATES", "VERSION", "check", "pack",
           "plain_text", "scene_values", "unpack"]

"""The messages between the core and the stage, version 1. Small JSON, checked in both directions.

    {"v":1, "turn":12, "seq":340, "t":"<name>", ...}

Unknown keys are dropped, numbers are clamped, text is made plain. No code, HTML or file path travels.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from typing import Any, Callable, Optional

VERSION = 1
STATES = ("idle", "listening", "thinking", "speaking")
KINDS = ("circle", "underline", "arrow", "point")
TOOL_STATES = ("started", "finished", "failed")
SERVICES = ("mic", "voice", "model", "search", "docker", "documents")
# The last word of a failed tool's `detail`. `HTTP 403` and the like stand beside these.
REASONS = ("not running", "missing", "refused", "timeout", "too_big", "unsupported", "no_text", "no_credit", "failed")
STYLES = ("ink", "plan", "real", "xray")
LOOKS = ("ink", "line", "real", "xray", "off")      # what one part can wear
MAX_PARTS = 64
MAX_BYTES = 64 * 1024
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


ID = number(0, 10 ** 9, whole=True)
MS = number(0, 3_600_000, whole=True)
STAMP = number(0, 2 ** 53, whole=True)          # milliseconds since 1970
Fields = dict[str, tuple[Check, bool]]          # field -> (check, required)

CORE_TO_STAGE: dict[str, Fields] = {
    "turn.start": {}, "turn.cancel": {},
    "state": {"value": (one_of(*STATES), True), "level": (number(0, 1), False)},     # level: how loud he is
    "heard": {"text": (text(2000), True)},
    "say": {"id": (ID, True), "text": (text(1000), True), "at_ms": (MS, True), "dur_ms": (MS, True)},
    "mark": {"id": (ID, True), "kind": (one_of(*KINDS), True), "box": (box, True), "note": (text(60), False),
             "say": (ID, False)},
    "mark.clear": {"ids": (list_of(ID, 64), False), "all": (flag, False)},
    "tool": {"id": (ID, True), "name": (text(40), True), "state": (one_of(*TOOL_STATES), True),
             "detail": (text(80), False), "ms": (MS, False)},
    "scene.open": {"scene": (name, True), "set": (_set, False)},
    "scene.set": {"scene": (name, True), "set": (_set, True)},
    "undo": {}, "redo": {}, "scene.close": {}, "sync": {},
    "health": {"service": (one_of(*SERVICES), True), "ok": (flag, True), "checked_ms": (STAMP, True),
               "hint": (text(120), True)},
}
STAGE_TO_CORE: dict[str, Fields] = {
    "hello": {"scenes": (list_of(_scene_line, 40), True)},
    "scene.state": {"scene": (name, True), "state": (_set, True), "keys": (list_of(name, 60), False),
                    "facts": (list_of(text(160), 20), False), "selected": (simple, False),
                    "pointing": (simple, False), "dropped": (list_of(text(80), 40), False)},
    "scene.set": {"scene": (name, True), "set": (_set, True)},
    "scene.close": {"scene": (name, True)},                                  # he closed it, or it broke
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
            if rule is _set:
                clean[key], lost = scene_values(fields[key])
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


__all__ = ["Bad", "CORE_TO_STAGE", "KINDS", "LOOKS", "LOOK_KEYS", "Message", "REASONS", "SERVICES", "SHARED", "STAGE_TO_CORE", "STATES",
           "TOOL_STATES", "VERSION", "check", "pack", "plain_text", "scene_values", "unpack"]

"""Reads the model's text as it arrives: what is spoken, what is drawn, what changes a scene.

A mark is `[[circle e12]]`, `[[underline "text"]]`, `[[arrow e12|note]]` or `[[point 640,360]]`. A number alone is no target:
beside code it was a line, a port or a guess more often than an element.
`[[correct "pritn" 263,161|print]]` strikes a word out and writes the right one over it.
A new look of the open scene is `[[set {...}]]`; the other changes of a scene go through the tool `scene`.
What stands between ``` fences is shown as a sheet.
A mark or a sheet is never spoken. A broken mark is ignored.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Optional, Union

MARK_KINDS = ("circle", "underline", "arrow", "point", "correct")
FENCE = "```"
SCENE_OPS = ("open", "set", "undo", "redo", "close")        # none of these words is ever spoken
MAX_NOTE_WORDS = 4
_LIMIT = 600          # an unclosed mark never holds back more text than this
_QUOTES = "\"“”«»'‘’„"
_VERB = re.compile(r"\s*([A-Za-z]+)")
_XY = re.compile(r"^\(?\s*(\d+(?:\.\d+)?)\s*,\s*(\d+(?:\.\d+)?)(?:\s*,\s*(\d+(?:\.\d+)?)\s*,\s*(\d+(?:\.\d+)?))?\s*\)?$")


@dataclass(frozen=True)
class Say:
    text: str


@dataclass(frozen=True)
class Mark:
    kind: str
    element: Optional[int] = None
    text: str = ""
    xy: Optional[tuple[float, ...]] = None    # x,y or x1,y1,x2,y2 in the sent picture
    note: str = ""


@dataclass(frozen=True)
class Look:
    values: dict


@dataclass(frozen=True)
class Fence:
    """Code, a table or an output that the model wrote itself."""
    language: str
    text: str


Piece = Union[Say, Mark, Look, Fence]


def _target(text: str) -> Optional[dict]:
    text = text.strip()
    element = re.match(r"[eE](\d+)\s*(?:$|[\"“«])", text)
    if element:
        return {"element": int(element[1])}
    box = _XY.match(text)
    if box:
        return {"xy": tuple(float(v) for v in box.groups() if v is not None)}
    if text and text[0] in _QUOTES:
        end = max(text.rfind(q) for q in _QUOTES)
        if end <= 0:
            return None
        inner, rest = text[1:end].strip(), text[end + 1:].strip()
        if not inner:
            return None
        near = _XY.match(rest) if rest else None
        return {"text": inner, "xy": tuple(float(v) for v in near.groups() if v is not None) if near else None}
    return None


def parse_mark(body: str) -> Optional[Union[Mark, Look]]:
    """One mark without its brackets, or None when it is broken."""
    verb = _VERB.match(body)
    if not verb:
        return None
    name, rest = verb[1].lower(), body[verb.end():].strip()
    if name in MARK_KINDS:
        note = ""
        # The note follows the last bar that is outside the quotes.
        bar = rest.rfind("|")
        if bar >= 0 and bar > max((rest.rfind(q) for q in _QUOTES if q in rest[:bar]), default=-1):
            note, rest = " ".join(rest[bar + 1:].strip().strip(_QUOTES).split()[:MAX_NOTE_WORDS]), rest[:bar]
        target = _target(rest)
        return Mark(name, note=note, **target) if target else None
    if name == "set":
        try:
            values = json.loads(rest)
        except ValueError:
            return None
        return Look(values) if isinstance(values, dict) and values else None
    return None


class MarkReader:
    """Feed it text deltas; it returns pieces in order and holds back only an unfinished bracket."""

    def __init__(self) -> None:
        self._held = ""

    def feed(self, delta: str) -> list[Piece]:
        self._held += delta
        return self._take(final=False)

    def finish(self) -> list[Piece]:
        return self._take(final=True)

    def _take(self, *, final: bool) -> list[Piece]:
        out: list[Piece] = []

        def say(text: str) -> None:
            if text:
                out.append(Say(text))

        while self._held:
            fence, start = self._held.find(FENCE), self._held.find("[")
            if fence >= 0 and not 0 <= start < fence:
                say(self._held[:fence])
                self._held = self._held[fence:]
                sheet, size = self._fence(self._held, final)
                if not size:
                    break
                out += [sheet] if sheet else []
                self._held = self._held[size:]
                continue
            if start < 0 and not final and (ticks := len(self._held) - len(self._held.rstrip("`"))):
                say(self._held[:-ticks])                       # the next character may make it a fence
                self._held = self._held[-ticks:]
                break
            if start < 0:
                say(self._held)
                self._held = ""
                break
            say(self._held[:start])
            self._held = self._held[start:]
            if self._held == "[" and not final:
                break
            if self._held.startswith("[["):
                end = self._close(self._held)
                if end < 0:
                    if not final and len(self._held) < _LIMIT and "\n" not in self._held:
                        break
                    plain = self._held.find("]]", 2)       # brackets that never balance, as in {bad]]
                    self._held = self._held[plain + 2 if plain >= 0 else self._broken_end(self._held):]
                    continue
                piece = parse_mark(self._held[2:end])
                if piece:
                    out.append(piece)
                self._held = self._held[end + 2:]
                continue
            # One bracket: `[cut]` or `[circle 12]` is not speech either; anything else is.
            end = self._held.find("]")
            if end < 0 and not final and len(self._held) < 60 and "\n" not in self._held:
                break
            verb = _VERB.match(self._held[1:end if end > 0 else 1])
            known = verb and verb[1].lower() in (*MARK_KINDS, *SCENE_OPS, "cut")
            self._held = self._held[end + 1:] if known and end > 0 else self._held[1:]
        return out

    @staticmethod
    def _fence(text: str, final: bool) -> tuple[Optional[Fence], int]:
        """The sheet at the start of `text` and its length, 0 while it is not complete. One that never ends is shown as far as it came."""
        whole = re.match(r"```([^\n`]*)\n(.*?)\n?```", text, re.S) or re.match(r"```()([^\n`]+)```", text)
        if whole is None and not final:
            return None, 0
        whole = whole or re.match(r"```([^\n`]*)\n?(.*)", text, re.S)
        return Fence(whole[1].strip(), whole[2]) if whole[2].strip() else None, whole.end()

    @staticmethod
    def _close(text: str) -> int:
        """Where `]]` closes the mark; brackets inside a quoted target or JSON do not count."""
        quote, depth, i = "", 0, 2
        while i < len(text) - 1:
            c = text[i]
            if quote:
                if c == "\\":
                    i += 1
                elif c == quote:
                    quote = ""
            elif c == '"':
                quote = '"'
            elif not depth and text.startswith("]]", i):
                return i
            elif c in "[{":
                depth += 1
            elif c in "]}":
                depth = max(0, depth - 1)
            i += 1
        # An odd quote must not swallow the rest: fall back to the first plain close.
        return text.find("]]", 2) if quote else -1

    @staticmethod
    def _broken_end(text: str) -> int:
        """How much of an unclosed mark to drop, so the words after it are still spoken."""
        found = re.match(r"\[\[\s*[A-Za-z]*\s*(?:[eE]?\d+(?:,\d+)*|\"[^\"\n]*\")?(?:\|[^\s\]]*)?\]?", text)
        return max(2, found.end() if found else 2)


__all__ = ["Fence", "Look", "MARK_KINDS", "Mark", "MarkReader", "Piece", "SCENE_OPS", "Say", "parse_mark"]

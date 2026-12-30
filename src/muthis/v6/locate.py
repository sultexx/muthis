"""The model says what, this finds where: a mark's target becomes a box in physical pixels."""

from __future__ import annotations

import re
import unicodedata
from typing import Optional, Sequence

from . import prompt
from .elements import Box, Element
from .marks import Mark
from .ocr import Line

RAW_HALF = 22          # half the side of the box drawn around a raw coordinate
# On code the model's point is on the right line (5 pixels off at P95) and loose along it (242), 30 Dec 2026. So its line
# decides, and a match on another line is another word: often the recogniser did not read the right one.
SAME_LINE = 4          # in the sent picture
ALONG_LINE = 60

_ARABIC = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ة": "ه", "ؤ": "و", "ئ": "ي", "ـ": None})
_EASTERN = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
# Letters that small screen text makes the recogniser mix up.
_ALIKE = str.maketrans({"0": "o", "1": "l", "i": "l", "|": "l", "5": "s", "8": "b", "2": "z", "9": "g", "q": "g"})


def plain(text: str) -> str:
    """Letters and digits only, one case, one form for the Arabic variants."""
    text = unicodedata.normalize("NFKD", text).translate(_ARABIC).translate(_EASTERN).casefold()
    return "".join(c for c in unicodedata.normalize("NFKC", text) if c.isalnum())


def _index(line: Line, *, alike: bool) -> tuple[str, list[tuple[int, float, float]]]:
    """The line without spaces, and for every character its word and its span inside that word."""
    text, spans = "", []
    for w, word in enumerate(line.words):
        rtl = any("\u0600" <= c <= "\u06ff" for c in word.text)
        size = max(1, len(word.text))
        for i, char in enumerate(word.text):
            for c in plain(char):
                text += c.translate(_ALIKE) if alike else c
                a, b = i / size, (i + 1) / size
                spans.append((w, 1 - b, 1 - a) if rtl else (w, a, b))
    return text, spans


def _box(line: Line, spans: Sequence[tuple[int, float, float]]) -> Box:
    parts = []
    for w in dict.fromkeys(s[0] for s in spans):
        x1, y1, x2, y2 = line.words[w].box
        inside = [s for s in spans if s[0] == w]
        parts.append((x1 + min(s[1] for s in inside) * (x2 - x1), y1,
                      x1 + max(s[2] for s in inside) * (x2 - x1), y2))
    return (round(min(p[0] for p in parts)), min(p[1] for p in parts),
            round(max(p[2] for p in parts)), max(p[3] for p in parts))


def _distance(a: str, b: str, limit: int) -> int:
    """Edit distance, given up as soon as it passes the limit."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    row = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        previous, row[0] = row[0], i
        for j, cb in enumerate(b, 1):
            previous, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, previous + (ca != cb))
        if min(row) > limit:
            return limit + 1
    return row[-1]


def find_text(wanted: str, lines: Sequence[Line]) -> list[Box]:
    """Every place the text appears: whole words first, then inside words, then one misread letter in six."""
    needle = plain(wanted)
    if not needle:
        return []
    return _exact(wanted, lines) or _almost(needle, lines) or _part(wanted, lines)


def _exact(wanted: str, lines: Sequence[Line]) -> list[Box]:
    needle = plain(wanted)
    for alike in (False, True):
        target = needle.translate(_ALIKE) if alike else needle
        whole, inside = [], []
        for line in lines:
            text, spans = _index(line, alike=alike)
            at = text.find(target)
            while at >= 0:
                end = at + len(target)
                starts = at == 0 or spans[at - 1][0] != spans[at][0] or _edge(line, spans[at], -1)
                ends = end == len(text) or spans[end][0] != spans[end - 1][0] or _edge(line, spans[end - 1], 1)
                (whole if starts and ends else inside).append(_box(line, spans[at:end]))
                at = text.find(target, at + 1)
        if whole or (inside and len(needle) > 2):
            return _unique(whole or inside)
    return []


def _part(wanted: str, lines: Sequence[Line]) -> list[Box]:
    """The recogniser sometimes drops a word: accept the longest run of words that is most of the text."""
    words = wanted.split()
    for size in range(len(words) - 1, 0, -1):
        for at in range(len(words) - size + 1):
            piece = " ".join(words[at:at + size])
            if len(plain(piece)) >= max(4, 0.5 * len(plain(wanted))):
                found = _exact(piece, lines)
                if found:
                    return found
    return []


def _almost(needle: str, lines: Sequence[Line]) -> list[Box]:
    allowed = len(needle) // 6 if len(needle) >= 6 else 0
    if not allowed:
        return []
    target, best, found = needle.translate(_ALIKE), allowed + 1, []
    for line in lines:
        text, spans = _index(line, alike=True)
        for size in range(max(1, len(target) - allowed), len(target) + allowed + 1):
            for at in range(0, len(text) - size + 1):
                if at and spans[at - 1][0] == spans[at][0]:
                    continue                      # start at a word
                cost = _distance(target, text[at:at + size], allowed)
                if cost < best:
                    best, found = cost, []
                if cost == best <= allowed:
                    found.append(_box(line, spans[at:at + size]))
    return _unique(found)


def _edge(line: Line, span: tuple[int, float, float], side: int) -> bool:
    """True when the neighbour inside the same token is punctuation, as in `pritn("area")`."""
    word = line.words[span[0]].text
    rtl = any("\u0600" <= c <= "\u06ff" for c in word)
    place = round((1 - span[2] if rtl else span[1]) * len(word)) + side
    return not (0 <= place < len(word)) or not word[place].isalnum()


def _unique(boxes: list[Box]) -> list[Box]:
    """Two recognisers may report the same text; keep one box per place."""
    out: list[Box] = []
    for box in boxes:
        cx, cy = centre(box)
        if not any(o[0] - 6 <= cx <= o[2] + 6 and o[1] - 6 <= cy <= o[3] + 6 for o in out):
            out.append(box)
    return out


def centre(box: Box) -> tuple[float, float]:
    return (box[0] + box[2]) / 2, (box[1] + box[3]) / 2


def _line_at(point: tuple[float, float], lines: Sequence[Line], scale: tuple[float, float]) -> Optional[Box]:
    """The most complete reading of the line at a point: the whole statement, when its word was not read."""
    boxes = [b for b in (line.box for line in lines) if b[1] <= point[1] <= b[3]
             and b[0] - ALONG_LINE * scale[0] <= point[0] <= b[2] + ALONG_LINE * scale[0]]
    return max(boxes, key=lambda b: b[2] - b[0], default=None)


def _nearest(boxes: Sequence[Box], point: Optional[tuple[float, float]]) -> Box:
    if point is None or len(boxes) == 1:
        return boxes[0]
    return min(boxes, key=lambda b: (centre(b)[0] - point[0]) ** 2 + (centre(b)[1] - point[1]) ** 2)


def locate(mark: Mark, *, elements: Sequence[Element], lines: Sequence[Line], scale: tuple[float, float],
           screen: tuple[int, int], mouse: Optional[tuple[int, int]]) -> Optional[Box]:
    """The box for one mark, or None. Order: element number, quoted text, raw coordinates."""
    raw: Optional[Box] = None
    if mark.xy:
        xs, ys = [x * scale[0] for x in mark.xy[::2]], [y * scale[1] for y in mark.xy[1::2]]
        if len(xs) == 2:
            raw = (round(min(xs)), round(min(ys)), round(max(xs)), round(max(ys)))
        elif 0 <= xs[0] <= screen[0] and 0 <= ys[0] <= screen[1]:
            raw = (round(xs[0]) - RAW_HALF, round(ys[0]) - RAW_HALF, round(xs[0]) + RAW_HALF, round(ys[0]) + RAW_HALF)
    if mark.element is not None:
        return elements[mark.element - 1].box if 1 <= mark.element <= len(elements) else None
    if mark.text:
        near = centre(raw) if raw else mouse
        boxes = find_text(mark.text, lines)
        if not boxes:
            wanted = plain(mark.text)
            boxes = [e.box for e in elements if wanted and plain(e.name) == wanted] or \
                    [e.box for e in elements if len(wanted) > 2 and wanted in plain(e.name)]
        if boxes and raw:
            reach = SAME_LINE * scale[1]
            boxes = [b for b in boxes if b[1] - reach <= near[1] <= b[3] + reach]
        if boxes:
            return _nearest(boxes, near)
        if raw:
            return _line_at(near, lines, scale) or raw
    return raw


def pointer_line(sent: Optional[tuple[int, int]], element: Optional[str], text: Optional[str]) -> str:
    """The POINTER line for the model: where the mouse is and what is under it."""
    if sent is None:
        return ""
    line = prompt.POINTER.format(*sent)
    if element:
        line += prompt.POINTER_ON.format(element)
    if text:
        line += prompt.POINTER_TEXT.format(re.sub(r"\s+", " ", text)[:120])
    return line


__all__ = ["centre", "find_text", "locate", "plain", "pointer_line"]

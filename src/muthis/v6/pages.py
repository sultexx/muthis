"""The place in a PDF that a passage comes from, as a picture with a box around it. Reads his file, never changes it."""

from __future__ import annotations

import io
import re
import threading
from pathlib import Path
from typing import Iterable, Optional

from .moves import plain

WIDTH = 1200                      # of the picture, in pixels
MOST_HEIGHT = 1400
MARGIN = 60                       # above and below the passage
WORDS = 6                         # at the start and at the end of a passage are searched
PIECE = 5                         # words that are looked for together on his screen
_one = threading.Lock()           # PDFium works in one thread at a time


def is_on_screen(passage: str, seen: Iterable[str]) -> bool:
    """Most of the passage is in the text of the screen: he has it in front of him."""
    page, words = " ".join(plain(" ".join(seen))), plain(passage)
    pieces = [" ".join(words[i:i + PIECE]) for i in range(0, max(1, len(words) - PIECE + 1), PIECE)]
    return bool(words) and sum(piece in page for piece in pieces) >= max(1, len(pieces) / 2)


def region(path: Path, number: int, passage: str) -> Optional[tuple[bytes, list[int]]]:
    """A PNG of the part of page `number` that holds the passage, and the passage inside it. None when its words are not found there."""
    import pypdfium2 as pdfium
    with _one:
        document = pdfium.PdfDocument(path)
        try:
            page = document[number - 1]
            place = _place(page.get_textpage(), passage)
            if place is None:
                return None
            left, bottom, right, top = place
            width, height = page.get_size()
            scale = WIDTH / width
            above = max(0.0, height - top - MARGIN / scale)
            below = max(0.0, bottom - MARGIN / scale, height - above - MOST_HEIGHT / scale)
            picture = page.render(scale=scale, crop=(0, below, 0, above)).to_pil()
            out = io.BytesIO()
            picture.convert("RGB").save(out, "PNG")
            box = [max(0.0, left * scale - 8), max(0.0, (height - above - top) * scale - 8),
                   min(picture.width, right * scale + 8), min(picture.height, (height - above - bottom) * scale + 8)]
            return out.getvalue(), [round(v) for v in box]
        finally:
            document.close()


def _place(text, passage: str) -> Optional[tuple[float, float, float, float]]:
    """The box around the passage, in points from the lower left corner."""
    words = re.findall(r"\S+", passage)
    first = _find(text, words[:WORDS]) or _find(text, words[:3])
    if first is None:
        return None
    last = _find(text, words[-WORDS:], first[0]) or first
    boxes = [text.get_rect(i) for i in range(text.count_rects(first[0], max(first[1], last[0] + last[1] - first[0])))]
    return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)) if boxes else None


def _find(text, words: list[str], start: int = 0) -> Optional[tuple[int, int]]:
    return text.search(" ".join(words), index=start).get_next() if words else None


__all__ = ["is_on_screen", "region"]

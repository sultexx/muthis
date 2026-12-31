"""Windows built-in text recognition on the captured frame. Everything stays in memory."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Optional

from .elements import Box

logger = logging.getLogger("muthis.v6.ocr")

# The recogniser drops a different word at every size, so the fast English pass runs at three
# (30 race screens, 27 Dec 2026: 24 targets found at 1.0, 27 at 1.5, 29 with the passes together).
LATIN = ("en-US", (1.0, 1.5, 2.0))
ARABIC = ("ar-SA", (1.5,))


@dataclass(frozen=True)
class Word:
    text: str
    box: Box            # physical pixels


@dataclass(frozen=True)
class Line:
    words: tuple[Word, ...]
    language: str = ""

    @property
    def text(self) -> str:
        return " ".join(w.text for w in self.words)

    @property
    def box(self) -> Box:
        return (min(w.box[0] for w in self.words), min(w.box[1] for w in self.words),
                max(w.box[2] for w in self.words), max(w.box[3] for w in self.words))


def is_arabic(text: str) -> bool:
    return any("\u0600" <= c <= "\u06ff" for c in text)


def reading_order(words: list[Word]) -> list[Word]:
    """Windows returns the words of an Arabic line from left to right; read them from the right,
    but keep a run of Latin words or numbers in its own order."""
    if not any(is_arabic(w.text) for w in words):
        return words
    out: list[Word] = []
    latin: list[Word] = []
    for word in sorted(words, key=lambda w: -w.box[2]):
        if is_arabic(word.text):
            out += reversed(latin)
            latin = []
            out.append(word)
        else:
            latin.append(word)
    return out + latin[::-1]


def _bitmap(image, scale: float):
    from PIL import Image
    from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
    from winrt.windows.storage.streams import DataWriter
    grey = image.convert("L")
    if scale != 1:
        grey = grey.resize((round(grey.width * scale), round(grey.height * scale)), Image.BILINEAR)
    writer = DataWriter()
    writer.write_bytes(grey.tobytes())
    return SoftwareBitmap.create_copy_from_buffer(writer.detach_buffer(), BitmapPixelFormat.GRAY8,
                                                  grey.width, grey.height)


async def _read(bitmap, tag: str, scale: float) -> list[Line]:
    from winrt.windows.globalization import Language
    from winrt.windows.media.ocr import OcrEngine
    engine = OcrEngine.try_create_from_language(Language(tag))
    if engine is None:
        return []
    try:
        result = await engine.recognize_async(bitmap)
    finally:
        bitmap.close()                  # else Windows keeps a part of every picture: 0.5 MB for each question of a half hour
    lines = []
    for line in result.lines:
        words = []
        for word in line.words:
            r = word.bounding_rect
            x, y = r.x / scale, r.y / scale
            words.append(Word(word.text, (round(x), round(y), round(x + r.width / scale), round(y + r.height / scale))))
        if words:
            lines.append(Line(tuple(reading_order(words)), tag))
    return lines + joined(lines)


def joined(lines: list[Line]) -> list[Line]:
    """The recogniser cuts a line of code at its wide gaps: `start`, `= SPEED_4`, `+ SPED_9`. The whole line as one more.
    A number in front is the line number of the editor."""
    out: list[Line] = []
    run: list[Line] = []
    middle = lambda line: (line.box[1] + line.box[3]) / 2                                    # noqa: E731
    pieces = sorted((ln for ln in lines if not is_arabic(ln.text)), key=lambda ln: (round(middle(ln) / 6), ln.box[0]))
    for piece in [*pieces, None]:
        if run and piece is not None:
            before, height = run[-1].box, run[-1].box[3] - run[-1].box[1]
            if abs(middle(run[-1]) - middle(piece)) <= 0.4 * height and -2 <= piece.box[0] - before[2] <= 2 * height:
                run.append(piece)
                continue
        if len(run) > 1:
            out.append(Line(tuple(w for part in run for w in part.words), run[0].language))
        run = [piece] if piece is not None and not piece.text.isdigit() else []
    return out


class Page:
    """The text of one frame. English is ready first; Arabic takes longer and is waited for only when needed."""

    def __init__(self, latin: "asyncio.Task[list[Line]]", arabic: "asyncio.Task[list[Line]]") -> None:
        self._latin, self._arabic = latin, arabic

    @classmethod
    def read(cls, image, after: float = 0.0) -> "Page":
        """`after`: so many seconds from now, for a picture that may be replaced before. Reading takes all four fast cores."""
        return cls(*(asyncio.ensure_future(cls._passes(image, *language, after)) for language in (LATIN, ARABIC)))

    @staticmethod
    async def _passes(image, tag: str, scales: tuple[float, ...], after: float = 0.0) -> list[Line]:
        await asyncio.sleep(after)

        async def one(scale: float) -> list[Line]:
            return await _read(await asyncio.to_thread(_bitmap, image, scale), tag, scale)
        try:
            return [line for part in await asyncio.gather(*(one(s) for s in scales)) for line in part]
        except Exception as error:  # noqa: BLE001 - a missing language pack must not cost the turn
            logger.warning("[ocr] %s unavailable (%s)", tag, type(error).__name__)
            return []

    async def lines(self, wanted: str = "") -> list[Line]:
        """All lines, or only the English pass when the wanted text has no Arabic in it."""
        latin = await asyncio.shield(self._latin)
        if wanted and not is_arabic(wanted):
            return latin
        return latin + await asyncio.shield(self._arabic)

    def ready(self) -> list[Line]:
        """What is finished now, without waiting."""
        return [line for task in (self._latin, self._arabic) if task.done() and not task.cancelled()
                for line in task.result()]

    def cancel(self) -> None:
        self._latin.cancel()
        self._arabic.cancel()


def line_under(point: Optional[tuple[int, int]], lines: list[Line]) -> Optional[Line]:
    """The line of text the mouse is on."""
    if point is None:
        return None
    x, y = point
    hits = [ln for ln in lines if ln.box[0] - 4 <= x <= ln.box[2] + 4 and ln.box[1] - 4 <= y <= ln.box[3] + 4]
    arabic = [ln for ln in hits if ln.language.startswith("ar") and is_arabic(ln.text)]
    latin = [ln for ln in hits if not ln.language.startswith("ar")]
    return (arabic or latin or hits or [None])[0]


__all__ = ["Line", "Page", "Word", "is_arabic", "joined", "line_under", "reading_order"]

"""One frame: the picture that is sent, what is on it, and what is under the mouse."""

from __future__ import annotations

import asyncio
import io
import logging
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from pathlib import PureWindowsPath
from typing import Any, Callable, Optional

from ..vision.image import DownscaledImage
from .elements import Element, ElementReader, Snapshot, under
from .front_file import names_in_title
from .locate import centre, locate, pointer_line
from . import flight, prompt
from .marks import Mark
from .ocr import Page, line_under

logger = logging.getLogger("muthis.v6.screen")

SENT_WIDTH = 1280
JPEG_QUALITY = 90
BIG_TEXT = 0.15               # of the screen
WATCH_EVERY_S = 0.4
RESTS_S = 0.6                  # the text of a new picture is read when no newer one came for so long
CHANGED_SHARE = 0.02          # of a 96 x 54 thumbnail


@dataclass
class Frame:
    image: DownscaledImage                      # what the model receives
    screen: tuple[int, int]                     # physical pixels
    snapshot: Snapshot
    page: Optional[Page]
    thumbnail: bytes = b""
    media: str = "image/jpeg"
    taken: float = field(default_factory=time.monotonic)

    def to_sent(self, point: Optional[tuple[int, int]]) -> Optional[tuple[int, int]]:
        if point is None or not (0 <= point[0] < self.screen[0] and 0 <= point[1] < self.screen[1]):
            return None
        return round(point[0] / self.image.scale_x), round(point[1] / self.image.scale_y)

    def elements_text(self) -> str:
        head = prompt.ELEMENTS_HEAD.format(self.image.sent_width, self.image.sent_height, self.snapshot.window)
        names = Counter(e.name for e in self.snapshot.elements)
        lines = [f"{self._number(i, e)}{e.kind} \"{e.name}\"" + (self._place(e.box) if names[e.name] > 1 else "")
                 for i, e in enumerate(self.snapshot.elements, 1)]
        files = names_in_title(self.snapshot.window)[:1]
        note = [prompt.FRONT_FILE.format(PureWindowsPath(files[0]).name)] if files else []
        return "\n".join([*note, head, *(lines or [prompt.NO_ELEMENTS])])

    def _number(self, i: int, element: Element) -> str:
        """A text as big as a terminal is there to be read. As a target it only draws a ring around a quarter of the screen."""
        x1, y1, x2, y2 = element.box
        big = element.rank >= 3 and (x2 - x1) * (y2 - y1) > BIG_TEXT * self.screen[0] * self.screen[1]
        return "" if big else f"e{i} "

    def _place(self, box) -> str:
        """Where one of several things with the same name is, in the picture."""
        x, y = centre(box)
        return f" {round(x / self.image.scale_x)},{round(y / self.image.scale_y)}"

    def pointer_text(self, mouse: Optional[tuple[int, int]] = None) -> str:
        """POINTER for the mouse position when the frame was taken, or for a newer one."""
        moved = mouse is not None and mouse != self.snapshot.mouse
        point = mouse if moved else self.snapshot.mouse
        element = under(point, self.snapshot.elements) if moved else self.snapshot.under_mouse
        label = None
        if element:
            number = next((i for i, e in enumerate(self.snapshot.elements, 1) if e == element), None)
            label = f"{self._number(number, element)}{element.kind}" if number else element.kind
            label += f" \"{element.name}\""
        line = line_under(point, self.page.ready()) if self.page else None
        return pointer_line(self.to_sent(point), label, line.text if line else None)

    async def find(self, mark: Mark, mouse: Optional[tuple[int, int]] = None):
        """The box of a mark in physical pixels, or None. Waits for text recognition only when it needs it."""
        lines = await self.page.lines(mark.text) if mark.text and self.page else []
        return await asyncio.to_thread(
            locate, mark, elements=self.snapshot.elements, lines=lines,
            scale=(self.image.scale_x, self.image.scale_y), screen=self.screen, mouse=mouse or self.snapshot.mouse)


@dataclass(frozen=True)
class Grab:
    """A raw screen grab and the small thumbnail that tells whether the screen changed."""
    picture: Any
    thumbnail: bytes


class _Grabber:
    """mss handles belong to one thread, so one worker owns the handle."""

    def __init__(self) -> None:
        self._local = threading.local()

    def __call__(self) -> Grab:
        import mss
        from PIL import Image
        from ..vision.screen_capture import PRIMARY_MONITOR_INDEX, _ensure_process_dpi_awareness
        if not hasattr(self._local, "sct"):
            _ensure_process_dpi_awareness()
            self._local.sct = mss.mss()
        raw = self._local.sct.grab(self._local.sct.monitors[PRIMARY_MONITOR_INDEX])
        return thumb(Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX"))


def thumb(picture) -> Grab:
    from PIL import Image
    return Grab(picture, picture.resize((96, 54), Image.BOX, reducing_gap=1.0).convert("L").tobytes())


def encode(picture, width: int = SENT_WIDTH) -> DownscaledImage:
    from PIL import Image
    w, h = picture.size
    sent = picture if w <= width else picture.resize((width, round(h * width / w)), Image.LANCZOS)
    buffer = io.BytesIO()
    sent.save(buffer, "JPEG", quality=JPEG_QUALITY, subsampling=0)
    return DownscaledImage(buffer.getvalue(), sent.width, sent.height, w / sent.width, h / sent.height)


def changed(before: bytes, after: bytes) -> bool:
    if len(before) != len(after):
        return True
    different = sum(abs(a - b) > 12 for a, b in zip(before, after))
    return different > CHANGED_SHARE * max(1, len(before))


class Eyes:
    """`look()` gives one frame. `watch()` keeps it fresh while F9 is held."""

    def __init__(self, elements: ElementReader, *, grab: Optional[Callable[[], Grab]] = None,
                 width: int = SENT_WIDTH, read_text: bool = True, settle_s: float = 0.0) -> None:
        self._elements, self._grab, self._width, self._read_text = elements, grab or _Grabber(), width, read_text
        self._settle = settle_s          # the overlay needs this long to wipe the last marks
        self._pool = ThreadPoolExecutor(1, thread_name_prefix="muthis-grab")

    async def _snap(self) -> Grab:
        return await asyncio.get_running_loop().run_in_executor(self._pool, self._grab)

    async def look(self, grab: Optional[Grab] = None) -> Optional[Frame]:
        """Never raises: with no picture the turn goes on without one."""
        started, moving = time.perf_counter(), grab is not None
        try:
            if grab is None and self._settle:
                await asyncio.sleep(self._settle)
            snapshot, grab = await asyncio.gather(self._elements.read(), self._ready(grab))
            seen = time.perf_counter()
            page = Page.read(grab.picture, RESTS_S if moving else 0.0) if self._read_text else None
            image = await asyncio.to_thread(encode, grab.picture, self._width)
        except Exception as error:  # noqa: BLE001
            logger.warning("[screen] capture failed (%s)", type(error).__name__)
            return None
        logger.info("[screen] %dx%d sent %d KB, elements %d (%s, %d ms), ready in %d ms", image.sent_width,
                    image.sent_height, len(image.sent_bytes or b"") // 1024, len(snapshot.elements), snapshot.status,
                    snapshot.ms, (time.perf_counter() - started) * 1000)
        flight.note("picture", ms=(time.perf_counter() - started) * 1000, grab_ms=(seen - started) * 1000, encode_ms=(time.perf_counter() - seen) * 1000,
                    tree_ms=snapshot.ms, elements=len(snapshot.elements), tree=snapshot.status, kb=len(image.sent_bytes or b"") // 1024)
        return Frame(image, grab.picture.size, snapshot, page, grab.thumbnail)

    async def _ready(self, grab: Optional[Grab]) -> Grab:
        return grab if grab is not None else await self._snap()

    async def watch(self, frame: Optional[Frame], on_change: Callable[[Frame], Any],
                    every_s: float = WATCH_EVERY_S) -> None:
        """Until cancelled: when the screen really changes, hand over a new frame. A tree that was
        still thin (Chromium builds it after the first question) is asked once more."""
        thin = frame is not None and len(frame.snapshot.elements) < 8
        while True:
            await asyncio.sleep(every_s)
            try:
                grab = await self._snap()
            except Exception:  # noqa: BLE001
                continue
            if frame is not None and not changed(frame.thumbnail, grab.thumbnail) and not thin:
                continue
            fresh = await self.look(grab)
            if fresh is None:
                continue
            same = frame is not None and not changed(frame.thumbnail, fresh.thumbnail)
            better = not same or len(fresh.snapshot.elements) > len(frame.snapshot.elements)
            thin = False
            old = fresh if same else frame
            if old is not None and old.page is not None:
                old.page.cancel()                             # a film must not pile up pages that nobody will read
            if better:
                frame = replace(fresh, page=frame.page) if same else fresh
                on_change(frame)

    def close(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)
        self._elements.close()


__all__ = ["Eyes", "Frame", "Grab", "SENT_WIDTH", "changed", "encode", "thumb"]

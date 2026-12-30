"""SCREEN ELEMENTS and the thing under the mouse, from Windows UI Automation.

One cached request over the front window, in one worker thread, with a hard time limit.
A slow or empty tree gives an empty list and never delays the turn.
"""

from __future__ import annotations

import asyncio
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Callable, Optional

logger = logging.getLogger("muthis.v6.elements")

LIMIT_S = 0.25
MAX_LINES = 80
MAX_NAME = 60
Box = tuple[int, int, int, int]

# UI Automation control type -> (short word for the model, rank; lower is kept first)
KINDS = {
    50000: ("button", 0), 50002: ("checkbox", 0), 50003: ("combobox", 0), 50004: ("field", 0),
    50005: ("link", 1), 50007: ("item", 1), 50011: ("menu item", 0), 50013: ("radio", 0),
    50015: ("slider", 0), 50016: ("spinner", 0), 50019: ("tab", 0), 50024: ("tree item", 1),
    50031: ("split button", 0), 50029: ("row", 1), 50035: ("header", 2), 50006: ("image", 3),
    50020: ("text", 3), 50030: ("document", 4),
}


@dataclass(frozen=True)
class Element:
    kind: str
    name: str
    box: Box                       # physical pixels
    rank: int = 0


@dataclass(frozen=True)
class Snapshot:
    """What the front window exposed. `elements` is already numbered by position: line 1 is index 0."""
    window: str = ""
    elements: tuple[Element, ...] = ()
    under_mouse: Optional[Element] = None
    mouse: Optional[tuple[int, int]] = None
    ms: float = 0.0
    total: int = 0                 # visible named elements before the 80-line limit
    status: str = "ok"             # ok, empty, late, busy, failed
    process: int = 0


@dataclass(frozen=True)
class RawTree:
    window: str
    elements: list[Element] = field(default_factory=list)
    under_mouse: Optional[Element] = None
    process: int = 0


def mouse_position() -> Optional[tuple[int, int]]:
    import ctypes
    from ctypes import wintypes
    point = wintypes.POINT()
    return (point.x, point.y) if ctypes.windll.user32.GetCursorPos(ctypes.byref(point)) else None


def choose(elements: list[Element], screen: tuple[int, int], limit: int = MAX_LINES) -> tuple[list[Element], int]:
    """Visible, named and different; controls before plain text; then in reading order."""
    width, height = screen
    seen: set[tuple[str, Box]] = set()
    kept: list[Element] = []
    for element in elements:
        name = " ".join(element.name.split())
        x1, y1, x2, y2 = element.box
        x1, y1, x2, y2 = max(0, x1), max(0, y1), min(width, x2), min(height, y2)
        if not name or x2 - x1 < 4 or y2 - y1 < 4 or (x2 - x1) * (y2 - y1) > 0.6 * width * height:
            continue
        key = (name.casefold(), (x1 // 6, y1 // 6, x2 // 6, y2 // 6))
        if key in seen:
            continue
        seen.add(key)
        kept.append(Element(element.kind, name if len(name) <= MAX_NAME else name[:MAX_NAME - 1] + "…",
                            (x1, y1, x2, y2), element.rank))
    # A text line that only repeats the control around it adds nothing.
    names = {(e.name.casefold()) for e in kept if e.rank < 3}
    kept = [e for e in kept if e.rank < 3 or e.name.casefold() not in names]
    total = len(kept)
    kept = sorted(kept, key=lambda e: e.rank)[:limit]
    return sorted(kept, key=lambda e: (e.box[1] // 12, e.box[0])), total


def under(point: Optional[tuple[int, int]], elements: tuple[Element, ...] | list[Element]) -> Optional[Element]:
    """The smallest listed element that contains the point."""
    if point is None:
        return None
    x, y = point
    hits = [e for e in elements if e.box[0] <= x <= e.box[2] and e.box[1] <= y <= e.box[3]]
    return min(hits, key=lambda e: (e.box[2] - e.box[0]) * (e.box[3] - e.box[1]), default=None)


class _Uia:
    """The COM side. Lives in one worker thread."""

    def __init__(self) -> None:
        import sys

        from ..vision.screen_capture import _ensure_process_dpi_awareness
        _ensure_process_dpi_awareness()          # before the first box is read, or Windows divides them by the zoom
        sys.coinit_flags = 0          # comtypes initialises this thread on import: multithreaded
        import comtypes.client
        self._lib = lib = comtypes.client.GetModule("UIAutomationCore.dll")
        client = comtypes.client.CreateObject(lib.CUIAutomation8, interface=lib.IUIAutomation2)
        client.ConnectionTimeout = client.TransactionTimeout = int(LIMIT_S * 1000)
        self._client = client
        cache = client.CreateCacheRequest()
        for prop in (lib.UIA_NamePropertyId, lib.UIA_ControlTypePropertyId, lib.UIA_BoundingRectanglePropertyId):
            cache.AddProperty(prop)
        cache.AutomationElementMode = lib.AutomationElementMode_None
        self._cache = cache
        point_cache = client.CreateCacheRequest()
        for prop in (lib.UIA_NamePropertyId, lib.UIA_ControlTypePropertyId, lib.UIA_BoundingRectanglePropertyId):
            point_cache.AddProperty(prop)
        self._point_cache = point_cache
        kinds = [client.CreatePropertyCondition(lib.UIA_ControlTypePropertyId, k) for k in KINDS]
        self._condition = client.CreateAndCondition(
            client.CreatePropertyCondition(lib.UIA_IsOffscreenPropertyId, False),
            client.CreateOrConditionFromArray(kinds))

    def _element(self, node) -> Optional[Element]:
        try:
            kind = KINDS.get(node.CachedControlType)
            box = node.CachedBoundingRectangle
            name = node.CachedName or ""
        except Exception:  # noqa: BLE001 - the element went away
            return None
        return Element(kind[0], name, (box.left, box.top, box.right, box.bottom), kind[1]) if kind else None

    def read(self, mouse: Optional[tuple[int, int]], window: Optional[int] = None) -> RawTree:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        user32.GetForegroundWindow.restype = wintypes.HWND
        window = window or user32.GetForegroundWindow()
        if not window:
            return RawTree("")
        title = ctypes.create_unicode_buffer(512)
        user32.GetWindowTextW(wintypes.HWND(window), title, 512)
        process = wintypes.DWORD()
        user32.GetWindowThreadProcessId(wintypes.HWND(window), ctypes.byref(process))
        elements: list[Element] = []
        hovered = None
        try:
            root = self._client.ElementFromHandle(window)
            found = root.FindAllBuildCache(self._lib.TreeScope_Descendants, self._condition, self._cache)
            for i in range(found.Length if found else 0):
                element = self._element(found.GetElement(i))
                if element:
                    elements.append(element)
        except Exception as error:  # noqa: BLE001 - a timeout or a closed window
            logger.info("[elements] tree failed (%s)", type(error).__name__)
        if mouse:
            try:
                hovered = self._element(self._client.ElementFromPointBuildCache(
                    self._lib.tagPOINT(*mouse), self._point_cache))
            except Exception:  # noqa: BLE001
                hovered = None
        return RawTree(title.value, elements, hovered, process.value)


class ElementReader:
    """`await read()` returns within the limit, whatever the front window does."""

    def __init__(self, *, screen: tuple[int, int], limit_s: float = LIMIT_S,
                 backend: Optional[Callable[[Optional[tuple[int, int]]], RawTree]] = None,
                 mouse: Callable[[], Optional[tuple[int, int]]] = mouse_position) -> None:
        self._screen, self._limit, self._mouse = screen, limit_s, mouse
        self._backend, self._uia = backend, None
        self._pool = ThreadPoolExecutor(1, thread_name_prefix="muthis-uia")
        self._busy = threading.Lock()

    def warm(self) -> None:
        """Load COM and make Chromium windows switch their tree on, before the first F9."""
        self._pool.submit(self._work, None)

    def _work(self, mouse: Optional[tuple[int, int]]) -> RawTree:
        with self._busy:
            if self._backend:
                return self._backend(mouse)
            if self._uia is None:
                self._uia = _Uia()
            return self._uia.read(mouse)

    async def read(self) -> Snapshot:
        started, mouse = time.perf_counter(), self._mouse()

        def took() -> float:
            return (time.perf_counter() - started) * 1000

        if self._busy.locked():
            return Snapshot(mouse=mouse, status="busy")
        future = self._pool.submit(self._work, mouse)
        try:
            raw = await asyncio.wait_for(asyncio.wrap_future(future), self._limit)
        except (asyncio.TimeoutError, TimeoutError):
            return Snapshot(mouse=mouse, ms=took(), status="late")
        except Exception as error:  # noqa: BLE001
            logger.warning("[elements] failed (%s)", type(error).__name__)
            return Snapshot(mouse=mouse, ms=took(), status="failed")
        elements, total = choose(raw.elements, self._screen)
        hovered = raw.under_mouse if raw.under_mouse and raw.under_mouse.name.strip() else None
        if hovered and (hovered.box[2] - hovered.box[0]) * (hovered.box[3] - hovered.box[1]) \
                > 0.25 * self._screen[0] * self._screen[1]:
            hovered = None
        return Snapshot(raw.window, tuple(elements), hovered or under(mouse, elements), mouse, took(), total,
                        "ok" if elements else "empty", raw.process)

    def close(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)


__all__ = ["Box", "Element", "ElementReader", "LIMIT_S", "MAX_LINES", "RawTree", "Snapshot", "choose",
           "mouse_position", "under"]

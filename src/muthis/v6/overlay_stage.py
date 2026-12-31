"""The current overlay as a stage inside this process: marks, chips, captions and the state light.

It receives the same messages as a stage on the socket and never thinks: it only turns them into
drawing commands. While a real stage is connected it receives nothing.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any, Callable, Optional

from ..shapes import Shape
from .elements import mouse_position

MARKS_STAY_S = 8.0             # after the answer ended
SHOWN = 3                      # marks at a time, like the stage: a fourth takes the place of the oldest
CHIP_STAYS_S = 2.5
VERBS = {"search": "يبحث", "open_page": "يفتح الصفحة", "run_code": "يشغّل الكود", "read_file": "يقرأ الملف",
         "ask_document": "يقرأ المستند", "look": "يشوف الشاشة"}


def shapes_for(kind: str, box: list[int], note: str, screen: tuple[int, int]) -> list[Shape]:
    """One mark as overlay shapes, in physical pixels."""
    x1, y1, x2, y2 = box
    if kind == "circle":
        pad_x, pad_y = max(8, (x2 - x1) * 0.12), max(8, (y2 - y1) * 0.35)
        return [Shape("circle", (x1 - pad_x, y1 - pad_y, x2 + pad_x, y2 + pad_y), note)]
    if kind in ("underline", "correct"):
        return [Shape("line", (x1, y2 + 5, x2, y2 + 5), note)]
    # The arrow comes from the side that has room, and stops at the edge of the box.
    length = 130 if kind == "arrow" else 70
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    if y2 + length + 40 < screen[1]:
        dx = length * 0.6 if cx + length < screen[0] else -length * 0.6
        return [Shape("arrow", (cx + dx, y2 + length, cx, y2 + 4), note)]
    dx = length * 0.6 if cx + length < screen[0] else -length * 0.6
    return [Shape("arrow", (cx + dx, y1 - length, cx, y1 - 4), note)]


def chip_text(name: str, state: str, detail: str, ms: Optional[int]) -> str:
    """`Tavily · يبحث`, then `Tavily · espressif.com · 0.9 ث`."""
    parts = [p for p in detail.split(" · ") if p]
    if state == "started":
        return " · ".join([*parts[:1], VERBS.get(name, name)]) if parts else VERBS.get(name, name)
    if state == "failed":
        parts = (parts or [VERBS.get(name, name)]) + ["ما ضبط"]
    return " · ".join([*(parts or [VERBS.get(name, name)]), *([f"{ms / 1000:.1f} ث"] if ms is not None else [])])


class OverlayStage:
    def __init__(self, overlay: Any, screen: tuple[int, int], loop: asyncio.AbstractEventLoop, *,
                 mouse: Callable[[], Optional[tuple[int, int]]] = mouse_position,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self._overlay, self._screen, self._loop, self._mouse, self._clock = overlay, screen, loop, mouse, clock
        self._shapes: dict[int, list[Shape]] = {}
        self._waiting: list[dict] = []           # captions that came before the first sound
        self._sound_at: Optional[float] = None
        self._timers: list[asyncio.TimerHandle] = []
        self._tasks: set[asyncio.Task] = set()

    def deliver(self, t: str, turn: int, fields: dict) -> None:
        handler = getattr(self, "_on_" + t.replace(".", "_"), None)
        if handler:
            handler(fields)

    def _run(self, work: Any) -> None:
        task = self._loop.create_task(work)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    def _after(self, seconds: float, call: Callable[[], Any]) -> None:
        self._timers.append(self._loop.call_later(seconds, call))

    def _on_turn_start(self, _: dict) -> None:
        self._wipe()

    def _on_turn_cancel(self, _: dict) -> None:
        self._wipe()
        self._overlay.clear_status_light()

    def _wipe(self) -> None:
        for timer in self._timers:
            timer.cancel()
        self._timers, self._shapes, self._waiting, self._sound_at = [], {}, [], None
        self._overlay.show_tool_chip("")
        self._overlay.clear_caption()
        self._run(self._overlay.hide())

    def _on_state(self, fields: dict) -> None:
        if "level" in fields:
            return                                  # this overlay has nothing that moves with his voice
        value = fields["value"]
        self._overlay.set_state(value)
        if value == "speaking":
            self._sound_at = self._clock()
            waiting, self._waiting = self._waiting, []
            for say in waiting:
                self._caption(say)
        elif value == "idle":
            self._overlay.show_tool_chip("")
            self._after(1.0, self._overlay.clear_caption)
            self._after(MARKS_STAY_S, self._wipe)

    def _on_say(self, fields: dict) -> None:
        if fields["id"] == 0:                       # a caption without sound
            self._overlay.show_caption(fields["text"])
        elif self._sound_at is None:
            self._waiting.append(fields)
        else:
            self._caption(fields)

    def _caption(self, say: dict) -> None:
        delay = self._sound_at + say["at_ms"] / 1000 - self._clock()
        self._overlay.show_caption_later(say["text"], max(0, int(delay * 1000)))

    def _on_mark(self, fields: dict) -> None:
        self._shapes[fields["id"]] = shapes_for(fields["kind"], fields["box"], fields.get("note", ""), self._screen)
        self._redraw()

    def _on_mark_clear(self, fields: dict) -> None:
        if fields.get("all"):
            self._shapes = {}
        for number in fields.get("ids", []):
            self._shapes.pop(number, None)
        self._redraw()

    def _redraw(self) -> None:
        self._run(self._overlay.draw_shapes([s for group in list(self._shapes.values())[-SHOWN:] for s in group]))

    def _on_tool(self, fields: dict) -> None:
        if fields["name"] == "look" and fields["state"] == "started":
            return                              # it would be in the picture it announces
        self._overlay.show_tool_chip(
            chip_text(fields["name"], fields["state"], fields.get("detail", ""), fields.get("ms")), self._mouse())
        if fields["state"] != "started":
            self._after(CHIP_STAYS_S, lambda: self._overlay.show_tool_chip(""))


__all__ = ["OverlayStage", "chip_text", "shapes_for"]

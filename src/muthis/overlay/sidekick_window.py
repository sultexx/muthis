# src/muthis/overlay/sidekick_window.py
"""
SidekickOverlay — the cyan-rectangle LOOK pointer as a real Win11 window.

LOOK-ONLY: this window DRAWS A RECTANGLE (plus a short Arabic caption) and
nothing else. It never moves the mouse, clicks, types, or reads input.

The threading law: Tkinter is single-threaded and thread-affine, so the window
lives on its OWN daemon thread running the Tk mainloop. The async orchestrator
never touches Tk directly — show()/hide() drop a command on a queue.Queue and
return immediately, so the asyncio loop is never blocked. The Tk thread drains
the queue from inside the mainloop via root.after().

Coordinates are ALREADY PHYSICAL pixels (the orchestrator did the sent→physical
scale). For those to land exactly on a 125%/150%-scaled display the PROCESS must
be DPI-aware, so we set per-monitor-v2 awareness before creating the window
(idempotent with screen_capture, which sets the same on its side).

Click-through + transparency (Win32): the toplevel gets WS_EX_LAYERED |
WS_EX_TRANSPARENT (mouse passes straight through to the app underneath), plus
WS_EX_NOACTIVATE (never steals focus) and WS_EX_TOOLWINDOW (stays out of
Alt-Tab); a Tk -transparentcolor key makes only the drawn pixels visible.
tkinter/ctypes are imported here, never by the orchestrator (which depends only
on the Overlay protocol in turn.py).

Resilient like the other I/O seams: show()/hide()/close() never raise; a failed
window init is logged in English and turns show/hide into no-ops.
"""

from __future__ import annotations

import logging
import queue
import threading
from typing import Optional, Sequence

from ..shapes import Shape
from .pointer_animator import DEFAULT_POINTER_ANIM_MS
from .style import OverlayStyle

logger = logging.getLogger("muthis.overlay")

# Tk -transparentcolor key: pixels of this exact color become fully see-through,
# so the window shows only the cyan rectangle + caption. Magenta is never drawn.
TRANSPARENT_KEY = "#FF00FF"

# How often (ms) the Tk thread drains the command queue from inside the mainloop.
_QUEUE_POLL_MS = 10


# The command dispatcher was EXTRACTED to window_commands.py (v6 Phase C0) and
# the Win32 DPI/click-through glue to win32_glue.py (v7 Phase 2) — this file
# lives AT the 300-line ceiling; names re-exported so old imports keep working.
from .win32_glue import apply_click_through, set_dpi_awareness  # noqa: F401
from .window_commands import _bbox_center, dispatch_command  # noqa: F401


class SidekickOverlay:
    """Overlay protocol impl (show/hide) backed by a private Tk thread."""

    def __init__(self, *, anim_duration_ms: int = DEFAULT_POINTER_ANIM_MS,
                 style: Optional[OverlayStyle] = None) -> None:
        self._commands: "queue.Queue[tuple]" = queue.Queue()
        self._thread: Optional[threading.Thread] = None
        self._started = False
        self._dead = False  # window init failed → show/hide become no-ops
        self._lock = threading.Lock()
        # Glide duration (ms) for the animated pointer; sourced from
        # MUTHIS_POINTER_ANIM_MS at the composition root (see main.py).
        self._anim_duration_ms = anim_duration_ms
        # Neon visual styling (colors/glow/label); None → from_env() on the Tk
        # thread. Injectable so tests/tuning bypass the environment.
        self._style = style

    # ─────────────────────────── Overlay protocol ───────────────────────────

    async def show(self, bbox: tuple[int, int, int, int], label_ar: str) -> None:
        """Glide the drawn pointer to the PHYSICAL bbox CENTER, then draw the cyan
        rectangle + caption on ARRIVAL. Non-blocking: enqueues one command for the
        Tk thread (which reads the OS cursor read-only as the glide start) and
        returns. LOOK-only: the real mouse is never moved."""
        self._enqueue(("show", bbox, label_ar))

    async def hide(self) -> None:
        """Clear the rectangle, the pointer, AND any drawn shapes, and cancel
        any in-flight glide. The mode chip comes BACK (DEC-104: the reason for
        this hide has ended). Non-blocking."""
        self._enqueue(("hide",))

    async def hide_for_capture(self) -> None:
        """The ONE hide that does NOT restore the mode chip — see window_commands."""
        self._enqueue(("hide", False))

    async def draw_shapes(self, shapes: Sequence[Shape]) -> None:
        """Draw a LIST of ALREADY-PHYSICAL geometric shapes (line / arrow /
        circle / rectangle, optional Arabic captions), replacing any previous
        list. Phase A: exercised ONLY by scripts/smoke_shapes.py — the Claude
        wiring is Phase B. Non-blocking, same queue discipline as show/hide.
        LOOK-only: drawn graphics; the mouse is never moved or clicked."""
        self._enqueue(("draw_shapes", tuple(shapes)))

    def set_state(self, state: str) -> None:
        """Recolor the status light (listening/thinking/speaking/idle). SYNC
        fire-and-forget — the controller calls it from the keyboard thread, so it
        must NOT be a coroutine; the enqueue is thread-safe. Same queue as hide."""
        self._enqueue(("set_state", state))

    def clear_status_light(self) -> None:
        """Ghosting (2-B): drop the corner dot until the next set_state; SYNC,
        non-blocking — _capture_downscaled calls it right before the grab."""
        self._enqueue(("clear_status_light",))

    def dim_screen(self) -> None:
        """WHITEBOARD (v7 Phase 2): fade the whole screen dark behind a
        concept drawing. SYNC fire-and-forget enqueue — the fade itself runs
        entirely on the Tk thread (the Phase-1 thread-safety rule)."""
        self._enqueue(("dim_screen",))

    def undim_screen(self) -> None:
        """Lights back on (speech end): fade the whiteboard dim out. SYNC
        fire-and-forget enqueue; the ghosting hide() path stays instant."""
        self._enqueue(("undim_screen",))

    def show_caption(self, text: str) -> None:
        """Live captions (v6 C): show `text` on the bottom-center caption bar.
        SYNC fire-and-forget like set_state — called from the asyncio side via
        the VoiceOut boundary (assistant speech ONLY); the enqueue is
        thread-safe and never blocks."""
        self._enqueue(("show_caption", text))

    def show_caption_later(self, text: str, delay_ms: int) -> None:
        """Audio-paced captions (v7 Phase 2 sync fix): show `text` after
        `delay_ms` — scheduled ON the Tk thread via the CaptionBar, so a
        streamed sentence's caption appears with its AUDIO, not at text-
        generation speed. A clear_caption()/hide() cancels pending shows."""
        self._enqueue(("show_caption_later", text, delay_ms))

    def show_domain_badge(self, domains) -> None:
        """DEC-20: show which domains were actually FETCHED this turn (SYNC
        fire-and-forget enqueue, the set_state pattern). Domains only — never a
        URL — and cleared by clear_caption()/hide(), the inherited lifecycle."""
        self._enqueue(("show_domain_badge", tuple(domains)))

    def show_tool_chip(self, text: str, point=None) -> None:
        """v6: one line for the running tool, beside `point` or in the corner. Empty text removes it."""
        self._enqueue(("show_tool_chip", text, point))

    def show_mode_indicator(self, text: str) -> None:
        """DEC-65 (T3): the kernel's mode frame (SYNC fire-and-forget enqueue,
        the set_state pattern). An EMPTY text clears it AND forgets it, so an
        ended mode cannot be resurrected by the restore below."""
        self._enqueue(("show_mode_indicator", text))

    def restore_mode_indicator(self) -> None:
        """Redraw the chip after a GRAB — the capture chokepoint's own restore,
        the one hide whose reason outlives it (DEC-104; window_commands)."""
        self._enqueue(("restore_mode_indicator",))

    def clear_caption(self) -> None:
        """Drop the caption bar (audio finished). The hide() path also clears
        it (ghosting), so a capture can never see Mut'his reading itself."""
        self._enqueue(("clear_caption",))

    # ───────────────────────────── Lifecycle ─────────────────────────────

    def close(self) -> None:
        """Tear the window + thread down. Safe to call if never shown."""
        if not self._started or self._dead:
            return
        self._commands.put(("close",))
        if self._thread is not None:
            self._thread.join(timeout=2.0)

    # ───────────────────────────── Internals ─────────────────────────────

    def _enqueue(self, command: tuple) -> None:
        if self._dead:
            return
        self._ensure_thread()
        self._commands.put(command)

    def _ensure_thread(self) -> None:
        with self._lock:
            if self._started:
                return
            self._started = True
            self._thread = threading.Thread(target=self._run, name="muthis-overlay", daemon=True)
            self._thread.start()

    def _run(self) -> None:
        """Tk thread entry: DPI awareness → transparent click-through window →
        mainloop draining the command queue. tkinter/ctypes load HERE only."""
        try:
            import tkinter as tk

            from .caption_bar import CaptionBar
            from .domain_badge import DomainBadge
            from .mode_indicator import ModeIndicator
            from .focus_dimmer import (build_focus_dimmer, focus_dim_enabled,
                                       whiteboard_enabled)
            from .pointer_animator import PointerAnimator
            from .pointer_widget import PointerWidget
            from .rectangle_widget import RectangleWidget
            from .shapes_widget import ShapesWidget
            from .status_indicator import StatusIndicator
            from .tool_chip import ToolChip

            set_dpi_awareness()
            root = tk.Tk()
            self._configure_window(root)
            # Resolve the neon style ONCE on the Tk thread and share it across
            # all widgets, so the overlay reads as one styling voice.
            style = self._style or OverlayStyle.from_env()
            rect = RectangleWidget(root, TRANSPARENT_KEY, style=style)
            # The pointer and the shapes share the rectangle's canvas (Tk
            # -transparentcolor keys at the WINDOW level, so two canvases can't
            # composite); both scope their items by tag. The animator drives the
            # glide on THIS thread via root.after — never cross-thread.
            pointer = PointerWidget(rect.canvas, style=style)
            shapes_widget = ShapesWidget(rect.canvas, style=style)
            animator = PointerAnimator(
                schedule=root.after, pointer=pointer,
                duration_ms=self._anim_duration_ms,
            )
            # State light: shares the canvas, pulses via after (corner dot only).
            screen_size = (root.winfo_screenwidth(), root.winfo_screenheight())
            status = StatusIndicator(
                rect.canvas, schedule=root.after, style=style,
                screen_size=screen_size,
            )
            status.start()
            # Live captions (v6 C): same shared canvas, bottom-center chip;
            # root.after powers the audio-paced later-shows (v7 Phase 2).
            caption = CaptionBar(rect.canvas, screen_size, style=style,
                                 schedule=root.after)
            # DEC-20 attribution backstop: the SAME shared canvas, its own tag,
            # bottom-LEFT so it can never eat a line of the caption's budget.
            badge = DomainBadge(rect.canvas, screen_size, style=style)
            # DEC-65 (T3): the kernel's own frame, top-LEFT — every other
            # persistent element is bottom-anchored, so it cannot collide.
            mode = ModeIndicator(rect.canvas, style=style)
            chip = ToolChip(rect.canvas, screen_size, style=style)
            apply_click_through(root)
            # Cinematic spotlight (v6 D) + WHITEBOARD (v7 Phase 2): its OWN
            # dim Toplevel (alpha on the neon window would dim the neon
            # itself), built when EITHER feature wants it; a dimmer failure
            # never kills the overlay — the dim is optional, the neon is not.
            dimmer = None
            spotlight = focus_dim_enabled()  # highlight-dim policy, resolved once
            if spotlight or whiteboard_enabled():
                try:
                    dimmer = build_focus_dimmer(root, apply_click_through)
                except Exception:
                    logger.exception(
                        "[overlay] focus dimmer init failed — dim disabled")
        except Exception:  # headless / Tk missing / Win32 quirk — degrade quietly
            logger.exception("[overlay] window init failed — overlay disabled")
            self._dead = True
            return

        def _drain() -> None:
            try:
                while True:
                    command = self._commands.get_nowait()
                    if not dispatch_command(
                        command, rect=rect, pointer=pointer, animator=animator,
                        shapes=shapes_widget, status=status, caption=caption,
                        dimmer=dimmer, badge=badge, mode=mode, chip=chip,
                        spotlight_on=spotlight,
                    ):
                        root.destroy()
                        return
            except queue.Empty:
                pass
            root.after(_QUEUE_POLL_MS, _drain)

        root.after(_QUEUE_POLL_MS, _drain)
        root.mainloop()
        # Teardown thread-affinity (measured live: the process ABORTED at exit
        # with "Tcl_AsyncDelete: async handler deleted by the wrong thread").
        # root.destroy() already ran on THIS thread, but the Tcl interpreter
        # handle inside the Tk object is only released when its Python wrapper
        # is garbage-collected — which otherwise happens on the MAIN thread at
        # interpreter shutdown. Drop every widget/root reference and collect
        # HERE, so Tcl dies on the one thread that owns it. Never raises.
        try:
            del _drain, chip, dimmer, caption, status, animator, shapes_widget, pointer, rect, root
            import gc
            gc.collect()
        except Exception:  # noqa: BLE001 — teardown must never crash the thread
            logger.exception("[overlay] teardown GC failed (harmless at exit)")

    # ───────────────────────────── Window setup ─────────────────────────────

    def _configure_window(self, root) -> None:
        """Borderless, always-on-top, primary-monitor-sized, color-keyed."""
        root.overrideredirect(True)          # no title bar / taskbar entry
        root.attributes("-topmost", True)
        root.configure(bg=TRANSPARENT_KEY)
        root.attributes("-transparentcolor", TRANSPARENT_KEY)
        width = root.winfo_screenwidth()     # physical px (process is DPI-aware)
        height = root.winfo_screenheight()
        root.geometry(f"{width}x{height}+0+0")


__all__ = ["SidekickOverlay", "dispatch_command"]

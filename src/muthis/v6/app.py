"""Puts the parts together and runs until Ctrl+C. Hold F9 and talk."""

from __future__ import annotations

import asyncio
import logging
import os
import sys
from pathlib import Path
from typing import Any, Callable, Optional

from ..earcons import EarconPlayer
from ..hotkey import DEFAULT_HOTKEY, HotkeyListener
from ..logging_policy import configure_logging
from ..mic import Mic, _default_stream_factory
from ..tts_elevenlabs import DEFAULT_MODEL_ID, DEFAULT_VOICE_ID, DEFAULT_VOICE_SETTINGS
from ..vision.screen_capture import primary_monitor_size
from . import vendors
from .elements import ElementReader
from .hearing import Transcriber
from .hub import Hub
from .overlay_stage import OverlayStage
from .screen import Eyes
from .stage_server import StageServer
from .tools import Toolbox
from .turn import Core, Turn
from .voice import TimedSession, Voice

logger = logging.getLogger("muthis.v6")

ROOT = Path(__file__).resolve().parents[3]
MODEL_ENV = "MUTHIS_V6_MODEL"
OVERLAY_WIPE_S = 0.12         # from the wipe to a clean grab: 60 ms measured, doubled
# These libraries write request addresses at INFO; the v5 policy knows only the older names.
QUIET = ("httpx2", "httpcore2", "openai", "anthropic", "websockets")


def voice_settings(pace: float = 1.0) -> dict:
    names = {"stability": "ELEVENLABS_STABILITY", "similarity_boost": "ELEVENLABS_SIMILARITY_BOOST",
             "style": "ELEVENLABS_STYLE"}
    out = {key: float(os.getenv(env) or DEFAULT_VOICE_SETTINGS[key]) for key, env in names.items()}
    if pace != 1.0:
        out["speed"] = min(1.2, max(0.7, pace))          # the range the provider accepts
    return out


def make_voice(hub: Hub) -> Callable[..., Voice]:
    def build(**callbacks: Any) -> Voice:
        return Voice(lambda on_times: TimedSession(
            on_times=on_times, api_key=os.environ["ELEVENLABS_API_KEY"],
            voice_id=os.getenv("ELEVENLABS_VOICE_ID") or DEFAULT_VOICE_ID,
            model_id=os.getenv("ELEVENLABS_MODEL_ID") or DEFAULT_MODEL_ID, voice_settings=voice_settings(hub.pace)),
            **callbacks)
    return build


def make_toolbox() -> Toolbox:
    from ..broker.docs.model_pin import E5_SMALL_INT8, ensure_model
    from ..broker.docs.service import DocumentService
    from ..broker.net.fetcher import HardenedFetcher
    from ..broker.search import build_search_provider
    models = Path(os.getenv("MUTHIS_DOC_MODEL_DIR") or Path.home() / ".muthis" / "models" / "e5-small-int8")

    class Documents:
        """Builds the document service at the first question about a document."""
        _service: Optional[DocumentService] = None

        async def open(self, path: Path) -> Any:
            if self._service is None:
                await asyncio.to_thread(ensure_model, models, pin=E5_SMALL_INT8)
                Documents._service = DocumentService(model_dir=models)
            return await self._service.open(path)

        def query(self, question: str) -> Any:
            return self._service.query(question)

    return Toolbox(search=build_search_provider(), fetcher=HardenedFetcher(), documents=Documents())


def build(loop: asyncio.AbstractEventLoop, *, model: str = "", open_microphone: Callable[..., Any] = _default_stream_factory,
          overlay: Any = None, screen: Optional[tuple[int, int]] = None, on_done: Callable[[Turn], None] = lambda t: None,
          **replace: Any) -> Core:
    """The real core. `replace` swaps single parts for the probe and the tests."""
    from ..kernel.budget import Budget
    from ..stt import STT
    screen = screen or primary_monitor_size() or (1920, 1080)
    hub = Hub()
    if overlay is not None:
        hub.add(OverlayStage(overlay, screen, loop))
    keys = {"openai": os.getenv("OPENAI_API_KEY", ""), "anthropic": os.getenv("ANTHROPIC_API_KEY", "")}
    parts: dict[str, Any] = {
        "eyes": lambda: Eyes(ElementReader(screen=screen), settle_s=OVERLAY_WIPE_S if overlay is not None else 0.0),
        "brain": lambda: vendors.brain(model or os.getenv(MODEL_ENV) or vendors.DEFAULT, keys),
        "toolbox": make_toolbox,
        "make_transcriber": lambda: lambda: Transcriber(loop, os.environ["ELEVENLABS_API_KEY"], batch=STT().transcribe),
        "make_voice": lambda: make_voice(hub),
        "budget": Budget,
    }
    chosen = {name: replace[name] if name in replace else make() for name, make in parts.items()}
    mic = Mic(stream_factory=lambda on_block: core.tee(open_microphone)(on_block))
    core = Core(loop=loop, hub=hub, mic=mic, on_done=on_done, **chosen)
    return core


def _only_one() -> bool:
    """A named mutex: a second v6 would hear the same key."""
    import ctypes
    ctypes.windll.kernel32.SetLastError(0)
    _only_one.handle = ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\muthis-v6")  # type: ignore[attr-defined]
    return ctypes.windll.kernel32.GetLastError() != 183


async def _run(show_stage_url: bool) -> int:
    from ..overlay.sidekick_window import SidekickOverlay
    loop = asyncio.get_running_loop()
    overlay = SidekickOverlay()
    overlay.set_state("idle")                # the window takes a second to appear, so make it now
    core = build(loop, overlay=overlay, on_done=lambda turn: print(turn.time.line(), flush=True))
    server = StageServer(core.hub)
    await server.start()
    if show_stage_url:
        print(f"stage: {server.url}", flush=True)
    earcons = EarconPlayer()

    def press() -> None:
        core.press()
        earcons.play("listening")

    key = os.getenv("MUTHIS_HOTKEY") or DEFAULT_HOTKEY
    keyboard = HotkeyListener(loop=loop, on_press=press, on_release=core.release, hotkey=key)
    core.eyes._elements.warm()
    await core.brain.warm()
    keyboard.start()
    print(f"Mut'his v6 ({core.brain.setting.model}, {core.brain.setting.thinking}). Hold {key.upper()} and talk. "
          "Ctrl+C stops it.", flush=True)
    try:
        await asyncio.Event().wait()
    except asyncio.CancelledError:
        pass
    finally:
        keyboard.stop()
        await core.aclose()
        await server.close()
        overlay.close()
    return 0


def main(argv: Optional[list[str]] = None) -> int:
    from dotenv import load_dotenv
    argv = sys.argv[1:] if argv is None else argv
    load_dotenv(ROOT / ".env")
    os.chdir(ROOT)                           # the spending ledger is one file, shared with v5
    if not os.getenv("ELEVENLABS_API_KEY"):
        print("ELEVENLABS_API_KEY is missing in .env")
        return 2
    if not _only_one():
        print("Mut'his v6 is already running.")
        return 2
    configure_logging(logging.INFO)
    for name in QUIET:
        logging.getLogger(name).setLevel(logging.WARNING)
    try:
        return asyncio.run(_run("--stage-url" in argv))
    except KeyboardInterrupt:
        return 0


__all__ = ["build", "main", "make_toolbox", "make_voice"]

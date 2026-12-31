"""Puts the parts together and runs until Ctrl+C. Hold F9 and talk."""

from __future__ import annotations

import asyncio
import logging
import os
import queue
import threading
import time
from logging.handlers import QueueHandler, QueueListener
from pathlib import Path
from typing import Any, Callable, Optional

from ..earcons import EarconPlayer
from ..hotkey import DEFAULT_HOTKEY, HotkeyListener
from ..logging_policy import configure_logging
from ..tts_elevenlabs import DEFAULT_MODEL_ID, DEFAULT_VOICE_ID, DEFAULT_VOICE_SETTINGS
from ..vision.screen_capture import primary_monitor_size
from .elements import ElementReader
from . import flight, health, machine, stage_process, vendors, windows_voice
from .hearing import OpenAIEars, Transcriber
from .hub import Hub
from .live_hearing import Line
from .microphone import Microphone
from .overlay_stage import OverlayStage
from .screen import Eyes
from .stage_process import ENV_DIR, StageProcess
from .stage_server import StageServer
from .tools import Toolbox
from .turn import MIC_LINE, MODEL_LINE, MONEY_LINE, Core, Turn
from .voice import TimedSession, Voice
from .windows_voice import WindowsSession

logger = logging.getLogger("muthis.v6")

ROOT = Path(__file__).resolve().parents[3]
MODEL_ENV = "MUTHIS_V6_MODEL"
OVERLAY_WIPE_S = 0.12         # from the wipe to a clean grab: 60 ms measured, doubled
# These libraries write request addresses at INFO; the v5 policy knows only the older names.
QUIET = ("httpx2", "httpcore2", "openai", "anthropic", "websockets")


def voice_settings(speed: float = 1.0) -> dict:
    names = {"stability": "ELEVENLABS_STABILITY", "similarity_boost": "ELEVENLABS_SIMILARITY_BOOST",
             "style": "ELEVENLABS_STYLE"}
    out = {key: float(os.getenv(env) or DEFAULT_VOICE_SETTINGS[key]) for key, env in names.items()}
    if speed != 1.0:
        out["speed"] = speed                             # 0.7 to 1.2, which the contract keeps
    return out


def make_voice(hub: Hub, credits: Optional[health.Credits] = None) -> Callable[..., Voice]:
    """The real voice with the one of Windows behind it. While the account is empty the one of Windows starts at once."""
    def build(**callbacks: Any) -> Voice:
        def real(on_times: Any) -> TimedSession:
            return TimedSession(on_times=on_times, api_key=os.getenv("ELEVENLABS_API_KEY", ""),
                                voice_id=os.getenv("ELEVENLABS_VOICE_ID") or DEFAULT_VOICE_ID,
                                model_id=os.getenv("ELEVENLABS_MODEL_ID") or DEFAULT_MODEL_ID,
                                voice_settings=voice_settings(hub.voice))

        def reserve(on_times: Any) -> WindowsSession:
            return WindowsSession(on_times=on_times, pace=hub.voice)
        return Voice(reserve, **callbacks) if credits is not None and credits.gone else Voice(real, reserve=reserve, **callbacks)
    return build


class Ears:
    """Who listens at the next press: ElevenLabs while it has credit, otherwise the open connection to OpenAI. The upload of the whole
    recording is behind both. A service that is known to be empty is not asked."""

    def __init__(self, loop: asyncio.AbstractEventLoop, credits: Optional[health.Credits] = None) -> None:
        self._loop, self._credits, self._eleven, key = loop, credits, os.getenv("ELEVENLABS_API_KEY", ""), os.getenv("OPENAI_API_KEY", "")
        self._upload = OpenAIEars(key) if key else None
        self._line = Line(key, reserve=self._upload) if key else None

    @property
    def _reserve(self) -> bool:
        return self._line is not None and (not self._eleven or (self._credits is not None and self._credits.gone))

    def __call__(self) -> Any:
        return self._line.hold(self._loop) if self._reserve else Transcriber(self._loop, self._eleven, reserve=self._upload)

    async def warm(self) -> None:
        """Have the connection of the next press open. It does not wait for it."""
        if self._reserve:
            self._line.soon()

    async def aclose(self) -> None:
        if self._line is not None:
            await self._line.aclose()


def make_health(core: Core, credits: health.Credits) -> health.Health:
    checks = {"mic": health.microphone, "voice": credits, "search": health.search, "docker": health.docker,
              "documents": health.documents(document_models())}
    if core.brain.setting.vendor == "openai":
        checks["model"] = health.model(core.brain.setting.model)
    return health.Health(lambda **row: core.hub.send(core.hub.live, "health", **row), checks)


def learn(checks: health.Health, turn: Turn) -> None:
    """A turn is the most real check there is."""
    used = set(turn.time.tools)
    if turn._line == MIC_LINE:
        checks.note("mic", False, health.NO_MIC)
    if turn._line == MODEL_LINE:
        checks.soon("model")
    if turn._line == MONEY_LINE:
        checks.note("model", False, health.NO_MONEY)
    checks.soon("voice", *(["docker"] if "run_code" in used else []), *(["search"] if "search" in used else []))


def document_models() -> Path:
    return Path(os.getenv("MUTHIS_DOC_MODEL_DIR") or Path.home() / ".muthis" / "models" / "e5-small-int8")


def make_toolbox() -> Toolbox:
    from ..broker.docs.model_pin import E5_SMALL_INT8, ensure_model
    from ..broker.docs.service import DocumentService
    from ..broker.net.fetcher import HardenedFetcher
    from ..broker.search import build_search_provider
    models = document_models()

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


def build(loop: asyncio.AbstractEventLoop, *, model: str = "", open_microphone: Optional[Callable[..., Any]] = None,
          overlay: Any = None, screen: Optional[tuple[int, int]] = None, on_done: Callable[[Turn], None] = lambda t: None,
          credits: Optional[health.Credits] = None, **replace: Any) -> Core:
    """The real core. `replace` swaps single parts for the probe and the tests."""
    from ..kernel.budget import Budget
    screen = screen or primary_monitor_size() or (1920, 1080)
    hub = Hub()
    if overlay is not None:
        hub.add(OverlayStage(overlay, screen, loop), reserve=True)
    keys = {"openai": os.getenv("OPENAI_API_KEY", ""), "anthropic": os.getenv("ANTHROPIC_API_KEY", "")}
    parts: dict[str, Any] = {
        "eyes": lambda: Eyes(ElementReader(screen=screen), settle_s=OVERLAY_WIPE_S if overlay is not None else 0.0),
        "brain": lambda: vendors.brain(model or os.getenv(MODEL_ENV) or vendors.DEFAULT, keys),
        "toolbox": make_toolbox,
        "make_transcriber": lambda: Ears(loop, credits),
        "make_voice": lambda: make_voice(hub, credits),
        "budget": Budget,
    }
    chosen = {name: replace[name] if name in replace else make() for name, make in parts.items()}
    return Core(loop=loop, hub=hub, mic=Microphone(open_microphone), on_done=on_done, **chosen)


def record(core: Core, server: Optional[StageServer] = None) -> None:
    """The numbers that the flight recorder reads every few seconds."""
    def player() -> int:
        return core.turn.voice._session._player._queue.qsize() if core.turn is not None else 0

    def ears() -> int:
        return core.turn.transcriber.waiting if core.turn is not None else 0
    flight.gauge("player", player)
    flight.gauge("ears", ears)
    flight.gauge("containers", lambda: len(core.toolbox.containers))
    if server is not None:
        flight.gauge("hub", lambda: server.waiting)
        flight.gauge("stage_mb", lambda: machine.private_mb(stage_process.pids()), slow=True)


def load_the_rest() -> None:
    """Libraries that the first question would load while he talks."""
    import importlib
    for name in ("numpy", "PIL.Image", "PIL.JpegImagePlugin", "mss", "websockets.asyncio.client", "winrt.windows.media.ocr", "winrt.windows.graphics.imaging",
                 "winrt.windows.globalization", "winrt.windows.storage.streams", "winrt.windows.foundation.collections"):
        try:
            importlib.import_module(name)
        except Exception as error:  # noqa: BLE001 - whoever needs it says so
            logger.info("[start] %s is not there (%s)", name, type(error).__name__)


def _only_one() -> bool:
    """A named mutex: a second v6 would hear the same key."""
    import ctypes
    ctypes.windll.kernel32.SetLastError(0)
    _only_one.handle = ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\muthis-v6")  # type: ignore[attr-defined]
    return ctypes.windll.kernel32.GetLastError() != 183


async def _run() -> int:
    from .net import prepare
    loop = asyncio.get_running_loop()
    certificates = asyncio.ensure_future(asyncio.to_thread(prepare))     # over a second on this laptop: not on the loop
    from ..overlay.sidekick_window import SidekickOverlay
    flight.start(model=(os.getenv(MODEL_ENV) or vendors.DEFAULT).split("/")[0])
    overlay = SidekickOverlay()
    overlay.set_state("idle")                # the window takes a second to appear, so make it now
    credits = health.Credits()

    def done(turn: Turn) -> None:
        learn(checks, turn)
    await certificates
    core = build(loop, overlay=overlay, on_done=done, credits=credits)
    checks = make_health(core, credits)
    server = StageServer(core.hub)
    await server.start()
    record(core, server)
    stage = StageProcess(server, Path(os.getenv(ENV_DIR) or ROOT / "stage"))
    if stage.ready:
        stage.start()
    else:
        print(f"The new character is not installed. Once, in {stage.folder}:  npm ci; npx --no install-electron", flush=True)
    earcons = EarconPlayer()

    def press() -> None:
        began = time.monotonic()
        core.press()
        earcons.play("listening")
        flight.note("hook", core.presses, ms=(time.monotonic() - began) * 1000)

    key = os.getenv("MUTHIS_HOTKEY") or DEFAULT_HOTKEY
    core.mic.warm()
    threading.Thread(target=load_the_rest, name="muthis-load", daemon=True).start()
    keyboard = HotkeyListener(loop=loop, on_press=press, on_release=core.release, hotkey=key)
    core.eyes._elements.warm()
    await core.brain.warm()
    known = asyncio.ensure_future(checks.check())
    known.add_done_callback(lambda _: core.later(core.warm()))        # now it is known who listens
    warming = asyncio.ensure_future(windows_voice.warm())
    core.later(core.toolbox.sandbox.sweep())            # what a program that ended badly left behind
    keyboard.start()
    flight.note("ready", what="key", ms=machine.age_ms())
    print(f"Mut'his v6 ({core.brain.setting.model}, {core.brain.setting.thinking}). Hold {key.upper()} and talk. "
          "Ctrl+C stops it.", flush=True)
    try:
        await asyncio.Event().wait()
    except asyncio.CancelledError:
        pass
    finally:
        keyboard.stop()
        warming.cancel()
        await stage.close()
        await core.aclose()
        await server.close()
        overlay.close()
        flight.stop()
    return 0


def log_in_the_background() -> QueueListener:
    """A console stands still while he selects text in it, and a disk can be slow. Neither may hold the loop or the thread of the key."""
    root, lines = logging.getLogger(), queue.SimpleQueue()
    listener = QueueListener(lines, *root.handlers, respect_handler_level=True)
    root.handlers[:] = [QueueHandler(lines)]
    listener.start()
    return listener


def main() -> int:
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    os.chdir(ROOT)                           # the spending ledger is one file, shared with v5
    if not os.getenv("OPENAI_API_KEY"):
        print("OPENAI_API_KEY is missing in .env")
        return 2
    if not _only_one():
        print("Mut'his v6 is already running.")
        return 2
    configure_logging(logging.INFO)
    for name in QUIET:
        logging.getLogger(name).setLevel(logging.WARNING)
    lines = log_in_the_background()
    try:
        return asyncio.run(_run())
    except KeyboardInterrupt:
        return 0
    finally:
        lines.stop()


__all__ = ["build", "main", "make_toolbox", "make_voice"]

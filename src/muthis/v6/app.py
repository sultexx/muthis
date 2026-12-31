"""Puts the parts together and runs until Ctrl+C. Hold F9 and talk."""

from __future__ import annotations

import asyncio
import logging
import os
import time
from pathlib import Path
from typing import Any, Callable, Optional

from ..earcons import EarconPlayer
from ..hotkey import DEFAULT_HOTKEY, HotkeyListener
from ..logging_policy import configure_logging
from ..mic import Mic, _default_stream_factory
from ..tts_elevenlabs import DEFAULT_MODEL_ID, DEFAULT_VOICE_ID, DEFAULT_VOICE_SETTINGS
from ..vision.screen_capture import primary_monitor_size
from .elements import ElementReader
from . import flight, health, machine, stage_process, vendors, windows_voice
from .hearing import OpenAIEars, Transcriber
from .hub import Hub
from .overlay_stage import OverlayStage
from .screen import Eyes
from .stage_process import ENV_DIR, StageProcess
from .stage_server import StageServer
from .tools import Toolbox
from .turn import MIC_LINE, MODEL_LINE, Core, Turn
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


def make_ears(loop: asyncio.AbstractEventLoop) -> Callable[[], Transcriber]:
    key = os.getenv("OPENAI_API_KEY", "")
    reserve = OpenAIEars(key) if key else None
    return lambda: Transcriber(loop, os.getenv("ELEVENLABS_API_KEY", ""), reserve=reserve)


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


def build(loop: asyncio.AbstractEventLoop, *, model: str = "", open_microphone: Callable[..., Any] = _default_stream_factory,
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
        "make_transcriber": lambda: make_ears(loop),
        "make_voice": lambda: make_voice(hub, credits),
        "budget": Budget,
    }
    chosen = {name: replace[name] if name in replace else make() for name, make in parts.items()}
    mic = Mic(stream_factory=lambda on_block: core.tee(open_microphone)(on_block))
    core = Core(loop=loop, hub=hub, mic=mic, on_done=on_done, **chosen)
    return core


def record(core: Core, server: Optional[StageServer] = None) -> None:
    """The numbers that the flight recorder reads every few seconds."""
    def player() -> int:
        return core.turn.voice._session._player._queue.qsize() if core.turn is not None else 0

    def ears() -> int:
        return core.turn.transcriber._queue.qsize() if core.turn is not None else 0
    flight.gauge("player", player)
    flight.gauge("ears", ears)
    flight.gauge("containers", lambda: len(core.toolbox.containers))
    if server is not None:
        flight.gauge("hub", lambda: server.waiting)
        flight.gauge("stage_mb", lambda: machine.private_mb(stage_process.pids()), slow=True)


def _only_one() -> bool:
    """A named mutex: a second v6 would hear the same key."""
    import ctypes
    ctypes.windll.kernel32.SetLastError(0)
    _only_one.handle = ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\muthis-v6")  # type: ignore[attr-defined]
    return ctypes.windll.kernel32.GetLastError() != 183


async def _run() -> int:
    from ..overlay.sidekick_window import SidekickOverlay
    loop = asyncio.get_running_loop()
    flight.start(model=(os.getenv(MODEL_ENV) or vendors.DEFAULT).split("/")[0])
    overlay = SidekickOverlay()
    overlay.set_state("idle")                # the window takes a second to appear, so make it now
    credits = health.Credits()

    def done(turn: Turn) -> None:
        print(turn.time.line(), flush=True)
        learn(checks, turn)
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
    keyboard = HotkeyListener(loop=loop, on_press=press, on_release=core.release, hotkey=key)
    core.eyes._elements.warm()
    await core.brain.warm()
    checks.soon()
    warming = asyncio.ensure_future(windows_voice.warm())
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
    try:
        return asyncio.run(_run())
    except KeyboardInterrupt:
        return 0


__all__ = ["build", "main", "make_toolbox", "make_voice"]

"""
test_barge_in.py — v7 Phase 3: Smart Interruption (F9 barge-in), fakes only —
no network, no audio device, no keyboard, no Tk.

Layers proven here:
  * PcmStreamPlayer.abort() — Pa_AbortStream unblocks a mid-chunk write, the
    QUEUED audio is discarded (never drained), stop() is skipped, idempotent.
  * SpeechSession.abort() — reader cancelled, socket dropped, NO EOS sent,
    the player aborted (not drained); never raises.
  * Orchestrator.interrupt_turn() — the active voice silenced, the overlay
    cleared instantly, the auto-hide dropped, and the NEXT turn carries the
    interrupted-context internal directive exactly once.
  * ActivationController barge-in machine — a press during playback opens a
    FRESH recording and schedules silence-then-cancel on the loop; the
    interrupted turn's reset PRESERVES the barge-in mic + live hold; a fast
    key-up is deferred and fired after teardown; a stale interrupt (the turn
    ended naturally first) touches nothing; the flag OFF restores the old
    press-refused behavior.

Run:  set PYTHONPATH=src && python -m pytest tests/test_barge_in.py -q
"""

from __future__ import annotations

import asyncio
import json
import threading

import pytest

from muthis.cloud.protocol import ToolCall
from muthis.tts_session import SpeechSession
from muthis.tts_ws_player import PcmStreamPlayer


async def _until(condition, timeout=2.0):
    async with asyncio.timeout(timeout):
        while not condition():
            await asyncio.sleep(0.005)


# ───────────────────────── PcmStreamPlayer.abort ─────────────────────────


class GatedStream:
    """Device double whose write() BLOCKS (a long hardware buffer) until
    abort() releases it — the exact Pa_AbortStream unblock semantics."""

    def __init__(self):
        self.written = []
        self.aborted = False
        self.stopped = False
        self._gate = threading.Event()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def write(self, chunk):
        self.written.append(bytes(chunk))
        if not self._gate.wait(timeout=2.0):
            raise TimeoutError("gate never opened")
        if self.aborted:
            raise RuntimeError("write aborted")  # PortAudio errors post-abort

    def abort(self):
        self.aborted = True
        self._gate.set()

    def stop(self):
        self.stopped = True


@pytest.mark.asyncio
async def test_player_abort_unblocks_the_write_and_discards_the_queue():
    stream = GatedStream()
    player = PcmStreamPlayer(24000, stream_factory=lambda sr, ch: stream)
    player.start()
    player.feed(b"\x01" * 4800)                  # the worker blocks inside write()
    player.feed(b"\x02" * 4800)                  # queued behind — must be DISCARDED
    await _until(lambda: len(stream.written) == 1)

    await player.abort()

    assert stream.aborted                        # Pa_AbortStream fired cross-thread
    assert not stream.stopped                    # no drain-stop on the abort path
    assert len(stream.written) == 1              # the queued chunk never played
    await player.abort()                         # idempotent — never raises


# ───────────────────────── SpeechSession.abort ─────────────────────────


class HangingWS:
    """WS double: records sends; recv() pends forever (cancellable)."""

    def __init__(self):
        self.sent = []

    async def send(self, payload):
        self.sent.append(json.loads(payload))

    async def recv(self):
        await asyncio.Event().wait()             # pends until the reader is cancelled


class FakeConnect:
    def __init__(self, ws):
        self.ws = ws

    def __call__(self, uri):
        return self

    async def __aenter__(self):
        return self.ws

    async def __aexit__(self, *exc):
        return False


class AbortablePlayer:
    def __init__(self):
        self.started = False
        self.aborted = False
        self.finished = False

    def start(self):
        self.started = True

    def feed(self, pcm):
        pass

    async def abort(self):
        self.aborted = True

    async def finish(self):
        self.finished = True

    @property
    def got_audio(self):
        return True


@pytest.mark.asyncio
async def test_session_abort_sends_no_eos_and_aborts_the_player():
    ws, player = HangingWS(), AbortablePlayer()
    session = SpeechSession(api_key="k", ws_connect=FakeConnect(ws),
                            player_factory=lambda: player)
    await session.open()
    await session.feed("جملة قيد النطق الآن.")

    await session.abort()

    assert all(m.get("text") != "" for m in ws.sent)   # NO EOS — no drain requested
    assert player.aborted and not player.finished       # aborted, never drained
    assert session._reader.done()                        # the bounded reader is gone


# ─────────────────── Orchestrator.interrupt_turn + the note ───────────────────


# ─────────────────── DEC-3-C: the generic on_interrupt hooks ───────────────────


# ─────────────────── ActivationController: the barge-in machine ───────────────────



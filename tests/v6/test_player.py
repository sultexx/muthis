"""The player: one thread owns the device, a cut is silent at once, and only heard sound is counted."""

import asyncio
import threading
import time

import pytest

from muthis.v6.player import BLOCK_S, Player

RATE = 22050


class Device:
    """Writes take as long as the sound. Any call from a second thread is an error, like in the audio library."""

    def __init__(self, latency=0.0, fail=False):
        self.latency, self.fail, self.calls, self.threads, self.written = latency, fail, [], set(), 0

    def _note(self, name):
        self.calls.append((name, time.monotonic()))
        self.threads.add(threading.get_ident())

    def __enter__(self):
        self._note("open")
        return self

    def __exit__(self, *a):
        time.sleep(0.2)
        self._note("close")

    def write(self, block):
        self._note("write")
        if self.fail:
            raise OSError("no device")
        self.written += len(block)
        time.sleep(len(block) / (2 * RATE))

    def stop(self):
        self._note("stop")

    def abort(self):
        self._note("abort")

    def at(self, name):
        return next(when for called, when in self.calls if called == name)


async def test_a_cut_in_the_middle_of_a_long_piece_is_silent_at_once():
    device = Device()
    player = Player(RATE, open_stream=lambda rate: device)
    player.start()
    player.feed(b"\1\0" * RATE * 3)                  # one piece of three seconds
    while player.played_seconds() < 0.2:
        await asyncio.sleep(0.005)
    began = time.monotonic()
    await player.abort()
    assert time.monotonic() - began < 0.1 and device.at("abort") - began < 0.1
    heard = player.played_seconds()
    await asyncio.sleep(0.4)
    assert device.written < RATE * 2 and player.played_seconds() == heard < 0.4
    assert len(device.threads) == 1 and threading.get_ident() not in device.threads


async def test_everything_is_heard_in_order_when_nobody_cuts():
    device = Device()
    player = Player(RATE, open_stream=lambda rate: device)
    player.start()
    for _ in range(4):
        player.feed(b"\1\0" * (RATE // 20))
    await player.finish()
    assert device.written == RATE // 20 * 2 * 4 and [name for name, _ in device.calls][-2:] == ["stop", "close"]
    assert player.got_audio and len(device.threads) == 1


async def test_the_wait_of_the_device_and_a_gap_are_not_counted_as_speech():
    device = Device(latency=0.15)
    player = Player(RATE, open_stream=lambda rate: device)
    player.start()
    player.feed(b"\1\0" * (RATE // 10))
    await asyncio.sleep(0.08)
    assert player.played_seconds() == 0.0            # written, not heard yet
    await asyncio.sleep(0.6)
    assert player.played_seconds() == pytest.approx(0.1, abs=0.02)
    player.feed(b"\1\0" * RATE)
    await asyncio.sleep(0.35)
    assert 0.15 < player.played_seconds() < 0.35     # not 0.9
    await player.abort()


async def test_a_cut_before_the_first_sound_and_a_broken_device():
    player = Player(RATE, open_stream=lambda rate: Device())
    player.start()
    await player.abort()
    player.feed(b"\1\0" * 100)
    assert player.played_seconds() == 0.0
    broken = Player(RATE, open_stream=lambda rate: Device(fail=True))
    broken.start()
    broken.feed(b"\1\0" * 100)
    with pytest.raises(OSError):
        await broken.finish()
    await broken.abort()
    assert BLOCK_S <= 0.02

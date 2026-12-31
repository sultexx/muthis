"""The microphone is open before the key goes down, so the first syllable is there."""

import asyncio
import threading
import time

import pytest

from muthis.v6.microphone import Microphone


class Device:
    """Like the real one: slow to open, quick to start, blocks only while it is started."""
    made: list = []

    def __init__(self, on_block, *, dead=False, broken=False):
        time.sleep(0.2)
        self.on_block, self.dead, self.broken, self.closed, self.starts = on_block, dead, broken, False, 0
        Device.made.append(self)

    def start(self):
        if self.broken:
            raise OSError("pulled out")
        self.starts, self.over = self.starts + 1, threading.Event()
        if not self.dead:
            self.thread = threading.Thread(target=self._sound, args=(self.over,), daemon=True)
            self.thread.start()

    def _sound(self, over):
        while not over.is_set():
            self.on_block(bytes([self.starts, 0]) * 160)
            time.sleep(0.01)

    def stop(self):
        self.over.set()
        if not self.dead:
            self.thread.join()

    def close(self):
        self.closed = True


@pytest.fixture
def named():
    Device.made = []
    return ["Array"]


async def record(mic, seconds=0.5, heard=None):
    mic.start(heard)
    await asyncio.sleep(seconds)
    return await mic.stop()


async def test_the_first_sound_is_there_at_once_and_a_press_costs_the_keyboard_nothing(named):
    mic, came = Microphone(open_stream=Device, name=lambda: named[0]), []
    mic.warm()
    await asyncio.sleep(0.3)
    began = time.monotonic()
    mic.start(lambda block: came.append(time.monotonic() - began))
    assert time.monotonic() - began < 0.01
    await asyncio.sleep(0.45)
    wav = await mic.stop()
    assert came[0] < 0.05 and len(wav) > 44 + 0.35 * 32000 and len(Device.made) == 1


async def test_two_presses_share_the_device_and_never_the_sound(named):
    mic = Microphone(open_stream=Device, name=lambda: named[0])
    first, second = await record(mic, 0.8), await record(mic)
    assert len(Device.made) == 1 and set(first[44::2]) == {1} and set(second[44::2]) == {2}
    mic.start()
    mic.start()                                              # pressed again before the first one was released
    await asyncio.sleep(0.45)
    third = await mic.stop()
    assert len(set(third[44::2])) == 1


async def test_another_headset_is_used_at_the_next_press(named):
    mic = Microphone(open_stream=Device, name=lambda: named[0])
    await record(mic)
    named[0] = "Headset"
    assert len(await record(mic, 0.7)) > 44 and len(Device.made) == 2 and Device.made[0].closed


@pytest.mark.parametrize("how", ["dead", "broken"])
async def test_a_device_that_died_while_it_waited_is_opened_again(named, how):
    mic = Microphone(open_stream=Device, name=lambda: named[0])
    await record(mic)
    setattr(Device.made[0], how, True)
    assert len(await record(mic, 1.1)) > 44 + 0.35 * 32000 and len(Device.made) == 2


async def test_no_microphone_is_none_and_the_next_press_tries_again():
    tries = []

    def nothing(on_block):
        tries.append(1)
        raise OSError
    mic = Microphone(open_stream=nothing, name=lambda: "")
    assert await record(mic, 0.05) is None and await record(mic, 0.05) is None and len(tries) == 4


async def test_a_tap_is_an_empty_recording(named):
    from muthis.mic import BYTES_PER_SECOND
    mic = Microphone(open_stream=Device, name=lambda: named[0])
    mic.warm()
    await asyncio.sleep(0.3)
    assert len(await record(mic, 0.1)) < 44 + 0.35 * BYTES_PER_SECOND

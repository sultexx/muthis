"""What once held the loop, the key or the voice, and must not again."""

import asyncio
import gc
import logging
import time
import weakref

import pytest
from fakes import FakeSession, Rig, fake_eyes

from muthis.v6 import app, ocr
from muthis.v6.ocr import Page
from muthis.v6.screen import Eyes, thumb
from muthis.v6.voice import Voice


async def test_the_sound_stops_before_the_ledger_and_the_console(monkeypatch):
    class Ledger:
        def can_afford(self):
            return True

        def record_turn(self, time_line):
            rig.log.append(("ledger",))
            time.sleep(0.05)                             # a slow disk
    rig = Rig([*["كلام كثير يطول. "] * 40], budget=Ledger(), session={"speed": 1.0})
    FakeSession.hush = lambda self: rig.log.append(("silent", time.monotonic()))
    try:
        await rig.press()
        rig.core.release()
        await rig.until(lambda: rig.sessions[0].started_at)
        began = time.monotonic()
        rig.core.press()
        await rig.until(lambda: any(row[0] == "silent" for row in rig.log))
        names = [row[0] for row in rig.log]
        assert "ledger" not in names[:names.index("silent")] and rig.log[names.index("silent")][1] - began < 0.045
        rig.core.release()
        await rig.core.settle()
        assert ("ledger",) in rig.log, "and it is still written"
    finally:
        del FakeSession.hush


async def test_a_console_that_stands_still_does_not_hold_the_loop():
    class Selected(logging.Handler):
        def emit(self, record):
            time.sleep(0.3)
    root = logging.getLogger()
    before, slow = root.handlers[:], Selected()
    root.handlers[:] = [slow]
    try:
        lines = app.log_in_the_background()
        began = time.monotonic()
        for _ in range(3):
            logging.getLogger("muthis.v6").warning("one line")
        assert time.monotonic() - began < 0.05
        lines.stop()
        assert time.monotonic() - began > 0.8, "and nothing is lost"
    finally:
        root.handlers[:] = before


async def test_a_voice_that_hangs_ends_as_a_caption(monkeypatch):
    from muthis.v6 import voice as module
    monkeypatch.setattr(module, "FEED_LIMIT_S", 0.1)

    class Hangs(FakeSession):
        async def feed(self, text, *, flush=False):
            await asyncio.sleep(60)
    told = []
    voice = Voice(Hangs, on_problem=told.append)
    voice.open()
    await asyncio.wait_for(voice.speak("كلام"), 2)
    await asyncio.wait_for(voice.finish(), 2)
    assert told


async def test_a_film_does_not_pile_up_pages_to_read(monkeypatch):
    from PIL import Image
    alive, most, n = set(), [0], [0]

    async def passes(image, tag, scales, after=0.0):
        me = object()
        alive.add(me)
        most[0] = max(most[0], len(alive))
        try:
            await asyncio.sleep(30)
        finally:
            alive.discard(me)
    monkeypatch.setattr(Page, "_passes", staticmethod(passes))

    def film():
        n[0] += 1
        return thumb(Image.new("RGB", (1280, 720), (n[0] * 60 % 256, 0, 90)))
    eyes = fake_eyes()
    eyes = Eyes(eyes._elements, grab=film)
    first = await eyes.look()
    watching = asyncio.ensure_future(eyes.watch(first, lambda frame: None, every_s=0.02))
    await asyncio.sleep(0.6)
    watching.cancel()
    assert n[0] > 5 and most[0] <= 4, "two languages of the newest picture, and two that are just ending"
    eyes.close()


async def test_a_moving_screen_is_read_when_it_rests_and_one_that_stands_only_once(monkeypatch):
    from PIL import Image

    from muthis.v6 import ocr, screen
    read, n = [], [0]

    async def one(bitmap, tag, scale):
        read.append(bitmap)
        return []
    monkeypatch.setattr(ocr, "_read", one)
    monkeypatch.setattr(ocr, "_bitmap", lambda image, scale: image.getpixel((0, 0))[0])
    monkeypatch.setattr(screen, "RESTS_S", 0.2)

    def film():
        n[0] += 1
        return thumb(Image.new("RGB", (640, 360), (min(n[0], 8) * 30,) * 3))
    eyes = Eyes(fake_eyes()._elements, grab=film)
    first, seen = await eyes.look(), []
    watching = asyncio.ensure_future(eyes.watch(first, seen.append, every_s=0.03))
    await asyncio.sleep(1.5)
    watching.cancel()
    eyes.close()
    assert len(seen) == 7 and set(read) == {30, 240}, "the first picture and the last one"
    assert len(read) == 8, "three passes of English and one of Arabic for each"


async def test_an_address_that_does_not_answer_costs_a_quarter_of_a_second(monkeypatch):
    """The first of the four addresses of OpenAI was silent, and every connection waited 6 s for it."""
    import socket

    import websockets

    from muthis.v6.net import SOON

    async def greet(connection):
        await connection.send("here")
    loop = asyncio.get_running_loop()
    async with websockets.serve(greet, "127.0.0.1", 0) as server:
        port, real = server.sockets[0].getsockname()[1], loop.sock_connect

        async def silent(sock, address):
            await (asyncio.sleep(30) if address[0] == "192.0.2.1" else real(sock, address))

        async def two(host, port, **_):
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, port)) for address in ("192.0.2.1", "127.0.0.1")]
        monkeypatch.setattr(loop, "sock_connect", silent)
        monkeypatch.setattr(loop, "getaddrinfo", two)
        began = loop.time()
        async with websockets.connect(f"ws://service.example:{port}", open_timeout=2, proxy=None, **SOON) as socket_:
            assert await socket_.recv() == "here" and loop.time() - began < 1
        with pytest.raises(TimeoutError):
            await websockets.connect(f"ws://service.example:{port}", open_timeout=1, proxy=None)


def test_every_socket_of_the_program_is_opened_that_way():
    from pathlib import Path

    from muthis import v6
    for file in Path(v6.__file__).parent.rglob("*.py"):
        text = file.read_text(encoding="utf-8")
        assert text.count("ssl=tls()") + text.count('"ssl": tls()') == text.count("**SOON"), file.name


@pytest.mark.parametrize("ending", ["by itself", "cut"])
async def test_a_question_that_is_over_leaves_nothing_in_the_memory(ending):
    """On 31 December the core grew from 100 to 600 MB in thirty minutes: every question stayed, with its pictures, until the collector came."""
    from PIL import Image
    pictures = []

    def grab():
        picture = Image.new("RGB", (1280, 720), (len(pictures) * 40 % 255, 90, 90))         # the screen moves, so it is looked at again
        pictures.append(weakref.ref(picture))
        return thumb(picture)
    rig = Rig(["كلام طويل هنا. " * 20], ["جديد."], ["آخر."], eyes=Eyes(fake_eyes()._elements, grab=grab, read_text=False),
              session={"speed": 1.0 if ending == "cut" else 20.0})
    rig.core.on_done = lambda turn: None                   # the rig keeps every turn, the program none
    gc.collect()
    gc.disable()
    try:
        await rig.press(0.9)
        rig.core.release()
        first = weakref.ref(rig.core.turn)
        await rig.until(lambda: rig.sessions[0].started_at)
        if ending == "by itself":
            await rig.core.settle()
        many = len(pictures)
        for _ in range(2):
            await rig.turn()
        await rig.core.settle()
        assert many >= 2 and not [n for n, picture in enumerate(pictures[:many]) if picture()], "a picture is still held"
        assert first() is None, "the question is still held"
    finally:
        gc.enable()


async def test_the_pictures_for_the_recognition_are_given_back(monkeypatch):
    pytest.importorskip("winrt.windows.media.ocr")
    from PIL import Image
    made, make = [], ocr._bitmap
    monkeypatch.setattr(ocr, "_bitmap", lambda *a: made.append(make(*a)) or made[-1])
    await Page.read(Image.new("RGB", (320, 200), "white")).lines()
    assert [bitmap.pixel_width for bitmap in made] == [0] * 4, "a picture that was given back has no size"

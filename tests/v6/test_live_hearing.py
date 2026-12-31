"""The one connection for his words, and what happens to them when it fails. The service is a stand-in."""

import asyncio
import base64
import json
import time

import pytest

from muthis.v6 import live_hearing
from muthis.v6.hearing import Refused
from muthis.v6.live_hearing import Line, Upsampler

BLOCK = b"\x01\x02" * 800                # 50 ms


class Socket:
    """The transcription service, as its guide describes it."""

    def __init__(self, words=("وين زر الدفع",), *, delay=0.0, mute=False, breaks=False, refuses="", dead=False):
        self.words, self.delay, self.mute, self.breaks, self.refuses, self.dead = list(words), delay, mute, breaks, refuses, dead
        self.sent, self.sound, self.closed, self._out, self.commits = [], b"", False, asyncio.Queue(), 0
        self.say({"type": "session.created"})

    def say(self, event):
        self._out.put_nowait(event)

    async def send(self, raw):
        if self.closed:
            raise ConnectionError
        event = json.loads(raw)
        self.sent.append(event["type"])
        if event["type"] == "session.update":
            self.setup = event["session"]
            self.say({"type": "error", "error": {"code": self.refuses}} if self.refuses else {"type": "session.updated"})
        elif event["type"] == "input_audio_buffer.append":
            self.sound += base64.b64decode(event["audio"])
        elif event["type"] == "input_audio_buffer.clear":
            self.sound = b""
        elif event["type"] == "input_audio_buffer.commit":
            self.commits += 1
            if self.breaks:
                self.closed = True
                self.say(ConnectionError())
            elif not self.mute:
                asyncio.ensure_future(self._answer(f"item_{self.commits}"))

    async def _answer(self, name):
        self.say({"type": "input_audio_buffer.committed", "item_id": name})
        words = self.words.pop(0) if self.words else ""
        await asyncio.sleep(self.delay)
        self.say({"type": "conversation.item.input_audio_transcription.delta", "item_id": name, "delta": words[:4]})
        self.say({"type": "conversation.item.input_audio_transcription.completed", "item_id": name, "transcript": words})

    async def recv(self):
        event = await self._out.get()
        if isinstance(event, Exception):
            raise event
        return json.dumps(event)

    async def ping(self):
        answer = asyncio.get_running_loop().create_future()
        if not self.dead:
            answer.set_result(0.01)
        return answer

    async def close(self):
        self.closed = True


class Upload:
    def __init__(self, words="من التسجيل كامل", delay=0.0):
        self.words, self.delay, self.asked = words, delay, []

    def price(self, wav):
        return 0.001

    async def __call__(self, wav):
        self.asked.append(time.monotonic())
        await asyncio.sleep(self.delay)
        return self.words


def line(*sockets, upload=None):
    left = list(sockets)

    async def connect(url, headers):
        assert "transcription" in url and headers["Authorization"] == "Bearer key"
        made = left.pop(0)
        if isinstance(made, Exception):
            raise made
        return made
    made = Line("key", connect=connect, reserve=upload or Upload())
    made.opened = lambda: len(sockets) - len(left)
    return made


async def ask(made, blocks=10):
    hold = made.hold(asyncio.get_running_loop())
    hold.start()
    for _ in range(blocks):
        hold.push(BLOCK)
        await asyncio.sleep(0)
    released = time.monotonic()
    words = await hold.finish(b"RIFF the whole recording")
    return words, hold, time.monotonic() - released


async def test_two_questions_go_over_one_connection():
    socket, upload = Socket(["وين زر الدفع", "وش الغلط هنا"]), Upload()
    made = line(socket, upload=upload)
    await made.warm()
    first, hold, _ = await ask(made)
    assert first == "وين زر الدفع" and hold.cost_usd > 0 and hold.partial == "وين "
    assert abs(len(socket.sound) - 10 * len(BLOCK) * 1.5) <= 40, "16 kHz went out as 24 kHz, all of it"
    second, _, _ = await ask(made)
    assert second == "وش الغلط هنا" and made.opened() == 1 and upload.asked == []
    said = socket.setup["audio"]["input"]
    assert said["turn_detection"] is None and said["format"]["rate"] == 24000 and "VS Code" in said["transcription"]["keywords"]
    await made.aclose()
    assert socket.closed


@pytest.mark.parametrize("socket", [Socket(breaks=True), Socket(refuses="insufficient_quota"), ConnectionError("no network")], ids=["breaks", "refused", "no network"])
async def test_a_connection_that_fails_costs_no_word_and_no_wait(socket):
    upload = Upload()
    words, hold, took = await ask(line(socket, upload=upload))
    assert words == "من التسجيل كامل" and len(upload.asked) == 1 and took < 0.3 and hold.model == "gpt-transcribe"


async def test_a_silent_connection_gets_the_upload_beside_it(monkeypatch):
    monkeypatch.setattr(live_hearing, "PATIENCE_S", 0.05)
    made = line(Socket(mute=True))
    await made.warm()
    words, _, took = await ask(made)
    assert words == "من التسجيل كامل" and took < 0.3
    slow = line(Socket(["الأسرع"], delay=0.1), upload=Upload(delay=5))
    await slow.warm()
    assert (await ask(slow))[0] == "الأسرع", "the first words win, whoever brings them"


async def test_a_connection_that_died_in_the_sleep_is_found_at_key_down(monkeypatch):
    monkeypatch.setattr(live_hearing, "ALIVE_S", 0.05)
    dead, fresh, upload = Socket(dead=True), Socket(["سمعتك"]), Upload()
    made = line(dead, fresh, upload=upload)
    await made.warm()
    hold = made.hold(asyncio.get_running_loop())
    hold.start()
    hold.push(BLOCK * 10)
    await asyncio.sleep(0.15)
    assert await hold.finish(b"RIFF") == "سمعتك" and upload.asked == [] and len(fresh.sound) > len(BLOCK) * 14


async def test_a_key_that_was_refused_is_not_asked_at_every_press():
    made = line(Socket(refuses="invalid_api_key"))
    await ask(made)
    await ask(made)
    assert made.opened() == 1


async def test_an_empty_answer_is_asked_once_more():
    made = line(Socket([""]), upload=Upload("كلام خافت"))
    await made.warm()
    assert (await ask(made))[0] == "كلام خافت"
    quiet = line(Socket([""]), upload=Upload(""))
    await quiet.warm()
    assert (await ask(quiet))[0] == ""


async def test_a_cut_question_never_gives_its_words_to_the_next_one():
    socket = Socket(["القديم", "الجديد"], delay=0.05)
    made = line(socket)
    await made.warm()
    old = made.hold(asyncio.get_running_loop())
    old.start()
    old.push(BLOCK * 10)
    waiting = asyncio.ensure_future(old.finish(b"RIFF"))
    await asyncio.sleep(0.02)
    await asyncio.gather(old.abort(), return_exceptions=True)
    waiting.cancel()
    assert (await ask(made))[0] == "الجديد"


async def test_both_ways_fail_is_an_error_and_not_silence():
    class Broken(Upload):
        async def __call__(self, wav):
            raise RuntimeError("503")
    with pytest.raises((RuntimeError, Refused)):
        await ask(line(ConnectionError(), upload=Broken()))


def test_the_sound_keeps_its_shape_at_the_new_rate():
    np = pytest.importorskip("numpy")
    at = np.arange(16000) / 16000
    voice = (8000 * np.sin(2 * np.pi * 440 * at) + 4000 * np.sin(2 * np.pi * 3000 * at)).astype("<i2").tobytes()
    up, out = Upsampler(), b""
    for i in range(0, len(voice), 1154):                 # blocks of any even length
        out += up.push(voice[i:i + 1154])
    out += up.push(b"", last=True)
    got, at = np.frombuffer(out, "<i2").astype(float), np.arange(24000) / 24000
    want = 8000 * np.sin(2 * np.pi * 440 * at) + 4000 * np.sin(2 * np.pi * 3000 * at)
    n = min(len(got), len(want))
    assert abs(n - 24000) < 16 and np.abs(got[100:n - 100] - want[100:n - 100]).max() < 300

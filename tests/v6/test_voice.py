"""The voice: order of the audio, words really heard, and nothing after an abort. And hearing: no lost words."""

import asyncio
import base64
import json

import pytest
from fakes import FakeSession

from muthis.v6.hearing import NoCredit, Transcriber
from muthis.v6.voice import BYTES_PER_S, TimedSession, Voice


def voice(**session):
    made, said = [], []

    def make(on_times):
        made.append(FakeSession(on_times, **session))
        return made[-1]
    v = Voice(make, on_say=lambda s, at, dur: said.append((s.id, s.text, at, dur)))
    return v, made, said


async def test_sentences_play_in_order_and_captions_keep_the_digits():
    v, made, said = voice()
    v.open()
    for text in ("عندك 3 ملفات.", "احذف الثاني.", "وخلاص."):
        await v.speak(text)
    await v.finish()
    assert [t for t, _ in made[0].fed] == ["عندك ثلاث ملفات.", "احذف الثاني.", "وخلاص."]
    assert [s[1] for s in said] == ["عندك 3 ملفات.", "احذف الثاني.", "وخلاص."]
    starts = [s[2] for s in said]
    assert starts == sorted(starts) and all(a[2] + a[3] <= b[2] + 40 for a, b in zip(said, said[1:]))


async def test_words_written_before_the_socket_opened_are_not_lost():
    v, made, _ = voice(open_delay=0.2)
    v.open()
    await v.speak("أول كلمة.")
    await v.finish()
    assert made[0].fed == [("أول كلمة.", False)]


async def test_heard_text_grows_with_the_sound():
    v, _, _ = voice(speed=2.0)
    v.open()
    assert v.heard_text() == ""
    await v.speak("هذي جملة فيها كلام كثير نقدر نقطعه في النص بسهولة.")
    await asyncio.sleep(0.8)
    part = v.heard_text()
    await v.abort()
    assert 0 < len(part.split()) < 10 and "هذي جملة فيها كلام كثير نقدر نقطعه في النص بسهولة.".startswith(part)
    await asyncio.sleep(0.2)
    assert v.heard_text() == part, "the words heard do not grow after the cut"


async def test_an_aborted_voice_takes_nothing_more():
    v, made, said = voice()
    v.open()
    await v.speak("كلام.")
    await v.abort()
    count = len(said)
    assert await v.speak("كلام متأخر.") is None and len(made[0].fed) == 1
    await asyncio.sleep(0.1)
    assert len(said) == count


async def test_a_voice_cut_while_connecting_never_opens_later():
    v, made, _ = voice(open_delay=0.2)
    v.open()
    await v.abort()
    await asyncio.sleep(0.3)
    assert made[0].aborted and made[0].fed == []


class TtsSocket:
    """Answers like the provider: chunks of audio with times counted from the start."""

    def __init__(self):
        self.out, self.ms = asyncio.Queue(), 0
        self.sent = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        pass

    async def send(self, raw):
        message = json.loads(raw)
        self.sent.append(message)
        text = message.get("text", "")
        if text.strip():
            size = len(text)
            starts = [self.ms + i * 50 for i in range(size)]
            self.ms += size * 50
            pcm = b"\0" * (size * 50 * BYTES_PER_S // 1000)
            await self.out.put(json.dumps({"audio": base64.b64encode(pcm).decode(), "alignment": {
                "chars": list(text), "charStartTimesMs": starts, "charDurationsMs": [50] * size}}))
        elif text == "":
            await self.out.put(json.dumps({"isFinal": True}))

    async def recv(self):
        return await self.out.get()

    async def close(self):
        pass


class QuietPlayer:
    def __init__(self, *a, **k):
        self.bytes = 0

    def start(self): pass

    def feed(self, pcm): self.bytes += len(pcm)

    def played_seconds(self): return self.bytes / BYTES_PER_S

    async def drain(self): pass

    async def finish(self): pass

    async def abort(self): pass

    def __getattr__(self, name): return lambda *a, **k: None


async def test_the_times_of_the_provider_are_used():
    times = []

    session = TimedSession(on_times=lambda c, s, d: times.append((c, s, d)), api_key="k", voice_id="v",
                           model_id="m", ws_connect=lambda *a, **k: TtsSocket(), player_factory=QuietPlayer)
    await session.open()
    await session.feed("أهلا يا سلطان.", flush=True)
    await asyncio.sleep(0.1)
    await session.abort()
    assert "sync_alignment=true" in session._uri
    assert times and times[0][1][0] == 0 and times[0][1] == sorted(times[0][1])


async def test_the_sound_stops_before_the_provider_is_told():
    """Closing the connection took 1.8 s in the first live run, and the voice went on meanwhile."""
    order = []

    class SlowGoodbye(TtsSocket):
        async def __aexit__(self, *a):
            await asyncio.sleep(0.3)
            order.append("connection")

    class Loud(QuietPlayer):
        async def abort(self):
            order.append("sound")
    session = TimedSession(on_times=lambda *a: None, api_key="k", voice_id="v", model_id="m",
                           ws_connect=lambda *a, **k: SlowGoodbye(), player_factory=Loud)
    await session.open()
    await session.feed("أهلا يا سلطان.", flush=True)
    await session.abort()
    assert order[0] == "sound" and "connection" in order


# ── hearing ──

class SttSocket:
    def __init__(self, model, plan):
        self.model, self.plan, self.out, self.audio = model, plan, asyncio.Queue(), b""

    async def __aenter__(self):
        if self.plan == "refuse":
            raise ConnectionError
        return self

    async def __aexit__(self, *a):
        pass

    async def send(self, raw):
        message = json.loads(raw)
        self.audio += base64.b64decode(message["audio_base_64"])
        if self.plan == "break" and len(self.audio) > 3000:
            await self.out.put(json.dumps({"message_type": "error", "error": "x"}))
        if message["commit"] and self.plan == "ok":
            await self.out.put(json.dumps({"message_type": "committed_transcript", "text": f" {self.model} "}))

    async def recv(self):
        return await self.out.get()


@pytest.mark.parametrize("plans, expected", [
    (("ok",), "scribe_v3_live"), (("refuse", "ok"), "scribe_v2_realtime"), (("break", "ok"), "scribe_v2_realtime"),
    (("refuse", "refuse"), "whole recording"), (("break", "break"), "whole recording")])
async def test_a_broken_stream_never_loses_what_he_said(plans, expected):
    sockets, left = [], list(plans)

    def connect(url, headers):
        sockets.append(SttSocket(url.split("model_id=")[1].split("&")[0], left.pop(0)))
        return sockets[-1]

    async def batch(wav):
        return "whole recording"
    t = Transcriber(asyncio.get_running_loop(), "key", connect=connect, batch=batch)
    t.start()
    sound = bytes(range(1, 251)) * 64
    for i in range(0, len(sound), 2000):
        t.push(sound[i:i + 2000])
        await asyncio.sleep(0.005)
    assert await t.finish(b"RIFF") == expected
    if expected.startswith("scribe"):
        assert sockets[-1].audio.rstrip(b"\0") == sound, "the second model hears the recording from its start"


async def test_an_empty_account_is_named_and_the_other_ways_are_not_tried():
    """The messages of the provider on 30 December 2026, when the credits had run out."""
    asked = []

    class Empty(SttSocket):
        async def __aenter__(self):
            asked.append(self.model)
            await self.out.put(json.dumps({"message_type": "session_started"}))
            await self.out.put(json.dumps({"message_type": "quota_exceeded", "error": "You have exceeded your quota."}))
            return self

    async def batch(wav):
        asked.append("batch")
        return ""
    t = Transcriber(asyncio.get_running_loop(), "key", batch=batch,
                    connect=lambda url, headers: Empty(url.split("model_id=")[1].split("&")[0], "empty"))
    t.start()
    t.push(b"\1\0" * 4000)
    await asyncio.sleep(0.02)
    with pytest.raises(NoCredit):
        await t.finish(b"RIFF")
    assert asked == ["scribe_v3_live"]


async def test_the_key_goes_in_a_header_and_never_in_the_address():
    seen = []

    def connect(url, headers):
        seen.append((url, headers))
        return SttSocket("m", "ok")
    t = Transcriber(asyncio.get_running_loop(), "SENTINEL", connect=connect)
    t.start()
    await t.finish()
    assert "SENTINEL" not in seen[0][0] and seen[0][1] == {"xi-api-key": "SENTINEL"}

"""He can try it by hand: the stage comes and goes, and hearing and speaking go on without ElevenLabs."""

import asyncio
import io
import json
import wave
from types import SimpleNamespace as Bag

import pytest
from fakes import FakeSession, Recorder, Rig

from muthis.v6 import contract, health, stage_process
from muthis.v6.hearing import NoCredit, OpenAIEars, Transcriber
from muthis.v6.hub import Hub
from muthis.v6.stage_process import RESTARTS, StageProcess
from muthis.v6.stage_server import StageServer
from muthis.v6.voice import Voice
from muthis.v6.windows_voice import RATE, WindowsSession, without_tail


def recording(seconds=6.0):
    out = io.BytesIO()
    with wave.open(out, "wb") as sound:
        sound.setnchannels(1), sound.setsampwidth(2), sound.setframerate(16000)
        sound.writeframes(b"\1\0" * int(16000 * seconds))
    return out.getvalue()


# ── the stage process ──

class Process:
    def __init__(self, code=None):
        self.returncode, self.over, self.pid = None, asyncio.Event(), 1
        if code is not None:
            self.end(code)

    def end(self, code):
        self.returncode = code
        self.over.set()

    async def wait(self):
        await self.over.wait()
        return self.returncode

    def terminate(self):
        self.end(15)


async def started(codes, tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "SENTINEL")
    seen, made = [], []

    async def spawn(folder, env):
        seen.append(env)
        made.append(Process(codes.pop(0) if codes else None))
        return made[-1]
    server = StageServer(Hub())
    await server.start()
    stage = StageProcess(server, tmp_path, start=spawn, pause_s=0.01)
    stage.start()
    return server, stage, seen, made


async def test_a_stage_that_breaks_comes_back_with_a_new_address_and_at_most_three_times(tmp_path, monkeypatch):
    server, stage, seen, _ = await started([1, 1, 1, 1, 1, 1], tmp_path, monkeypatch)
    await asyncio.wait_for(stage._watch, 3)
    assert len(seen) == 1 + RESTARTS == 4
    addresses = [env[stage_process.ENV_URL] for env in seen]
    assert len(set(addresses)) == 4 and all(a.startswith("ws://127.0.0.1:") for a in addresses)
    assert not any("SENTINEL" in str(env) for env in seen), "the stage needs no key"
    await server.close()


async def test_a_stage_that_stood_for_a_while_may_break_again_and_again(tmp_path, monkeypatch):
    server, stage, seen, made = await started([], tmp_path, monkeypatch)
    stage._stood = 0.02
    for n in range(1, 7):                                    # six times in half an hour
        await asyncio.sleep(0.1)
        assert len(made) == n
        made[-1].end(1)
    await asyncio.sleep(0.1)
    assert len(seen) == 7
    await stage.close()
    await server.close()


async def test_a_stage_he_closed_from_the_tray_stays_closed_and_one_that_lost_us_does_not(tmp_path, monkeypatch):
    import time
    for ago, again in ((0.1, 1), (5.0, 2)):
        server, stage, seen, made = await started([], tmp_path, monkeypatch)
        await asyncio.sleep(0.03)
        server.left_at = time.monotonic() - ago
        made[0].end(0)
        await asyncio.sleep(0.15)
        assert len(seen) == again
        await stage.close()
        await server.close()


async def test_the_stage_ends_with_the_core(tmp_path, monkeypatch):
    server, stage, _, made = await started([], tmp_path, monkeypatch)
    await asyncio.sleep(0.03)
    await stage.close()
    assert made[0].returncode is not None and stage._watch.done()
    await server.close()


async def test_the_address_is_never_written_anywhere(tmp_path, monkeypatch, capsys, caplog):
    caplog.set_level("DEBUG")
    server, stage, seen, _ = await started([1, 1, 1, 1], tmp_path, monkeypatch)
    await asyncio.wait_for(stage._watch, 3)
    out = "".join(capsys.readouterr()) + caplog.text
    assert not any(env[stage_process.ENV_URL].split("token=")[1] in out for env in seen)
    await server.close()


def test_the_overlay_draws_only_while_no_stage_is_connected():
    hub, overlay, stage = Hub(), Recorder(), Recorder()
    hub.add(overlay, reserve=True)
    hub.begin(1, cancelled=False)
    hub.send(1, "heard", text="وين الحفظ")
    assert overlay.names() == ["turn.start", "heard"]
    hub.add(stage, stage=True)
    assert overlay.names()[-1] == "turn.cancel"
    count = len(overlay.got)
    hub.send(1, "mark", id=1, kind="circle", box=[1, 2, 3, 4])
    assert len(overlay.got) == count and stage.names() == ["mark"]
    hub.remove(stage, stage=True)
    assert overlay.of("mark") == [{"id": 1, "kind": "circle", "box": [1, 2, 3, 4]}], "the answer goes on where it was"


async def test_the_stage_hears_how_loud_he_is_at_most_ten_times_a_second():
    import math

    from muthis.v6.turn import loudness
    rig = Rig(["تمام."])
    await rig.turn()
    levels = [f for f in rig.stage.of("state") if "level" in f]
    assert levels and all(f["value"] == "listening" and 0 <= f["level"] <= 1 for f in levels) and len(levels) <= 5
    assert "level" not in rig.stage.of("state")[-1] and "level" not in dict(rig.hub.full_state())["state"]
    voice = [int(6000 * math.sin(i / 8)) for i in range(1600)]
    loud = loudness(b"".join(v.to_bytes(2, "little", signed=True) for v in voice))
    assert loudness(b"") == loudness(b"\0" * 640) == 0 < loudness(b"\0\x02" * 320) < loud < 1


# ── hearing without ElevenLabs ──

class Socket:
    def __init__(self, plan):
        self.plan, self.out = plan, asyncio.Queue()

    async def __aenter__(self):
        if self.plan == "refuse":
            raise ConnectionError
        if self.plan == "empty":
            await self.out.put(json.dumps({"message_type": "quota_exceeded", "error": "x"}))
        return self

    async def __aexit__(self, *a):
        pass

    async def send(self, raw):
        pass

    async def recv(self):
        return await self.out.get()


class Ears:
    """The transcriptions of OpenAI, without OpenAI."""

    def __init__(self):
        self.asked, self.warmed = [], 0
        self.audio = Bag(transcriptions=Bag(create=self.create))
        self.models = Bag(retrieve=self.retrieve)

    async def retrieve(self, name):
        self.warmed += 1

    async def create(self, **request):
        self.asked.append(request)
        return Bag(text=" وين زر الحفظ؟ ")


@pytest.mark.parametrize("plan", ["empty", "refuse", "silent"])
async def test_when_elevenlabs_has_no_credit_refuses_or_is_silent_the_recording_goes_to_openai(plan, monkeypatch):
    monkeypatch.setattr("muthis.v6.hearing.COMMIT_LIMIT_S", 0.1)
    service, opened = Ears(), []

    def connect(url, headers):
        opened.append(Socket(plan))
        return opened[-1]
    t = Transcriber(asyncio.get_running_loop(), "key", connect=connect, reserve=OpenAIEars("k", client=service))
    t.start()
    t.push(b"\1\0" * 8000)
    await asyncio.sleep(0.05)
    assert await t.finish(recording()) == "وين زر الحفظ؟"
    request, = service.asked
    assert request["model"] == "gpt-transcribe" and request["languages"] == ["ar"] and "ESP32" in request["keywords"]
    assert t.cost_usd == pytest.approx(0.00045) and t.model == "gpt-transcribe"
    assert len(opened) == {"empty": 1, "refuse": 2, "silent": 1}[plan], "he waits, so nothing slow is tried twice"
    assert service.warmed == (plan != "silent"), "the connection opens while he is still talking"


async def test_without_a_reserve_an_empty_account_is_still_named():
    t = Transcriber(asyncio.get_running_loop(), "key", connect=lambda *a: Socket("empty"))
    t.start()
    with pytest.raises(NoCredit):
        await t.finish(recording())


# ── speaking without ElevenLabs ──

class Refuses(FakeSession):
    """Opens, takes the words and says that the account is empty, a moment later."""
    error = None

    async def feed(self, text, *, flush=False):
        self.fed.append((text, flush))
        asyncio.get_running_loop().call_later(0.02, self.refuse)

    def refuse(self):
        self.error = RuntimeError("quota_exceeded")

    async def close(self):
        while not self.error and not self.aborted:
            await asyncio.sleep(0.005)
        raise RuntimeError("no audio")


@pytest.mark.parametrize("late", [0.0, 0.1])
async def test_a_refused_voice_is_replaced_and_every_sentence_is_said_once_from_the_start(late):
    first, second, said, why = [], [], [], []

    def real(on_times):
        first.append(Refuses(on_times))
        return first[-1]

    def reserve(on_times):
        second.append(FakeSession(on_times))
        return second[-1]
    v = Voice(real, reserve=reserve, on_say=lambda s, at, dur: said.append((s.id, at)), on_refused=why.append)
    v.open()
    for text in ("أول جملة.", "ثاني جملة.", "ثالث جملة."):
        await v.speak(text)
        await asyncio.sleep(late)
    await v.finish()
    assert [t for t, _ in second[0].fed] == ["أول جملة.", "ثاني جملة.", "ثالث جملة."]
    assert [i for i, _ in said] == [1, 2, 3] and [at for _, at in said] == sorted(at for _, at in said)
    assert not v.failed and len(why) == 1 and first[0].aborted


async def test_a_voice_that_broke_after_the_first_word_is_not_said_twice():
    made = []

    class Breaks(FakeSession):
        async def close(self):
            await asyncio.sleep(0.05)
            raise RuntimeError("broken")
    problems = []
    v = Voice(lambda t: Breaks(t), reserve=lambda t: made.append(1), on_problem=problems.append)
    v.open()
    await v.speak("كلام انسمع.")
    await v.finish()
    assert made == [] and problems, "the rest is shown as a caption"


async def test_f9_silences_the_reserve_and_its_marks_and_captions_keep_their_times():
    made = []

    class Quiet:
        def __init__(self):
            self.pcm, self.stopped = b"", False
            made.append(self)

        def start(self): pass

        def feed(self, pcm): self.pcm += pcm

        def played_seconds(self): return len(self.pcm) / 2 / RATE

        async def finish(self): pass

        async def abort(self): self.stopped = True

    async def say(text, pace):
        return b"\x10\x10" * RATE + b"\0\0" * RATE                    # one second of sound, one of silence
    said = []
    v = Voice(lambda t: WindowsSession(on_times=t, player_factory=Quiet, say=say),
              on_say=lambda s, at, dur: said.append((s.text, at, dur)))
    v.open()
    await v.speak("أول جملة.")
    await v.speak("ثاني جملة.")
    await asyncio.sleep(0.1)
    assert [text for text, _, _ in said] == ["أول جملة.", "ثاني جملة."]
    assert said[0][1] == 0 and 1100 <= said[1][1] <= 1250, "the long silence after a sentence is cut"
    await v.abort()
    assert made[0].stopped
    size = len(made[0].pcm)
    await v.speak("متأخر.")
    assert len(made[0].pcm) == size


def test_only_the_tail_of_silence_is_cut():
    assert without_tail(b"\0\0" * 50) == b"\0\0" * 50 and without_tail(b"") == b""
    assert len(without_tail(b"\x10\x10" * 10 + b"\0\0" * RATE)) == 2 * (10 + int(0.18 * RATE))


# ── health ──

def answers(status, data=None):
    async def get(url, headers):
        return status, data
    return get


async def test_health_is_sent_after_a_real_check_and_again_after_sync():
    hub, stage = Hub(), Recorder()
    hub.add(stage)

    async def works():
        return True, "جاهز."

    async def hangs():
        raise TimeoutError
    checks = health.Health(lambda **row: hub.send(hub.live, "health", **row), {"docker": works, "search": hangs}, clock=lambda: 1798614000)
    assert stage.of("health") == []
    await checks.check()
    rows = {m["service"]: m for m in stage.of("health")}
    assert rows["docker"] == {"service": "docker", "ok": True, "checked_ms": 1798614000000, "hint": "جاهز."}
    assert rows["search"]["ok"] is False
    assert [f for t, f in hub.full_state() if t == "health"] == list(hub.health.values())


async def test_the_hint_of_the_voice_says_how_many_credits_are_left():
    data = {"character_count": 61710, "character_limit": 61710, "next_character_count_reset_unix": 1800170206}
    empty = health.Credits(answers(200, data))
    ok, hint = await empty()
    assert not ok and empty.gone and "باقي 0 من 61,710" in hint and "17 يناير" in hint
    some = health.Credits(answers(200, {**data, "character_count": 1710}))
    ok, hint = await some()
    assert ok and not some.gone and "باقي 60,000" in hint
    assert (await health.Credits(answers(401))())[0] is False
    assert len(contract.plain_text(hint)) <= 120


@pytest.mark.parametrize("code, found, hint", [(0, "2c941e860699", health.READY), (0, "", health.NO_IMAGE), (1, "", health.DOCKER_CLOSED)])
async def test_docker_works_only_when_the_engine_runs_and_the_image_is_there(code, found, hint):
    async def ask(*command):
        return code, found
    assert await health.docker(ask) == (hint == health.READY, hint)


async def test_only_the_voice_setting_changes_the_voice_and_the_pen_does_not():
    hub = Hub()
    hub.receive(contract.Message("pace", {"value": 1.9}))
    assert hub.voice == 1.0
    raw = '{"v":1,"turn":0,"seq":1,"t":"setting","key":"voice","value":3}'
    hub.receive(contract.unpack(raw))
    assert hub.voice == 1.2
    with pytest.raises(contract.Bad):
        contract.unpack(raw.replace("voice", "corner"))


# ── he hears nothing of ElevenLabs, and still gets a whole turn ──

async def test_a_whole_turn_without_elevenlabs(monkeypatch):
    rig = Rig(["[[circle e1]] زر الحفظ فوق يسار."])
    reserve = []

    def make_voice(**callbacks):
        def second(on_times):
            reserve.append(FakeSession(on_times))
            return reserve[-1]
        return Voice(lambda t: Refuses(t), reserve=second, **callbacks)
    rig.core.make_voice = make_voice
    await rig.turn()
    assert [t for t, _ in reserve[0].fed] == ["زر الحفظ فوق يسار."]
    assert rig.stage.of("mark") and rig.stage.of("say")[-1]["id"] == 1, "a caption with a time, not the one for a lost voice"
    assert rig.core.memory.last().answered == "زر الحفظ فوق يسار."

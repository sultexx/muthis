"""Drives the real v6 core with recorded clips, one held F9 at a time, and prints one line of times for each turn.

    python scripts/v6_voice.py free pointing search cut            one turn of each kind, silent stand-in voice
    python scripts/v6_voice.py free pointing --times 20 --voice real --model gpt-6-luna/none
    python scripts/v6_voice.py --estimate free pointing search --times 20
    python scripts/v6_voice.py web page run bug read document look nofile      every tool once, for real

The first five kinds are Sultan's recorded clips. The others are spoken by the Arabic voice of Windows into a clip,
once, and then go the same way: the real transcriber hears them. Their files are made here (`muthis_v6_race/demo`).

What is real: the transcriber, the model, the tools, the timing and, with `--voice real`, the ElevenLabs voice and
the speakers. The microphone is a clip played at its own speed. The screen is a generated page (`race_screens.py`),
never the user's own: `--screen still` hands its picture to the core, `--screen live` shows it full screen in a
private Edge window, so that the capture, the element tree and the text recognition run for real.

The stand-in voice waits as long as the real one did before its first sound (`--first-sound`), then plays silence at the
measured speed. Every line and every record says which voice was used.

Clips and records stay in `~/Desktop/muthis_voice`, outside the public repository. The script has its own spending
limit and leaves the daily ledger alone. It never attaches the durable log.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import hashlib
import json
import logging
import os
import random
import statistics
import subprocess
import sys
import time
import wave
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO / "src"), str(REPO / "scripts")]

from dotenv import load_dotenv  # noqa: E402
from PIL import Image  # noqa: E402

import race_screens  # noqa: E402
from muthis.v6 import app, vendors  # noqa: E402
from muthis.v6.elements import Element, ElementReader, RawTree  # noqa: E402
from muthis.v6 import contract  # noqa: E402
from muthis.v6.memory import Memory  # noqa: E402
from muthis.v6.player import Player  # noqa: E402
from muthis.v6.screen import Eyes, thumb  # noqa: E402
from muthis.v6.voice import CHARS_PER_S, TimedSession, Voice  # noqa: E402
from muthis.voice_probe import ClipStreamFactory, clip_refusal, read_clip  # noqa: E402

HOME = Path.home() / "Desktop" / "muthis_voice"
RESULTS = HOME / "results" / "v6"
SCREENS = Path.home() / "Desktop" / "muthis_v6_race" / "screens"
DEMO = SCREENS.parent / "demo"
ROLES = {"menu item": "menu", "item": "item", "row": "row", "switch": "switch"}

# kind -> the clip, the page that is on the screen, the box that a correct mark hits
KINDS = {
    "free": ("b0_toolfree.wav", "form2", ""),
    "pointing": ("b0_pointing.wav", "form4", "save"),
    "code": ("b0_code.wav", "code1", ""),
    "search": ("b0_search.wav", "form2", ""),
    "cut": ("b0_code.wav", "code1", ""),
    # every tool once; «...» is spoken by the Windows voice
    "web": ("«وش آخر إصدار من نظام تشغيل راسبيري باي؟ دوّر عليه في النت.»", "form2", ""),
    "page": ("«دوّر عن الجديد في بايثون ثلاثة خمسة عشر، وافتح الصفحة الرسمية، وقل لي أهم شي فيها.»", "form2", ""),
    "run": ("«اكتب كود بايثون يحسب كم عدد أولي تحت عشرة آلاف، وشغّله، وقل لي الجواب.»", "form2", ""),
    "bug": ("«شغّل الملف المفتوح قدامي، وقل لي وش صار.»", "code1", ""),
    "read": ("«اقرا الملف المفتوح كامل، وقل لي كم دالة فيه.»", "robot", ""),
    "document": ("«وش يقول المستند المفتوح عن مدة الضمان؟»", "guide", ""),
    "look": ("«خذ لقطة جديدة للشاشة الحين، وقل لي وش العنوان المكتوب فيها.»", "form2", ""),
    # five generated screens for tests/v6/messages
    "settings": ("«وين أطفّي الإشعارات كلها؟»", "set4", "row_all"),
    "files": ("«أشّر لي على آخر فاتورة نزلت.»", "file4", "f4"),
    "cutdash": ("«اشرح لي بالتفصيل كل شي ظاهر في هذه الصفحة، خذ وقتك.»", "dash2", ""),
    "nofile": ("«دوّر في جهازي على ملف اسمه خطة الرحلة، واقرا لي وش فيه.»", "form2", ""),
}
# Counted together in the table.
GROUPS = {"settings": "pointing", "files": "pointing", "web": "search"}
# The file in front of him, in the window title, for the kinds that work on a file.
OPEN_FILES = {"bug": "area.py", "read": "robot.py", "document": "guide.pdf"}
# USD for one turn, for the estimate printed before a run: measured on 29 December 2026, rounded up.
EXPECTED = {"free": 0.005, "pointing": 0.005, "code": 0.007, "search": 0.025, "cut": 0.007}


class Limit:
    """This run's own purse, in the place of the daily ledger."""

    def __init__(self, usd: float) -> None:
        self.usd, self.spent = usd, 0.0

    def can_afford(self) -> bool:
        return self.spent < self.usd

    def record_turn(self, row: Any) -> None:
        self.spent += row.cost_usd


class KeepingPlayer(Player):
    """The product's player. It also keeps what it was given, so that a turn can be heard again."""

    def __init__(self, rate: int) -> None:
        super().__init__(rate)
        self.kept = bytearray()

    def feed(self, pcm: bytes) -> None:
        self.kept += pcm
        super().feed(pcm)


class RealVoice(TimedSession):
    """The product's session. It only notes when the sound stopped after a cut."""
    silent_at: Optional[float] = None

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(player_factory=lambda: KeepingPlayer(22050), **kwargs)

    async def abort(self) -> None:
        await super().abort()
        self.silent_at = self.silent_at or time.monotonic()


class StandInEars:
    """The words that the real transcriber wrote for the same clip before, after its measured wait."""
    model, words = "stand-in", ""

    def push(self, pcm: bytes) -> None:
        pass

    def start(self) -> None:
        pass

    async def finish(self, wav: Any = None) -> str:
        await asyncio.sleep(random.choice((0.41, 0.42, 0.42, 0.43, 0.46)))
        return self.words

    async def abort(self) -> None:
        pass


def heard_before() -> dict[str, str]:
    found = {}
    for path in sorted(RESULTS.glob("*.json")):
        for turn in json.loads(path.read_text(encoding="utf-8"))["turns"]:
            if turn.get("heard"):
                found[turn["kind"]] = turn["heard"]
    return found


DIGIT_S = 0.85                   # "3.15.3" is a long word: fitted on 13 answers of the real voice, 30 December 2026


class StandInVoice:
    """Silence with the times of a real voice. It costs nothing."""

    def __init__(self, on_times: Any, first_sound: list[float]) -> None:
        self._on_times, self._first = on_times, random.choice(first_sound)
        self._started: Optional[float] = None
        self._audio_s, self._stopped, self.silent_at = 0.0, None, None

    async def open(self) -> None:
        await asyncio.sleep(0.4)

    async def feed(self, text: str, *, flush: bool = False) -> None:
        now = time.monotonic()
        self._started = self._started or now + self._first
        self._audio_s = max(self._audio_s, now - self._started)
        length = [DIGIT_S if char.isdigit() else 1 / CHARS_PER_S for char in text]
        base = self._audio_s * 1000
        starts = [int(base + 1000 * sum(length[:i])) for i in range(len(text))]
        self._on_times(list(text), starts, [int(1000 * one) for one in length])
        self._audio_s += sum(length)

    def played_seconds(self) -> float:
        if self._started is None:
            return 0.0
        return max(0.0, min((self._stopped or time.monotonic()) - self._started, self._audio_s))

    async def close(self) -> None:
        while self._started is not None and self._stopped is None and self.played_seconds() < self._audio_s:
            await asyncio.sleep(0.01)

    async def abort(self) -> None:
        self._stopped = self.silent_at = self._stopped or time.monotonic()


_SAY = """
$null=[Windows.Media.SpeechSynthesis.SpeechSynthesizer,Windows.Media.SpeechSynthesis,ContentType=WindowsRuntime]
$null=[Windows.Storage.Streams.DataReader,Windows.Storage.Streams,ContentType=WindowsRuntime]
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$wait=([System.WindowsRuntimeSystemExtensions].GetMethods()|?{$_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'})[0]
function Get-Done($op,$type){$t=$wait.MakeGenericMethod($type).Invoke($null,@($op));$t.Wait();$t.Result}
$s=New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer
$s.Voice=[Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices|?{$_.Language -like 'ar*'}|select -First 1
$text=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('TEXT'))
$stream=Get-Done ($s.SynthesizeTextToStreamAsync($text)) ([Windows.Media.SpeechSynthesis.SpeechSynthesisStream])
$reader=New-Object Windows.Storage.Streams.DataReader($stream.GetInputStreamAt(0))
$null=Get-Done ($reader.LoadAsync([uint32]$stream.Size)) ([uint32])
$bytes=New-Object byte[] $stream.Size;$reader.ReadBytes($bytes);[IO.File]::WriteAllBytes('OUT',$bytes)
"""


def clip_for(kind: str) -> Path:
    """The recorded clip, or the request spoken once by the Arabic voice of Windows, at 16 kHz."""
    source = KINDS[kind][0]
    if not source.startswith("«"):
        return HOME / source
    return spoken_clip(source.strip("«»"), kind)


def spoken_clip(text: str, name: str) -> Path:
    path = HOME / "spoken" / f"{name}_{hashlib.sha1(text.encode()).hexdigest()[:8]}.wav"
    if not path.is_file():
        import numpy as np
        path.parent.mkdir(parents=True, exist_ok=True)
        raw = path.with_suffix(".raw.wav")
        script = _SAY.replace("TEXT", base64.b64encode(text.encode()).decode()).replace("OUT", str(raw))
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand",
                        base64.b64encode(script.encode("utf-16-le")).decode()], check=True, capture_output=True, timeout=40)
        with wave.open(str(raw), "rb") as spoken:
            rate, sound = spoken.getframerate(), np.frombuffer(spoken.readframes(spoken.getnframes()), np.int16)
        raw.unlink()
        there = np.linspace(0, len(sound) - 1, int(len(sound) * 16000 / rate))
        with wave.open(str(path), "wb") as out:
            out.setnchannels(1), out.setsampwidth(2), out.setframerate(16000)
            out.writeframes(np.interp(there, np.arange(len(sound)), sound).astype(np.int16).tobytes())
    return path


def make_demo() -> dict[str, dict]:
    """Two pages and three files for the kinds that work on a file. Nothing here belongs to the user."""
    DEMO.mkdir(parents=True, exist_ok=True)
    names = ["connect", "read_distance", "read_battery", "clamp", "drive", "turn_left", "turn_right", "stop", "follow_line",
             "avoid_wall", "log_state", "blink", "beep", "calibrate", "save_settings", "load_settings", "main"]
    robot = "import math\nimport time\n\n" + "\n\n".join(
        f"def {n}(robot, value=0):\n    \"\"\"Step {i} of the robot program.\"\"\"\n    robot.trace.append(({i}, value))\n"
        f"    time.sleep(0)\n    return math.floor(value) + {i}" for i, n in enumerate(names)) + "\n"
    area = "import math\n\ndef area(radius):\n    return math.pi * radius ** 2\n\nfor size in range(1, 4):\n    pritn(\"area\", area(size))\n"
    (DEMO / "robot.py").write_text(robot, encoding="utf-8")
    (DEMO / "area.py").write_text(area, encoding="utf-8")
    parts = {"التركيب": "ثبّت القاعدة بأربعة براغي ثم وصّل كابل المحرك الأيمن قبل الأيسر.",
             "الشحن": "تشحن البطارية كاملة خلال ثلاث ساعات بشاحن اثني عشر فولت.",
             "الضمان": "مدة الضمان ثمانية عشر شهرًا من تاريخ الشراء، ولا يغطي الضمان كسر العجلات.",
             "الصيانة": "نظّف الحساسات كل أسبوعين بقطعة قماش جافة."}
    filler = " ".join(["هذا القسم يشرح الخطوات بالترتيب مع صور توضيحية وملاحظات للسلامة."] * 30)
    body = "".join(f"<h2>{head}</h2><p>{text}</p><p>{filler}</p>" for head, text in parts.items())
    if not (DEMO / "guide.pdf").is_file():
        page = DEMO / "guide.html"
        page.write_text(f'<meta charset="utf-8"><body dir="rtl"><h1>دليل الروبوت</h1>{body}', encoding="utf-8")
        subprocess.run([race_screens.EDGE, "--headless=new", "--no-pdf-header-footer", f"--print-to-pdf={DEMO / 'guide.pdf'}",
                        page.as_uri()], check=True, capture_output=True, timeout=40)
    pages = [race_screens.editor("robot", "robot.py", ["robot.py", "map.json"], robot[:900], "$", "", "lncol", "", ()),
             race_screens.Page("guide", "document", "guide.pdf",
                               f'<div dir="rtl" style="padding:60px 400px;background:#fff;height:1080px;font-size:20px"><h1 id="head">دليل الروبوت</h1>'
                               f'<h2>التركيب</h2><p>{parts["التركيب"]}</p><p>{filler[:900]}</p></div>', "", "head", "", ())]
    if not (DEMO / "screens" / "guide.png").is_file():
        race_screens.make_screens(DEMO / "screens", pages)
    return read_screens(DEMO / "screens")


def read_screens(folder: Path) -> dict[str, dict]:
    return {s["id"]: {**s, "png": str(folder / f"{s['id']}.png")}
            for s in json.loads((folder / "screens.json").read_text(encoding="utf-8"))}


def load_screens() -> dict[str, dict]:
    if not (SCREENS / "screens.json").is_file():
        race_screens.make_screens(SCREENS)
    return {**read_screens(SCREENS), **make_demo()}


def still_eyes(shot: dict, file: str = "") -> Eyes:
    """The generated page as a picture, with the element list its page declares."""
    picture = Image.open(shot["png"]).convert("RGB")
    elements = [Element(ROLES.get(e["role"], e["role"]), e["name"], tuple(round(v) for v in e["box"]),
                        3 if e["role"] == "text" else 1)
                for e in shot["elements"] if e["name"]]
    tree = RawTree(f"{DEMO / file} - Notepad++" if file else f"{shot['title']} - Microsoft Edge", elements, None)
    return Eyes(ElementReader(screen=picture.size, backend=lambda _: tree, mouse=lambda: (960, 1000)),
                grab=lambda: thumb(picture))


class Drive:
    def __init__(self, args: argparse.Namespace) -> None:
        self.args, self.limit = args, Limit(args.budget)
        self.shots = load_screens()
        self.eyes: dict[str, Eyes] = {}
        self.records: list[dict] = []
        self.sessions: list[Any] = []
        self.done: Optional[Any] = None
        self.messages: list[tuple] = []

    def make_voice(self, hub: Any):
        def build(**callbacks: Any) -> Voice:
            def session(on_times: Any) -> Any:
                if self.args.voice == "real":
                    made = RealVoice(on_times=on_times, api_key=os.environ["ELEVENLABS_API_KEY"],
                                     voice_id=os.getenv("ELEVENLABS_VOICE_ID") or app.DEFAULT_VOICE_ID,
                                     model_id=os.getenv("ELEVENLABS_MODEL_ID") or app.DEFAULT_MODEL_ID,
                                     voice_settings=app.voice_settings())
                else:
                    made = StandInVoice(on_times, self.args.first_sound)
                self.sessions.append(made)
                return made
            return Voice(session, **callbacks)
        return build

    def deliver(self, t: str, turn: int, fields: dict) -> None:
        self.messages.append((turn, t, fields))

    async def run(self) -> None:
        loop = asyncio.get_running_loop()
        plan = [kind for _ in range(self.args.times) for kind in self.args.kinds]
        clips = {kind: read_clip(clip_for(kind)) for kind in self.args.kinds}
        microphone = ClipStreamFactory(b"")
        core = app.build(loop, model=self.args.model, open_microphone=microphone, screen=(1920, 1080),
                         on_done=self._finished, budget=self.limit, make_voice=None, eyes=None)
        core.make_voice = self.make_voice(core.hub)
        known = heard_before() if self.args.hearing == "stand-in" else {}
        if known:
            core.make_transcriber = StandInEars
        core.hub.add(self)
        window = None
        if self.args.screen == "live":
            window = race_screens.Window()
            await window.open()
            core.eyes = Eyes(ElementReader(screen=(1920, 1080)))
            core.eyes._elements.warm()
        await core.brain.warm()
        await asyncio.sleep(1.0)
        try:
            for index, kind in enumerate(plan):
                if not self.limit.can_afford():
                    print(f"stopped: {self.limit.spent:.3f} USD spent")
                    break
                page = KINDS[kind][1]
                if window:
                    self.shots[page]["boxes"] = await window.show(page)
                else:
                    core.eyes = self.eyes.setdefault(kind, still_eyes(self.shots[page], OPEN_FILES.get(kind, "")))
                core.memory = Memory()
                microphone._pcm = clips[kind]
                StandInEars.words = known.get(kind, "")
                await self._turn(core, microphone, kind, index)
                await asyncio.sleep(self.args.pause)
        finally:
            await core.aclose()
            if window:
                await window.close()

    def _finished(self, turn: Any) -> None:
        self.done, turn.saw = turn, turn.frame and turn.frame.snapshot          # the turn lets go of its pictures

    async def _turn(self, core: Any, microphone: ClipStreamFactory, kind: str, index: int) -> None:
        self.messages.clear()
        await asyncio.to_thread(core.press)
        await asyncio.to_thread(microphone.last.delivered.wait)
        core.release()
        turn, silence = core.turn, None
        if kind == "look":
            while turn.live and not turn.time.model_calls:
                await asyncio.sleep(0.01)
            core.eyes = self.eyes.setdefault("after look", still_eyes(self.shots["set3"]))    # another window came up
        if kind.startswith("cut"):
            end = time.monotonic() + 25
            while turn.live and turn.voice.position_ms() < 1500 and time.monotonic() < end:
                await asyncio.sleep(0.005)
            session, pressed = self.sessions[-1], time.monotonic()
            await asyncio.to_thread(core.press)
            while session.silent_at is None and time.monotonic() - pressed < 3:
                await asyncio.sleep(0.001)
            silence = session.silent_at - pressed if session.silent_at else None
            core.release()                            # a tap: it only stops the voice
        await core.settle()
        self._record(turn, kind, index, silence)

    def _record(self, turn: Any, kind: str, index: int, silence: Optional[float]) -> None:
        target = KINDS[kind][2]
        box = self.shots[KINDS[kind][1]]["boxes"].get(target) if target else None
        hits = [bool(box) and box[0] <= (m["box"][0] + m["box"][2]) / 2 <= box[2]
                and box[1] <= (m["box"][1] + m["box"][3]) / 2 <= box[3] for m in turn.marks]
        times = {name: round(turn.time.after_release(name), 3) for name in turn.time.at if turn.time.released}
        row = {"kind": kind, "index": index, "times": times, "cost_usd": round(turn.time.cost_usd, 6),
               "calls": turn.time.model_calls, "tools": turn.time.tools, "cut": turn.time.cut, "hit": hits,
               "prepared": getattr(turn.thought, "prepared", None), "words": len(turn.reply.split()),
               "characters": turn.voice.characters, "line": turn._line, "hearing": turn.transcriber.model,
               "elements": len(turn.saw.elements) if turn.saw else 0, "tree": turn.saw.status if turn.saw else "",
               "tree_ms": round(turn.saw.ms) if turn.saw else 0, "silence_s": silence and round(silence, 4), "reply": turn.reply, "heard": turn.words}
        row["tool_messages"] = [f for n, t, f in self.messages if t == "tool" and n == turn.number]
        self.records.append(row)
        self._keep_sound(kind, index)
        if self.args.messages:
            out = Path(self.args.messages)
            out.mkdir(parents=True, exist_ok=True)
            lines = [contract.pack(t, n, seq, fields) for seq, (n, t, fields) in enumerate(self.messages, 1)]
            (out / f"{index + 1:02}-{KINDS[kind][1]}.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
        print(f"{kind:9} {turn.time.line()}" + (f" | marks {hits}" if turn.marks or box else "")
              + (f" | F9 to silence {silence * 1000:.0f} ms" if silence is not None else ""))
        print(f"          he said: {turn.words}\n          answer:  {turn.reply}"
              + (f"\n          line:    {turn._line}" if turn._line else ""), flush=True)
        for chip in row["tool_messages"]:
            if chip["state"] != "started":
                print(f"          tool:    {chip['name']} | {chip['state']} | {chip['detail']} | {chip['ms'] / 1000:.1f} s", flush=True)

    def _keep_sound(self, kind: str, index: int) -> None:
        player = getattr(self.sessions[-1], "_player", None) if self.sessions else None
        if self.args.keep_sound and getattr(player, "kept", None):
            RESULTS.mkdir(parents=True, exist_ok=True)
            with wave.open(str(RESULTS / f"{datetime.now():%m-%d_%H%M%S}_{kind}_{index}.wav"), "wb") as out:
                out.setnchannels(1), out.setsampwidth(2), out.setframerate(22050)
                out.writeframes(bytes(player.kept))

    def summary(self) -> None:
        print(f"\nvoice: {self.args.voice}, hearing: {self.args.hearing}, screen: {self.args.screen}, model: {self.args.model}, "
              f"{self.limit.spent:.4f} USD, {sum(r['characters'] for r in self.records)} characters spoken")
        print(f"{'':10}{'n':>3}" + "".join(f"{name:>20}" for name in ("transcript", "first_token", "first_word", "useful_word",
                                                                       "first_mark", "end")) + "     (median / P95, s)")
        for kind in dict.fromkeys(GROUPS.get(r["kind"], r["kind"]) for r in self.records):
            rows = [r for r in self.records if GROUPS.get(r["kind"], r["kind"]) == kind]
            cells = ""
            for name in ("transcript", "first_token", "first_word", "useful_word", "first_mark", "end"):
                values = [r["times"][name] for r in rows if name in r["times"]]
                cells += f"{(f'{statistics.median(values):.2f} / {p95(values):.2f}' if values else '-'):>20}"
            print(f"{kind:10}{len(rows):>3}{cells}")
            right = [any(r["hit"]) for r in rows if KINDS[r["kind"]][2]]
            if right:
                print(f"{'':13}a mark in the right box: {sum(right)} of {len(right)}")
            silence = [r["silence_s"] for r in rows if r["silence_s"] is not None]
            if silence:
                print(f"{'':13}F9 to silence: {statistics.median(silence) * 1000:.0f} / {p95(silence) * 1000:.0f} ms")

    def save(self) -> Path:
        RESULTS.mkdir(parents=True, exist_ok=True)
        path = RESULTS / f"{datetime.now():%Y-%m-%d_%H%M%S}-{os.getpid()}_{self.args.model.replace('/', '-')}_{self.args.voice}.json"
        path.write_text(json.dumps({"model": self.args.model, "voice": self.args.voice, "hearing": self.args.hearing, "screen": self.args.screen,
                                    "first_sound_s": self.args.first_sound, "spent_usd": self.limit.spent,
                                    "turns": self.records}, ensure_ascii=False, indent=1), encoding="utf-8")
        return path


def p95(values: list[float]) -> float:
    """The value that 95 of 100 stay under; with fewer than 20 values that is the slowest one."""
    return sorted(values)[min(len(values) - 1, int(0.95 * len(values)))]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("kinds", nargs="+", choices=list(KINDS))
    parser.add_argument("--times", type=int, default=1)
    parser.add_argument("--model", default="")
    parser.add_argument("--table", nargs="+", default=[], help="saved records: one table for all of them, no call")
    parser.add_argument("--messages", default="", help="a folder: save what a stage would receive, one file for each turn")
    parser.add_argument("--keep-sound", action="store_true", help="save what the real voice said, beside the records")
    parser.add_argument("--voice", choices=("stand-in", "real"), default="stand-in")
    parser.add_argument("--hearing", choices=("real", "stand-in"), default="real")
    parser.add_argument("--screen", choices=("still", "live"), default="still")
    parser.add_argument("--first-sound", type=float, nargs="+", default=[0.35],
                        help="measured waits for the first sound; the stand-in picks one for each turn")
    parser.add_argument("--budget", type=float, default=2.0)
    parser.add_argument("--pause", type=float, default=0.5)
    parser.add_argument("--estimate", action="store_true", help="print the expected cost and stop")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()
    load_dotenv(REPO / ".env")
    if args.table:
        drive = Drive(args)
        for path in args.table:
            saved = json.loads(Path(path).read_text(encoding="utf-8"))
            drive.records += saved["turns"]
            args.voice, args.screen, args.model = saved["voice"], saved["screen"], saved["model"]
            drive.limit.spent += saved["spent_usd"]
        drive.summary()
        return
    args.model = args.model or os.getenv(app.MODEL_ENV) or vendors.DEFAULT
    expected = args.times * sum(EXPECTED.get(kind, 0.03) for kind in args.kinds)
    print(f"{args.times * len(args.kinds)} turns, expected cost {expected:.3f} USD, stops at {args.budget} USD", flush=True)
    if args.estimate:
        return 0
    for kind in args.kinds:
        problem = clip_refusal(clip_for(kind))
        if problem:
            print(problem)
            return 2
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING, format="          %(name)s %(message)s",
                        stream=sys.stdout)
    for name in app.QUIET + ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)
    sys.stdout.reconfigure(encoding="utf-8")
    drive = Drive(args)
    asyncio.run(drive.run())
    drive.summary()
    print("saved", drive.save())
    return 0


if __name__ == "__main__":
    sys.exit(main())

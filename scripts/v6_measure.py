"""The causes of waiting and of standstills, one number each. The same command before a repair and after it.

    python scripts/v6_alone.py python scripts/v6_measure.py key --times 30       the callback of the key and the first block of sound
    python scripts/v6_alone.py python scripts/v6_measure.py mic --times 6        every way of Windows to open the microphone
    python scripts/v6_alone.py python scripts/v6_measure.py kept --times 8       a microphone that is open and does not record
    python scripts/v6_alone.py python scripts/v6_measure.py tree                 what F9 does to a browser page in front
    python scripts/v6_alone.py python scripts/v6_measure.py moving               a long hold while the screen moves
    python scripts/v6_alone.py python scripts/v6_measure.py docker               create, start and remove; what a waiting one saves
    python scripts/v6_alone.py python scripts/v6_measure.py cold --seconds 6     the first program after ten idle minutes
    python scripts/v6_alone.py python scripts/v6_measure.py start --times 3      from the start of the program to a key that works
    python scripts/v6_alone.py python scripts/v6_measure.py recorder             the price of the recorder

No model, no key and no network. `key` opens the real microphone: only the clock is kept, every block of sound is dropped at once.
Records stay in `~/Desktop/muthis_voice/results/measure`.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path
from statistics import median
from typing import Any, Callable

sys.path[:0] = [str(Path(__file__).resolve().parent)]

import race_screens  # noqa: E402
import v6_flight  # noqa: E402
from v6_voice import REPO, RESULTS  # noqa: E402

from muthis.v6 import app, flight, machine  # noqa: E402
from muthis.v6.elements import ElementReader  # noqa: E402
from muthis.v6.screen import Eyes  # noqa: E402
from muthis.v6.stage_process import tie_to_us  # noqa: E402

HOME = RESULTS.parent / "measure"


def spread(values: list[float]) -> str:
    return f"median {median(values):.0f}, P95 {v6_flight.p95(values):.0f}, worst {max(values):.0f} ms (n {len(values)})" if values else "nothing"


# ── the key and the microphone ──

class Nothing:
    """A part of the core that does nothing: here only the key and the microphone are measured."""
    model, partial, cost_usd, sentences, first_audio_at, extra_cost, prepared = "stand-in", "", 0.0, (), None, 0.0, False
    failed, started = "", False

    def __init__(self, *_: Any, **__: Any) -> None:
        self.at: list[tuple[float, int]] = []

    def push(self, pcm: bytes) -> None:
        self.at.append((time.monotonic(), len(pcm)))       # when and how long, never the sound

    def __getattr__(self, name: str) -> Any:
        async def later(*_: Any, **__: Any) -> Any:
            return "" if name in ("finish", "heard_text") else None
        return (lambda *a, **k: None) if name in ("open", "start", "prepare", "_guess") else later


async def key(args: argparse.Namespace) -> dict:
    """The way of `app._run`, with the real microphone and without a model."""
    loop, rows = asyncio.get_running_loop(), []
    ears: list[Nothing] = []

    def make_ears() -> Nothing:
        ears.append(Nothing())
        return ears[-1]
    brain = Nothing()
    brain.begin = lambda *_, **__: Nothing()
    core = app.build(loop, screen=(1920, 1080), brain=brain, toolbox=app.make_toolbox(), make_transcriber=make_ears, make_voice=Nothing, eyes=Nothing(), budget=None)
    if hasattr(core.mic, "warm"):                                           # as at the start of the app
        core.mic.warm()
        await asyncio.sleep(1.5)
    from muthis.earcons import EarconPlayer
    earcons = EarconPlayer()

    def press() -> None:
        core.press()
        earcons.play("listening")
    for n in range(args.times):
        began = time.monotonic()
        hooked: list[float] = []

        def callback() -> None:
            press()
            hooked.append(time.monotonic() - began)                          # noqa: B023
        await asyncio.to_thread(callback)
        await asyncio.sleep(0.7)
        released = time.monotonic()
        core.release()
        await core.settle()
        sound = ears[-1].at
        if sound:
            seconds = sum(size for _, size in sound) / 32000
            rows.append({"hook_ms": hooked[0] * 1000, "first_block_ms": (sound[0][0] - began) * 1000, "block_ms": sound[0][1] / 32, "blocks": len(sound),
                         # what was recorded ends at the last block: so much of the beginning is missing
                         "deaf_ms": (sound[0][0] - began) * 1000 - sound[0][1] / 32, "seconds": seconds, "hold_s": released - began, "settle_ms": (time.monotonic() - released) * 1000})
        await asyncio.sleep(0.3)
    await core.aclose()
    print("callback of the key:       ", spread([r["hook_ms"] for r in rows[1:]]), f"; the first press {rows[0]['hook_ms']:.0f} ms")
    print("key to the first block:    ", spread([r["first_block_ms"] for r in rows[1:]]), f"; the first press {rows[0]['first_block_ms']:.0f} ms")
    print("of the beginning missing:  ", spread([r["deaf_ms"] for r in rows[1:]]), f"; a block is {rows[-1]['block_ms']:.0f} ms")
    print("recorded of the hold:      ", f"{median(r['seconds'] for r in rows):.2f} of {median(r['hold_s'] for r in rows):.2f} s")
    print("release to all is over:    ", spread([r["settle_ms"] for r in rows]))
    return {"rows": rows}


def mic(args: argparse.Namespace) -> dict:
    """Open, start, first block and stop of the default microphone, for each way that Windows has."""
    import sounddevice as sd
    rows, apis = [], sd.query_hostapis()
    for number, api in enumerate(apis):
        device = api["default_input_device"]
        if device < 0:
            continue
        for latency in ("high", "low"):
            extra = {"extra_settings": sd.WasapiSettings(auto_convert=True)} if "WASAPI" in api["name"] else {}
            for _ in range(args.times):
                came, sizes = [], []

                def on_block(data: Any, frames: int, *_: Any) -> None:
                    came.append(time.perf_counter())        # noqa: B023
                    sizes.append(frames)                    # noqa: B023
                try:
                    a = time.perf_counter()
                    stream = sd.RawInputStream(samplerate=16000, channels=1, dtype="int16", device=device, latency=latency, callback=on_block, **extra)
                    b = time.perf_counter()
                    stream.start()
                    c = time.perf_counter()
                    time.sleep(0.5)
                    d = time.perf_counter()
                    stream.stop()
                    e = time.perf_counter()
                    stream.close()
                    f = time.perf_counter()
                except sd.PortAudioError as problem:
                    print(api["name"], latency, "refuses:", str(problem)[:80])
                    break
                if came:
                    rows.append({"api": api["name"], "latency": latency, "open": (b - a) * 1000, "start": (c - b) * 1000, "first": (came[0] - a) * 1000, "deaf": (came[0] - a) * 1000 - sizes[0] / 16,
                                 "block": sizes[0] / 16, "stop": (e - d) * 1000, "close": (f - e) * 1000, "recorded": sum(sizes) / 16, "until": (d - a) * 1000})
            mine = [r for r in rows if r["api"] == api["name"] and r["latency"] == latency]
            if mine:
                print(f"{api['name']:22} {latency:5}" + "".join(f" {k} {median(r[k] for r in mine):.0f}/{max(r[k] for r in mine):.0f}" for k in ("open", "start", "first", "deaf", "block", "stop", "close", "recorded")), "ms (median/worst)", flush=True)
    return {"rows": rows}


def kept(args: argparse.Namespace) -> dict:
    """A microphone that is opened once and only started for a press: how soon it hears, and that no sound reaches us while it waits."""
    import sounddevice as sd
    rows = []
    for name, latency in (("MME", "low"), ("Windows WASAPI", "low"), ("Windows WASAPI", "high")):
        device = next(a for a in sd.query_hostapis() if a["name"] == name)["default_input_device"]
        came: list[tuple[float, int]] = []

        def on_block(data: Any, frames: int, *_: Any) -> None:
            came.append((time.perf_counter(), frames))                       # noqa: B023
        extra = {"extra_settings": sd.WasapiSettings(auto_convert=True)} if "WASAPI" in name else {}
        stream = sd.RawInputStream(samplerate=16000, channels=1, dtype="int16", device=device, latency=latency, callback=on_block, **extra)
        time.sleep(1.0)
        waiting = 0
        for _ in range(args.times):
            waiting += len(came)                                            # blocks that came although nobody had started it
            came.clear()
            a = time.perf_counter()
            stream.start()
            b = time.perf_counter()
            time.sleep(0.4)
            c = time.perf_counter()
            stream.stop()
            d = time.perf_counter()
            rows.append({"api": name, "latency": latency, "start": (b - a) * 1000, "first": (came[0][0] - a) * 1000 if came else None, "deaf": (came[0][0] - a) * 1000 - came[0][1] / 16 if came else None,
                         "stop": (d - c) * 1000, "recorded": sum(n for _, n in came) / 16, "until": (c - a) * 1000})
            time.sleep(0.05)
            came.clear()                                                    # the last blocks of this press
            time.sleep(0.5)
        waiting += len(came)
        mine = [r for r in rows if (r["api"], r["latency"]) == (name, latency)]
        print(f"{name:16} {latency:5}" + "".join(f" {k} {median(r[k] for r in mine):.0f}/{max(r[k] for r in mine):.0f}" for k in ("start", "first", "deaf", "stop", "recorded", "until") if all(r[k] is not None for r in mine)),
              f"ms (median/worst); blocks of sound while it waited: {waiting}", flush=True)
        stream.close()
    return {"rows": rows}


# ── a browser in front ──

FRAMES = """(()=>{window.gaps=[];let last=performance.now();const tick=t=>{const n=performance.now();window.gaps.push([Math.round(performance.timeOrigin+n),n-last]);last=n;
requestAnimationFrame(tick)};requestAnimationFrame(tick);
const dot=document.createElement('div');dot.style='position:fixed;left:0;top:0;width:24px;height:24px;background:#0a8;z-index:9';document.body.append(dot);
let x=0;setInterval(()=>{x=(x+7)%600;dot.style.transform=`translateX(${x}px)`},16)})()"""


def big_page(rows: int) -> str:
    """A long table with links and buttons: a tree of thousands of nodes, like a mail box or a repository page."""
    line = "".join(f"<td><a href='#{n}'>cell {n}</a> <button>go {n}</button></td>" for n in range(4))
    return f"<table>{''.join(f'<tr><td>{i}</td>{line}</tr>' for i in range(rows))}</table>"


async def tree(args: argparse.Namespace) -> dict:
    """Frame gaps of a page in front: before the first read, while F9 is pressed ten times, and after it."""
    window, found = race_screens.Window(), {}
    await window.open()
    tie_to_us(window._edge.pid)
    try:
        await window.show("form2")
        for name, rows in (("small", 0), ("big", 1500)):
            await window.show("form2")
            if rows:
                await window._call("Runtime.evaluate", expression=f"document.body.insertAdjacentHTML('beforeend',{json.dumps(big_page(rows))})")
            await window._call("Runtime.evaluate", expression=FRAMES)
            await asyncio.sleep(3.0)
            eyes, looks, times = Eyes(ElementReader(screen=(1920, 1080))), [], [time.time() * 1000]
            for _ in range(10):
                times.append(time.time() * 1000)
                frame = await eyes.look()
                looks.append({"tree_ms": frame.snapshot.ms, "status": frame.snapshot.status, "elements": len(frame.snapshot.elements), "total": frame.snapshot.total})
                await asyncio.sleep(0.9)
            stopped = time.time() * 1000
            await asyncio.sleep(3.0)
            gaps = json.loads((await window._call("Runtime.evaluate", expression="JSON.stringify(window.gaps)"))["result"]["value"])
            eyes.close()
            part = lambda a, b: [g for at, g in gaps if a <= at < b]                                       # noqa: E731
            found[name] = {"before": part(times[0] - 2800, times[0]), "first": part(times[1], times[2]), "others": part(times[2], stopped), "after": part(stopped, stopped + 3000), "looks": looks}
            for phase, values in list(found[name].items())[:4]:
                print(f"{name:6} {phase:7} frame gaps {spread(values)}, over 50 ms: {sum(v > 50 for v in values)}")
            print(f"{name:6} tree {[round(k['tree_ms']) for k in looks]} ms, {[k['status'] for k in looks][0]}/{looks[-1]['status']}, {looks[-1]['elements']} of {looks[-1]['total']} elements")
    finally:
        await window.close()
    return found


# ── a screen that never rests ──

MOVING = """(()=>{const c=document.createElement('canvas');c.width=1920;c.height=1080;c.style='position:fixed;inset:0;z-index:99';document.body.append(c);const g=c.getContext('2d');let n=0;
setInterval(()=>{n++;g.fillStyle=`hsl(${n*7%360} 60% 40%)`;g.fillRect(0,0,1920,1080);g.fillStyle='#fff';g.font='22px Segoe UI';
for(let i=0;i<40;i++)g.fillText('A line of a film with words in it, number '+(n+i)+' of many',(n*9+i*37)%900,24+i*26)},33)})()"""


async def moving(args: argparse.Namespace) -> dict:
    """A hold of eight seconds in front of a film: processor, memory, passes of the text reader, standstills of the loop."""
    window = race_screens.Window()
    await window.open()
    tie_to_us(window._edge.pid)
    home = Path(tempfile.mkdtemp())
    os.environ.pop(flight.ENV, None)
    try:
        await window.show("form2")
        eyes = Eyes(ElementReader(screen=(1920, 1080)))
        await eyes.look()
        await asyncio.sleep(1.5)
        await window._call("Runtime.evaluate", expression=MOVING)
        await asyncio.sleep(0.5)
        flight.start(home)
        frames, passes, memory = [], [], []
        before, began, idle = machine.load(), time.perf_counter(), time.process_time()
        first = await eyes.look()
        watching = asyncio.ensure_future(eyes.watch(first, frames.append))
        while time.perf_counter() - began < 8:
            await asyncio.sleep(0.1)
            passes.append(sum(not t.done() for t in asyncio.all_tasks() if "Page._passes" in repr(t.get_coro())))
            memory.append(machine.load()["core_mb"])
        watching.cancel()
        held = time.process_time() - idle
        tail = time.perf_counter()
        while any("Page._passes" in repr(t.get_coro()) and not t.done() for t in asyncio.all_tasks()):
            await asyncio.sleep(0.05)
        tail, late = time.perf_counter() - tail, time.process_time() - idle - held
        await asyncio.sleep(0.3)
        flight.stop()
        rows = v6_flight.read(home.glob("*.jsonl"))
        out = {"frames": len(frames), "passes_most": max(passes), "core_share": held / 8, "after_s": tail, "after_cpu_s": late, "mb_before": before["core_mb"], "mb_most": max(memory),
               "stalls": [(r["ms"], r.get("where")) for r in v6_flight.stalls(rows)], "pictures": [r["ms"] for r in rows if r["t"] == "picture"]}
        print(f"{out['frames']} pictures in 8 s, at most {out['passes_most']} language passes at once, {out['core_share']:.0%} of one core, memory {out['mb_before']:.0f} -> {out['mb_most']:.0f} MB")
        print(f"after the release the text reader went on for {tail:.1f} s with {late:.1f} s of processor; pictures {spread(out['pictures'])}")
        print("standstills of the loop:", out["stalls"] or "none")
        eyes.close()
        return out
    finally:
        await window.close()


# ── Docker ──

def docker(args: argparse.Namespace) -> dict:
    from muthis_plugins.sandbox_exec.bootstrap import build_payload
    from muthis_plugins.sandbox_exec.docker_cmd import build_create, build_rm, build_start, new_container_name
    payload, rows = build_payload("python", "print(6 * 7)", [], ""), []

    def timed(command: list[str], **more: Any) -> float:
        began = time.perf_counter()
        subprocess.run(command, capture_output=True, check=True, **more)
        return (time.perf_counter() - began) * 1000
    for _ in range(args.times):
        name = new_container_name()
        rows.append({"create": timed(build_create(name, "python:3.12-slim")), "start": timed(build_start(name), input=payload), "rm": timed(build_rm(name))})
    for step in ("create", "start", "rm"):
        print(f"{step:7} first {rows[0][step]:.0f} ms, then {spread([r[step] for r in rows[1:]])}")
    print("all     first", f"{sum(rows[0].values()):.0f} ms, then", spread([sum(r.values()) for r in rows[1:]]))
    return {"rows": rows}


async def cold(args: argparse.Namespace) -> dict:
    """The first program after a pause: F9 with an editor in front, so many seconds until the model asks for `run_code`, then the run. The
    second one shows a container that was waiting. Start it when Docker did nothing for ten minutes; `--seconds 0` is without the key."""
    from muthis.v6.sandbox import Sandbox
    box, rows = Sandbox(), []
    pressed, woke = time.perf_counter(), None
    if args.seconds:
        box.key_down(editor=True)
        waking = next(iter(box._work))
        waking.add_done_callback(lambda _: times.append(time.perf_counter() - pressed))
        times: list[float] = []
        await asyncio.sleep(args.seconds)
        woke = times[0] if times else None
    for _ in range(args.times):
        began = time.perf_counter()
        outcome = await box.run({"language": "python", "code": "print(6 * 7)"})
        rows.append({"ms": (time.perf_counter() - began) * 1000, "out": outcome.stdout_tail.strip(), "exit": outcome.exit_code})
        await asyncio.sleep(1.5)
    await box.aclose()
    print(f"{args.seconds:.1f} s after the key (Docker answered after {woke if woke is None else round(woke, 1)} s): first {rows[0]['ms']:.0f} ms, then {spread([r['ms'] for r in rows[1:]])}; answers {sorted({r['out'] for r in rows})}")
    return {"seconds": args.seconds, "woke_s": woke, "rows": rows}


# ── the program itself ──

def start(args: argparse.Namespace) -> dict:
    """The real program with the real stage, stopped again after 20 s. It hears no key and asks nothing."""
    found = []
    for _ in range(args.times):
        home = Path(tempfile.mkdtemp())
        env = {**os.environ, "PYTHONPATH": str(REPO / "src"), flight.ENV: str(home), "MUTHIS_HOTKEY": "f24", "PYTHONIOENCODING": "utf-8"}
        process = subprocess.Popen([sys.executable, "-m", "muthis.v6"], cwd=REPO, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        threading.Thread(target=process.stdout.read, daemon=True).start()
        time.sleep(args.seconds)
        process.kill()                                    # the job of Windows takes the stage with it
        rows = v6_flight.read(home.glob("*.jsonl"))
        ready = {r["what"]: round(r["ms"]) for r in rows if r["t"] == "ready"}
        slow = [(round(r["ms"]), r.get("where")) for r in v6_flight.stalls(rows)]
        found.append({"ready": ready, "stalls": slow, "load": [r for r in rows if r["t"] == "load"][-1:]})
        print(ready, "standstills", slow[:6] or "none", flush=True)
        time.sleep(1.0)
    return {"rows": found}


def cycles() -> int:
    """Processor cycles of this process. The usual process times are counted in ticks of 16 ms, and a thread that wakes on a tick pays for all of it."""
    import ctypes
    kernel, count = ctypes.windll.kernel32, ctypes.c_uint64()
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    kernel.QueryProcessCycleTime.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint64)]
    kernel.QueryProcessCycleTime(kernel.GetCurrentProcess(), ctypes.byref(count))
    return count.value


async def recorder(args: argparse.Namespace) -> dict:
    """What an event costs the loop, and what the recorder costs with twenty events a second, against the same loop without it."""
    home = Path(tempfile.mkdtemp())
    os.environ.pop(flight.ENV, None)
    a, began = cycles(), time.perf_counter()
    while time.perf_counter() - began < 0.5:
        pass
    core = (cycles() - a) / (time.perf_counter() - began)       # cycles of one busy second
    each: list[float] = []

    async def share(seconds: float) -> float:
        busy, began = cycles(), time.perf_counter()
        while time.perf_counter() - began < seconds:
            before = time.perf_counter()
            flight.note("sent", 1, name="state", seq=5, bytes=80, waiting=0)
            each.append((time.perf_counter() - before) * 1e6)
            await asyncio.sleep(0.05)
        return (cycles() - busy) / (time.perf_counter() - began) / core
    without = await share(10)
    each.clear()
    flight.start(home)
    flight.gauge("tasks", lambda: 1)
    flight.live(1)                                      # the lines of a turn: a load every 5 s
    quiet = await share(20)
    flight.stop()
    print(f"an event: median {median(each):.0f} us, worst {max(each):.0f} us (n {len(each)}); processor {quiet:.2%} of one core with 20 events a second, {without:.2%} without the recorder")
    return {"event_us": each, "share": quiet, "without": without}


JOBS: dict[str, Callable[[argparse.Namespace], Any]] = {"key": key, "mic": mic, "kept": kept, "tree": tree, "moving": moving, "docker": docker, "cold": cold, "start": start, "recorder": recorder}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("job", choices=list(JOBS))
    parser.add_argument("--times", type=int, default=10)
    parser.add_argument("--seconds", type=float, default=15.0)
    parser.add_argument("--label", default="")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.WARNING, format="   %(name)s %(message)s", stream=sys.stdout)
    work = JOBS[args.job](args)
    result = asyncio.run(work) if asyncio.iscoroutine(work) else work
    HOME.mkdir(parents=True, exist_ok=True)
    commit = subprocess.run(["git", "describe", "--always", "--dirty"], cwd=REPO, capture_output=True, text=True).stdout.strip()
    path = HOME / f"{datetime.now():%Y-%m-%d_%H%M%S}_{args.job}{'_' + args.label if args.label else ''}.json"
    path.write_text(json.dumps({"job": args.job, "commit": commit, "label": args.label, **result}, ensure_ascii=False), encoding="utf-8")
    print("saved", path.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())

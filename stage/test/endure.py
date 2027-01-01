"""Run the real stage through six one-use, loopback-only fake core connections."""
import asyncio
import json
import os
import secrets
import socket
import sys
import time
from pathlib import Path
from websockets.asyncio.server import serve

stage = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(stage / "dev"))
from fake_core import Launcher

out = stage / "test/out"
out.mkdir(exist_ok=True)
short = "--smoke" in sys.argv
handoff = short and "--handoff" in sys.argv
minute = 2 if short else 60
walk = [json.loads(line) for line in (stage.parent / "examples/walk/walk.jsonl").read_text(encoding="utf8").splitlines()]
chapters = dict(zip((2, 5, 12, 16, 22, 26), dict.fromkeys(m["turn"] for m in walk)))


async def acquire():
    while True:
        sock = socket.socket()
        try:
            sock.bind(("127.0.0.1", 47613))
            sock.listen(1)
            return sock
        except OSError:
            sock.close()
            print("Waiting for laptop lease", flush=True)
            await asyncio.sleep(5)


class Peer:
    async def start(self):
        self.path = "/?token=" + secrets.token_urlsafe()
        self.ready = asyncio.Event()
        self.server = await serve(self.accept, "127.0.0.1", 0, compression=None)
        self.url = f"ws://127.0.0.1:{self.server.sockets[0].getsockname()[1]}{self.path}"
        self.seq = 0

    async def accept(self, ws):
        if ws.request.path != self.path or hasattr(self, "ws"):
            return
        self.ws = ws
        async for raw in ws:
            m = json.loads(raw)
            if m["t"] == "hello":
                assert len(m["parts"]) >= 12
                self.ready.set()
            elif m["t"] == "measure" and m["name"] == "visible":
                visible.add((m["turn"], m.get("ref"), m["about"]))
            elif m["t"] == "scene.close":
                failures.append(m["scene"])
            elif m["t"] == "build.state":
                if m.get("problem") or m["state"] == "failed":
                    failures.append("recipe")
                if m["state"] == "ready":
                    finished.append(m["parts"])

    async def close(self):
        self.server.close()
        await self.server.wait_closed()

    async def send(self, turn, t, **data):
        self.seq += 1
        counts[t] = counts.get(t, 0) + 1
        if t in ("scene.open", "scene.set", "turn.cancel", "result", "result.step", "result.more", "guide"):
            expected.add((turn, self.seq, t))
        await self.ws.send(json.dumps(dict(v=1, seq=self.seq, turn=turn, t=t, **data), ensure_ascii=False))


counts, expected, visible, failures = {}, set(), set(), []
finished = []


async def teach(peer, chapter, turn):
    # The recording's numbers name examples, not consecutive live turns.
    rows = [m for m in walk if m["turn"] == chapter]
    duration = max((m["at_ms"] + m["dur_ms"] for m in rows if m["t"] == "say"), default=0)
    for m in rows:
        if m.get("value") == "idle" and duration:
            await asyncio.sleep(duration / 1000)
        await peer.send(turn, m["t"], **{k: v for k, v in m.items() if k not in ("t", "seq", "turn", "v")})
        if m["t"] == "build.line":
            await asyncio.sleep(.5)
        elif m["t"] in ("result.more", "tool", "result"):
            await asyncio.sleep(.35)


async def run():
    lease = await acquire()
    peer, feed = Peer(), Launcher()
    await peer.start()
    await feed.start()
    scenes = [(n, {}) for n in ("engine", "gears", "rc", "cpu", "circuit")]
    scenes.extend(("part", {"id": d.name}) for d in sorted((stage / "parts").iterdir()) if d.is_dir())
    samples = [m for m in map(json.loads, (stage.parent / "examples/results/results.jsonl").read_text(encoding="utf8").splitlines()) if m["t"] == "result"]
    for name in ("endure.clock", "endure.ack"):
        (out / name).write_text("", encoding="ascii")
    child = await asyncio.create_subprocess_exec(
        stage / "node_modules/electron/dist/electron.exe", str(stage / "test/endure.cjs"),
        "--demo", *(["--smoke"] if short else []),
        env={**os.environ, "MUTHIS_STAGE_URL": peer.url, "MUTHIS_STAGE_FEED": feed.url})

    async def clock(event):
        # Electron on Windows may attach stdout to the user's console.
        # Exchange only the sample index, in the ignored test output directory.
        request, ack = out / "endure.clock", out / "endure.ack"
        request.write_text(str(event), encoding="ascii")
        async with asyncio.timeout(10):
            while True:
                try:
                    if ack.read_text(encoding="ascii") == str(event):
                        return
                except OSError:
                    pass
                await asyncio.sleep(.025)

    async def until(seconds):
        await asyncio.sleep(max(0, start + seconds - time.monotonic()))
        assert child.returncode is None, "stage exited early"

    lost = 0
    try:
        await asyncio.wait_for(peer.ready.wait(), 20)
        start = time.monotonic()
        for i in range(60):
            if i and i % 2 == 0:
                await until(i // 2 * minute)
                await clock(i // 2)
            if i == 30:
                # Both processes use one clock. No sample or next action
                # belongs to the time the other lane owns the machine.
                pause = time.monotonic()
                if handoff:
                    await asyncio.sleep(4)
                elif not short:
                    lease.close()
                    await asyncio.sleep(.5)
                    lease = await acquire()
                await clock("resume")
                break_seconds = time.monotonic() - pause
                start += break_seconds
                print("Handoff took", round(break_seconds, 2), "s", flush=True)
            base = (i + .43) * minute / 2
            await until(base)
            name, values = scenes[i % len(scenes)]
            if i in (9, 59):
                name, values = "engine", {}
            turn = 2*i + 1 + (0 if short else sum(k < i for k in chapters))
            await peer.send(turn, "turn.start")
            await peer.send(turn, "scene.open", scene=name, set={**values, "style": "real"})
            if i % 3 == 0:
                await peer.send(turn, "turn.cancel")
                turn += 1
                await peer.send(turn, "turn.start")
            for j, style in enumerate(["xray", "plan", "ink", "real"] if i % 3 == 0 else ["xray", "plan", "real"]):
                await until(base+(j+1)*minute*.065)
                await peer.send(turn, "scene.set", scene=name, set={"style": style})
            if i % 3 != 0:
                m = samples[i % len(samples)]
                await peer.send(turn, "result", id=100+i, **{k: m[k] for k in ("origin", "title", "kind", "body", "note", "ms") if k in m})
            await peer.send(turn, "state", value="idle")
            if i in chapters and not short:
                await until(base + 16.2)
                await teach(peer, chapters[i], turn + 1)
            if i in (8, 18, 28, 38, 48):
                await until(base+minute*.29)
                await peer.close()
                lost += 1
                peer = Peer()
                await peer.start()
                await feed.publish(peer.url)
                await asyncio.wait_for(peer.ready.wait(), 10)
            if i % 10 == 9:
                print("Completed", i+1, "openings", flush=True)
        await until(30 * minute)
        await clock(30)
        assert await asyncio.wait_for(child.wait(), 10) == 0
        data = json.loads((out / "endure-electron.json").read_text())
        missing = sorted(expected - visible)
        data.update(sent=counts, walkRows=0 if short else len(walk), jets=finished,
                    seen={t: sum(k == t for _, _, k in visible & expected) for t in counts},
                    lost=lost, unexpected=failures, missing=missing, handoffSeconds=round(break_seconds, 2))
        memory = data["memorySamples"]
        data["growth"] = round(100 * (memory[-1]["mb"] / memory[4]["mb"] - 1), 2)
        (out / ("smoke.json" if short else "endure.json")).write_text(json.dumps(data, indent=2))
        print({k: v for k, v in data.items() if k not in ("memorySamples", "stalls", "host", "tasks")})
        print(memory[4], memory[-1])
        assert counts["scene.open"] == 60 and counts["scene.set"] == 200 and counts["result"] == (40 if short else 43)
        assert counts["turn.cancel"] == 20 and lost == 5
        if handoff:
            assert not any(61 <= turn <= 66 for turn, _, _ in missing), "lost messages across the handoff"
        if not short:
            assert data["recovery"] and data["recovery"]["ms"] <= 2000 and not failures and not data["errors"]
            assert finished == [27]
            for t in ["scene.open", "scene.set", "result", "turn.cancel", "result.more", "result.step", "guide"]:
                assert data["seen"][t] == counts[t], t
    finally:
        if child.returncode is None:
            child.terminate()
            await child.wait()
        await peer.close()
        await feed.close()
        lease.close()


asyncio.run(run())

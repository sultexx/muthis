"""Play five invented 1920 x 1080 screens over the real v1 loopback connection."""

import asyncio
import json
import os
from pathlib import Path
import sys
import time

STAGE = Path(__file__).resolve().parents[1]
EXAMPLES = STAGE.parent / "examples" / "v6_messages"
sys.path.insert(0, str(STAGE.parent / "src"))

from muthis.v6 import contract
from muthis.v6.hub import Hub
from muthis.v6.stage_server import StageServer


class DemoHub(Hub):
    """A simulated initial check. The real v1 contract is unchanged."""

    def full_state(self):
        rows = json.loads((STAGE / "dev/status.json").read_text(encoding="utf-8"))
        stamp = int(time.time() * 1000)
        return super().full_state() + [
            ("health", dict(row, checked_ms=stamp)) for row in rows
        ] + [("setting", {"key": "answers", "value": "short"})]


class DemoServer(StageServer):
    def _receive(self, link, raw):
        # Accept the proposed preference on the demo socket only.
        try:
            m = contract.unpack(raw, {"setting": {
                "key": (contract.one_of("corner", "size", "pace", "voice", "answers"), True),
                "value": (contract.simple, True),
            }})
        except contract.Bad:
            return super()._receive(link, raw)
        if m.seq == link.seen + 1:
            link.seen = m.seq


def screen_size():
    if sys.platform == "win32":
        import ctypes
        user = ctypes.windll.user32
        # A DPI context is a pointer-sized handle. Change just this thread for the two reads.
        user.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
        old = user.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
        try:
            return user.GetSystemMetrics(0), user.GetSystemMetrics(1)
        finally:
            user.SetThreadDpiAwarenessContext(ctypes.c_void_p(old))
    return 1920, 1080


def messages(width, height):
    for path in sorted(EXAMPLES.glob("*.jsonl")):
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            m = contract.unpack(line, contract.CORE_TO_STAGE)
            if m.dropped or m.seq != n:
                raise ValueError(f"Invalid recording at {path.name} line {n}")
            if m.t == "mark":
                scale = (width / 1920, height / 1080)
                m.fields["box"] = [round(p * scale[i % 2]) for i, p in enumerate(m.fields["box"])]
            yield m


def pause(m):
    if m.t == "say":
        return 0.18 if m.fields["at_ms"] == 0 else 0.04
    if m.t == "state":
        return {"speaking": 0, "idle": 1.2}.get(m.fields["value"], 0.85)
    if m.t == "tool":
        return 0.9 if m.fields["state"] == "started" else 0.4
    if m.t == "mark":
        return 0.22 if m.turn == 4 else 2.15
    if m.t in ("scene.open", "scene.set", "undo", "redo"):
        return 4.6 if m.t == "scene.open" else 3.3
    return 0.7 if m.t == "turn.cancel" else 0


async def replay(hub, size, sleep=asyncio.sleep):
    for m in messages(*size):
        if m.t == "turn.start":
            hub.begin(m.turn, cancelled=False)
        elif m.t.startswith("scene.") or m.t in ("undo", "redo"):
            lost = hub.change_scene(m.turn, m.t.removeprefix("scene."),
                                    m.fields.get("scene", ""), m.fields.get("set"))
            if lost:
                raise ValueError(f"Scene refused {lost}")
        elif not hub.send(m.turn, m.t, **m.fields):
            raise ValueError(f"Rejected message {m.seq} in turn {m.turn}")
        await sleep(pause(m))


async def run(electron):
    hub = DemoHub()
    server = DemoServer(hub)
    await server.start()
    # Pass the secret only through the child environment. The server owns packing and sequencing.
    window = await asyncio.create_subprocess_exec(
        electron, str(STAGE), "--demo", env={**os.environ, "MUTHIS_STAGE_URL": server.url})
    try:
        while window.returncode is None and not hub.stage_ready:
            await asyncio.sleep(0.1)
        if window.returncode is None:
            await replay(hub, screen_size())
    finally:
        await server.close()
        try:
            return_code = await asyncio.wait_for(window.wait(), 4)
        except TimeoutError:
            window.terminate()
            return_code = await window.wait()
    return return_code


if __name__ == "__main__":
    try:
        sys.exit(asyncio.run(run(sys.argv[1])))
    except KeyboardInterrupt:
        pass

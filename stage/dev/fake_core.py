"""Play five invented 1920 x 1080 screens over the real v1 loopback connection."""

import asyncio
import hmac
import json
import os
from pathlib import Path
import sys
import time
import secrets

STAGE = Path(__file__).resolve().parents[1]
EXAMPLES = STAGE.parent / "examples" / "v6_messages"
sys.path.insert(0, str(STAGE.parent / "src"))

from muthis.v6 import contract
from muthis.v6.hub import Hub
from muthis.v6.stage_server import StageServer


class Launcher:
    """A separate one-use channel, held by the launcher across core restarts."""

    async def start(self):
        from websockets.asyncio.server import serve
        self.connected = asyncio.Event()
        self._path = "/?token=" + secrets.token_urlsafe(32)
        self.server = await serve(self._accept, "127.0.0.1", 0, compression=None, max_size=512)
        self.url = f"ws://127.0.0.1:{self.server.sockets[0].getsockname()[1]}{self._path}"

    async def _accept(self, socket):
        if self.connected.is_set() or not hmac.compare_digest(socket.request.path.encode(), self._path.encode()):
            await socket.close()
            return
        self.socket = socket
        self.connected.set()
        await socket.wait_closed()

    async def publish(self, url):
        await self.connected.wait()
        await self.socket.send(url)

    async def close(self):
        self.server.close()
        await self.server.wait_closed()


class DemoHub(Hub):
    """A simulated initial check. The real v1 contract is unchanged."""

    loading = None

    def change_scene(self, turn, op, scene, values):
        if op == "open" and scene == "engine":
            self.loading = time.monotonic()
            self.send(turn, "tool", id=101, name="build", state="started", detail="المحرك")
        return super().change_scene(turn, op, scene, values)

    def receive(self, message):
        accepted = super().receive(message)
        if accepted and message.t == "scene.state" and self.loading is not None:
            elapsed = int((time.monotonic() - self.loading) * 1000)
            self.send(self.live, "tool", id=101, name="build", state="finished", detail="المحرك", ms=elapsed)
            self.loading = None
        return accepted

    def full_state(self):
        rows = json.loads((STAGE / "dev/status.json").read_text(encoding="utf-8"))
        stamp = int(time.time() * 1000)
        return super().full_state() + [
            ("health", dict(row, checked_ms=stamp)) for row in rows
        ]


# Agreed inbound extensions for the demo only. The real contract belongs to the core.
STAGE_MESSAGES = {
    **contract.STAGE_TO_CORE,
    "setting": {"key": (contract.one_of("voice"), True), "value": (contract.number(.7, 1.2), True)},
    "scene.close": {"scene": (contract.name, True)},
}


class DemoServer(StageServer):
    def _receive(self, link, raw):
        try:
            m = contract.unpack(raw, STAGE_MESSAGES)
        except contract.Bad:
            return super()._receive(link, raw)
        if m.t not in ("setting", "scene.close"):
            return super()._receive(link, raw)
        if m.seq <= link.seen:
            return
        if m.seq != link.seen + 1:
            link.deliver("sync", self._hub.live, {})
        link.seen = m.seq
        if m.t == "setting":
            self._hub.voice = m.fields["value"]
        elif m.fields["scene"] == self._hub.scene:
            self._hub.scene, self._hub.scene_state = "", None
            self._hub.loading = None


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


async def deliver(hub, m, sleep):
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


async def replay(hub, size, sleep=asyncio.sleep):
    for m in messages(*size):
        await deliver(hub, m, sleep)


async def run(electron):
    hub = DemoHub()
    server = DemoServer(hub)
    await server.start()
    launcher = Launcher()
    await launcher.start()
    # Never put a URL on the command line, disk or console.
    window = await asyncio.create_subprocess_exec(
        electron, str(STAGE), "--demo",
        env={**os.environ, "MUTHIS_STAGE_URL": server.url, "MUTHIS_STAGE_FEED": launcher.url})

    async def renew():
        previous = server.url
        while window.returncode is None:
            await asyncio.sleep(.35)
            url = server.url
            if not hub.stage_ready and url != previous and not url.endswith("=None"):
                await launcher.publish(url)
                previous = url

    refresh = asyncio.create_task(renew())
    try:
        while window.returncode is None and not hub.stage_ready:
            await asyncio.sleep(0.1)
        if window.returncode is None:
            for m in messages(*screen_size()):
                while not hub.stage_ready and window.returncode is None:
                    await asyncio.sleep(.1)
                if window.returncode is not None:
                    break
                await deliver(hub, m, asyncio.sleep)
        return await window.wait()
    finally:
        refresh.cancel()
        await asyncio.gather(refresh, return_exceptions=True)
        await server.close()
        await launcher.close()


if __name__ == "__main__":
    try:
        sys.exit(asyncio.run(run(sys.argv[1])))
    except KeyboardInterrupt:
        pass

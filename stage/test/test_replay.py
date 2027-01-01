"""Exercise the real one-use socket and both directions of the v1 contract."""

import asyncio
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dev"))
import fake_core as fake
from websockets.asyncio.client import connect
from websockets.exceptions import InvalidStatus


class Replay(unittest.IsolatedAsyncioTestCase):
    async def test_demo_checks(self):
        hub = fake.DemoHub()
        server = fake.DemoServer(hub)
        await server.start()
        self.addAsyncCleanup(server.close)
        async with connect(server.url, proxy=None) as ws:
            rows = [json.loads(await asyncio.wait_for(ws.recv(), 2)) for _ in range(7)]
            self.assertEqual({m["service"] for m in rows if m["t"] == "health"},
                             {"mic", "model", "voice", "docker", "search", "documents"})
            await ws.send(fake.contract.pack("setting", 0, 1, {"key": "voice", "value": 1.2}))
            hub.scene = "circuit"
            await ws.send(fake.contract.pack("scene.close", 0, 2, {"scene": "circuit"}))
            await ws.send(fake.contract.pack("sync", 0, 3, {}))
            self.assertEqual(json.loads(await asyncio.wait_for(ws.recv(), 2))["t"], "turn.start")

            self.assertEqual(hub.voice, 1.2)
            self.assertFalse(hub.scene)

    def test_joint_recording(self):
        for path in (fake.STAGE.parent / "examples/stage_messages").glob("*.jsonl"):
            for line in path.read_text(encoding="utf-8").splitlines():
                self.assertFalse(fake.contract.unpack(line, fake.STAGE_MESSAGES).dropped)

    @unittest.skipUnless(sys.platform == "win32", "Windows display coordinates")
    def test_physical_desktop(self):
        import ctypes
        user = ctypes.windll.user32
        user.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
        old = user.SetThreadDpiAwarenessContext(ctypes.c_void_p(-1))
        try:
            # DESKTOPHORZRES and DESKTOPVERTRES are independent of DPI virtualization.
            dc = user.GetDC(0)
            physical = tuple(ctypes.windll.gdi32.GetDeviceCaps(dc, k) for k in (118, 117))
            user.ReleaseDC(0, dc)
            self.assertEqual(fake.screen_size(), physical)
        finally:
            user.SetThreadDpiAwarenessContext(ctypes.c_void_p(old))

    async def test_socket(self):
        c = fake.contract
        hub = fake.Hub()
        server = fake.StageServer(hub)
        await server.start()
        self.addAsyncCleanup(server.close)
        url = server.url
        async with connect(url, proxy=None) as ws:
            with self.assertRaises(InvalidStatus):
                async with connect(url, proxy=None):
                    self.fail("second connection accepted")
            async def read():
                return c.unpack(await asyncio.wait_for(ws.recv(), 3), c.CORE_TO_STAGE)
            self.assertEqual((await read()).t, "turn.start")
            await ws.send(c.pack("hello", 0, 1, {"scenes": [{"name": "engine"}]}))
            await ws.send(c.pack("sync", 0, 2, {}))
            self.assertEqual((await read()).t, "turn.start")
            await fake.replay(hub, (1280, 720), lambda _: asyncio.sleep(0))
            rows = list(fake.messages(1280, 720))
            self.assertEqual({r.turn for r in rows}, set(range(1, 6)))
            kinds = {r.fields["kind"] for r in rows if r.t == "mark"}
            self.assertEqual(kinds, {"circle", "underline", "arrow", "point"})
            self.assertEqual(sum(r.t == "turn.cancel" for r in rows), 1)
            for n, row in enumerate(rows, 3):
                got = await read()
                self.assertEqual((got.turn, got.seq, got.t, got.fields), (row.turn, n, row.t, row.fields))

            # The joint contract extends the four shapes in the five original recordings.
            for i, (kind, extra) in enumerate([("correct", {"note": "r"}), ("bracket", {"note": "sum"}),
                                               ("number", {"order": 2}),
                                               ("trace", {"step": 4, "say": 1, "on": 3,
                                                          "paths": [[[40, 40], [120, 40]], [[80, 40], [80, 80]]]})], 1):
                fields = dict(id=i, kind=kind, box=[40, 40, 120, 80], **extra)
                self.assertTrue(hub.send(hub.live, "mark", **fields))
                got = await read()
                self.assertEqual((got.t, got.fields), ("mark", fields))
                kinds.add(got.fields["kind"])
            self.assertEqual(kinds, set(c.KINDS))


if __name__ == "__main__":
    unittest.main()

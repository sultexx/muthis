"""Exercise the real one-use socket and both directions of the v1 contract."""

import asyncio
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dev"))
import fake_core as fake
from websockets.asyncio.client import connect
from websockets.exceptions import InvalidStatus


class Replay(unittest.IsolatedAsyncioTestCase):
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
            self.assertEqual({r.fields["kind"] for r in rows if r.t == "mark"}, set(c.KINDS))
            self.assertEqual(sum(r.t == "turn.cancel" for r in rows), 1)
            for n, row in enumerate(rows, 3):
                got = await read()
                self.assertEqual((got.turn, got.seq, got.t, got.fields), (row.turn, n, row.t, row.fields))


if __name__ == "__main__":
    unittest.main()

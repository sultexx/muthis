"""Test shutdown on the live process path without sending a feed or any secrets."""
import asyncio
import os
import secrets
from pathlib import Path
from websockets.asyncio.server import serve


async def main():
    stage = Path(__file__).resolve().parents[1]
    url_path = "/?token=" + secrets.token_urlsafe()
    ended = asyncio.Event()

    async def core(ws):
        assert ws.request.path == url_path
        await ws.recv()
        await ws.close()
        ended.set()

    async with serve(core, "127.0.0.1", 0) as server:
        env = dict(os.environ)
        env.pop("MUTHIS_STAGE_FEED", None)
        env["MUTHIS_STAGE_URL"] = f"ws://127.0.0.1:{server.sockets[0].getsockname()[1]}{url_path}"
        child = await asyncio.create_subprocess_exec(stage / "node_modules/electron/dist/electron.exe", str(stage), env=env)
        try:
            await asyncio.wait_for(ended.wait(), 12)
            now = asyncio.get_running_loop().time
            start = now()
            assert await asyncio.wait_for(child.wait(), 8) == 0
            elapsed = now() - start
            print("A10 no feed, exited after", round(elapsed, 2), "seconds")
            assert 4.8 <= elapsed < 7
        finally:
            if child.returncode is None:
                child.terminate()
                await child.wait()


if __name__ == "__main__":
    asyncio.run(main())

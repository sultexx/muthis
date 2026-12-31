"""Keep one Electron stage through two independent one-use v1 servers."""
import asyncio
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dev"))
import fake_core as fake


async def run():
    stage = fake.STAGE
    electron = stage / "node_modules/electron/dist/electron.exe"
    hub = fake.DemoHub()
    first = fake.DemoServer(hub)
    await first.start()
    launcher = fake.Launcher()
    await launcher.start()
    window = await asyncio.create_subprocess_exec(
        electron, str(stage / "test/restart.cjs"), "--demo",
        env={**os.environ, "MUTHIS_STAGE_URL": first.url, "MUTHIS_STAGE_FEED": launcher.url})

    async def ready():
        async with asyncio.timeout(15):
            while not hub.stage_ready:
                assert window.returncode is None, "stage quit on disconnect"
                await asyncio.sleep(.05)

    await ready()
    hub.begin(15, cancelled=False)
    hub.send(15, "state", value="thinking")
    await first.close()
    await asyncio.sleep(.7)
    assert window.returncode is None, "stage quit on disconnect"
    second = fake.DemoServer(hub)
    await second.start()
    try:
        await asyncio.wait_for(launcher.publish(second.url), 4)
        await ready()
        hub.begin(16, cancelled=False)
        assert hub.send(16, "scene.open", scene="gears", set={"style": "real"})
        assert await asyncio.wait_for(window.wait(), 15) == 0
        print("Same Electron process sent hello again and opened a scene after the restart")
    finally:
        await second.close()
        await launcher.close()
        if window.returncode is None:
            window.terminate()
            await window.wait()


if __name__ == "__main__":
    asyncio.run(run())

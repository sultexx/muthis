# Tests of the stage

## Desktop on Windows

From `stage/`, use Node 22.12 or newer and Python 3.11 or newer. Install once while online.

```powershell
npm ci
npx --no install-electron
python -m venv .venv
.\.venv\Scripts\python -m pip install websockets==17.4
npm start
```

Pick a drop to start the five silent examples. They place marks on your current desktop at
invented positions. They never read the screen or use a microphone. The window closes after
the engine. Set `MUTHIS_DROP` to `pearl` or `nib` to skip the comparison. With a fresh
`MUTHIS_STAGE_URL` in the environment, the same command uses that core instead of the demo.
The URL is private. A disconnected session needs a new URL.

```powershell
npm test
.\.venv\Scripts\python test/test_replay.py
npm run measure
npm run measure -- --positions --scale=1
npm run measure -- --positions --scale=1.25
npm run measure -- --positions --scale=1.5
```

The first two check the protocol, real server, token and replay. The measurement opens the
actual transparent window. It checks native hit testing, capture exclusion with a one-pixel
GDI sample of a synthetic swatch, and mark coordinates in the physical canvas. The scale
option changes Electron's renderer pixel ratio while leaving Windows settings alone.
The full run times two animation frames and a readback of the mark after delivery, checks for late work and idle
CPU, samples five seconds of running engine after warm-up and opens every advertised scene.
Add `--shots` to save only the synthetic renderers in `test/out/`.

## Web prototype

These tests drive the real page in a headless browser. No key or network is needed after setup.

```
cd test
npm ci
npx playwright install chromium      # or set CHROME to an installed Chrome
```

| command | what it checks |
|---|---|
| `node phrases.js` | 88 Arabic phrases over five scenes: what each one does to the state, and what is said back |
| `node hands.js` | skip, slider, undo, tap, drag, «هذه», F9 in the middle of a lesson, going on after it, the style bar, fast scene switching |
| `node bridge.js` | Claude, microphone and voice with stand-ins: unknown keys dropped, a cancelled answer changes nothing, F9 stops the voice |
| `DESK=1 node bridge.js` | the transparent window: options, and where the mouse passes through |
| `node time.js circuit` | seconds taken by every sentence and every drawing |
| `node ev.js engine '<js>'` | runs a snippet inside the stage |
| `node run.js out 1241 682 1 '[["say:خله مخطط",7000,"a"]]' gears` | pictures: action, wait, name |
| `node glb.js` | any GLB with named parts in the four styles (make `gears.glb` first) |
| `python gears.py gears.glb` | a gear pair from tooth counts with build123d (`pip install build123d`) |
| `node spice.mjs` | circuits solved by ngspice inside JavaScript |

`SHOTS` sets the folder for pictures. Software rendering is slow, so the tests stop the drawing and read the state.

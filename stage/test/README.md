# Tests of the stage

## Desktop on Windows

From `stage/`, use Node 22.12 or newer and Python 3.11 or newer. Install once while online.

```powershell
npm ci
npx --no install-electron
npm run studio
```

The studio stays open until closed. It uses the five silent recordings in
`examples/v6_messages`, a simulated editor, simulated service checks and the same ink and
model renderers as the desktop. The sixth scene, the search calculation, is a studio
example only. Click the title bar and drag the scene, resize with the lower right grip,
drag the model to orbit in 3D, use the wheel to zoom and click a part to see its name.
F9 cuts a preview. The studio uses no microphone, live provider or desktop capture.

### Local GLB library

`npm run library` opens the studio on the quadcopter. Search by Arabic or English name,
part number or alias (try `SG90`, `608` or `ESP32-S3`). The comparison button keeps
the current assembly and opens the original engine beside it. Choose a style to change
both. A cut removes real groups listed in `section`. Picking a group shows its function.
Use the lower controls to isolate it, make it transparent, disassemble, reassemble,
change the view, play the demonstration, slow down or undo.

The disk library is `stage/parts/<id>/`. Each assembly has an offline construction
source, its named `<id>.glb` mesh in metres and a `part.json` manifest in millimetres.
Only names and aliases enter the studio menu. The scene reads one model on request
and keeps up to three recently loaded files in process. It can resolve a newly saved
id on the next request. Reopen the studio to refresh its menu. The core can use the
same aliases to select an id. No model code arrives over the socket.

```jsonl
{"v":1,"t":"scene.open","turn":1,"seq":2,"scene":"part","set":{"id":"gear_pair","style":"real","speed":1}}
{"v":1,"t":"scene.set","turn":1,"seq":3,"scene":"part","set":{"sel":"pinion","iso":["pinion"],"speed":0.25}}
{"v":1,"t":"scene.set","turn":1,"seq":4,"scene":"part","set":{"iso":[],"sel":null,"speed":0,"explode":1}}
{"v":1,"t":"undo","turn":1,"seq":5}
```

To author another assembly, start with [the gears](../parts/gear_pair/make.mjs) or
[the sensor](../parts/ultrasonic/make.mjs). Give its folder a lowercase id. Use
[`Assembly`](../parts/make.mjs) for millimetre geometry, materials, bevels, screws,
winding paths, teeth and export. [Electronics](../parts/electronics.mjs) shares the
board and component geometry. Each `part()` defines a separately selectable body,
its function, pivot and extraction vector. Optional intervals sequence the motion.
Use signed speed ratios, an orbit, linkage, cam lift or indicator pulse as needed.
The scene returns moving assemblies to their measured rest pose before separation.
Keep cited product dimensions distinct from the illustrative internal geometry,
gear trains, signal patterns and clearances. These are teaching models.

From `stage/`, rebuild a local source with e.g. `node parts/gear_pair/make.mjs`.
Run `node test/geometry.mjs gear_pair` for its independent mesh check. Run
`npm run parts` for the whole library including size, triangle and time limits.
It saves `test/out/library.png` with one row per model in folder order. Each pair
shows assembled and separated views, in real, ink, blueprint and X-ray order.
See also `<id>-cut.png`, `<id>-sheet.png` and `<id>-pair-<style>.png` in that folder.
The folder is ignored by Git. The original engine remains available as `scene: "engine"`.
Its portable counterpart is `scene: "part"` with `id: "engine"`.

### Motor and engine

`npm run motor` opens the studio directly on the working cutaway beside the four-stroke
engine. Pick a style in the sidebar to change both. Drag either model to orbit it.
Select a motor component in the view or from its list for its name and function.
The local buttons and the following example messages use the same history.

```jsonl
{"v":1,"t":"scene.open","turn":1,"seq":2,"scene":"part","set":{"id":"dc_motor","style":"real","cut":true,"speed":1}}
{"v":1,"t":"scene.set","turn":1,"seq":3,"scene":"part","set":{"sel":"armature","iso":["armature"]}}
{"v":1,"t":"scene.set","turn":1,"seq":4,"scene":"part","set":{"iso":[],"look":{"cover":"xray"},"speed":0.25,"cam":"side"}}
{"v":1,"t":"scene.set","turn":1,"seq":5,"scene":"part","set":{"look":{},"explode":1,"speed":0,"cam":"auto"}}
{"v":1,"t":"undo","turn":1,"seq":6}
```

The arrows follow conventional current from positive to negative. At 6 V with no load,
the specified output is 6,100 rpm. Multiplying by 27/10 × 37/20 gives 30,469.5 rpm at
the motor. The displayed rates are nominal. Only the animation slows down, by 1,200
at speed 1 or 4,800 at 0.25. Disassembly stops rotation. See
[`part.json`](../parts/dc_motor/part.json) for source pages, dimensions and details
of the illustrative internal geometry. Rebuild with `node parts/dc_motor/make.mjs`.

`npm run parts` checks the exported nodes, measurements, joints and sources, sweeps
the mesh pairs along each disassembly interval from the indexed rest pose and checks
clearance at full separation. The desktop check times a first request in an initialized
stage through the first drawn frame and window reveal, then times a second request
after switching from a circuit. It also exercises the panel
controls and message sequence and compares the shaft angles. It saves
`test/out/dc_motor-sheet.png` (assembled and apart) and four `pair-*.png` studio
comparisons. These synthetic pictures stay local.

For the desktop demo, create the environment once.

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install websockets==17.4
npm start
```

The demo places marks at invented positions on the actual desktop. Close it from the tray.
The tray also opens the F9 guide, studio, settings and status. Desktop preferences are local
in the ignored `.local/` directory. Studio changes last only for that preview session.

A launcher can set `MUTHIS_STAGE_URL` for a real v1 server. An optional `MUTHIS_STAGE_FEED`
is a separate one-use loopback WebSocket URL provided by the launcher. Keep this socket open
across server restarts. Each text frame carries one fresh v1 URL. Both addresses have the
same restricted form, with a random port and one-use token. Pass them privately through the
environment and never log them. With a feed the stage waits for the next address. Without one it quits five seconds after disconnecting. See
`dev/fake_core.py` for the launcher and simulated extensions.

```powershell
npm test
.\.venv\Scripts\python test/test_replay.py
.\.venv\Scripts\python test/restart.py
.\.venv\Scripts\python test/exit.py
npm run joint
npm run body
npm run panel
npm run quiet
npm run review -- --full
npm run parts
npm run measure
npm run measure -- --positions --scale=1
npm run measure -- --positions --scale=1.25
npm run measure -- --positions --scale=1.5
```

Node reads every recorded core message in `tests/v6/messages`. The Python checks exercise
the real server, token rotation, reconnection, shutdown and replay. The joint test drives a
real panel from `examples/joint/circuit.jsonl` over four turns, interrupts the third and
checks that the stale update cannot reach the panel. Use `npm run joint -- --record` to
regenerate the outgoing fixture in `examples/stage_messages` from the stage serializer.
Pointer events are synthetic. The native probe checks WS_EX_NOACTIVATE and hit targets
without injecting clicks or changing the foreground application.
The Electron tests sample slide positions, exercise window controls, probe the native panel
edges, lose a WebGL context, open another scene, play all recordings and check all styles.
Use `npm run review` for a shorter pass. The measurement opens the
actual transparent window with an engine panel already visible. It samples system load,
counts GL calls and animation frames in the stationary panel and then runs the engine. It checks native hit testing, capture exclusion with a one-pixel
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

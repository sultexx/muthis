# Tests of the stage

## Desktop on Windows

From `stage/`, use Node 22.12 or newer and Python 3.11 or newer. Install once while online.

```powershell
npm ci
npx --no install-electron
npm run studio
```

Run `npm run desktop` for the silent walk on the desktop. The three nodes, program,
live code, page, guide and jet come from `examples/walk/walk.jsonl`. The circuit
under the first three traces is a local example. Captions and named gestures use
simulated speech and tool events. The demo skips the minute before sleep.
F9 stops the walk. The tray menu replays the
whole walk or starts at a chapter. It also offers the engine, servo and sample runs.
The demo needs no core, key, microphone or external connection.
Hover over the object for 150 ms to reveal its controls. Drag the object to turn it,
drag with the right button to move it, use the wheel to scale it, and double-click
to centre the view. Sheets have separate pin and close buttons. The surrounding
desktop stays available. The pen and the model share one non-activating window.

The studio stays open until closed. It uses the five silent recordings in
`examples/v6_messages`, a simulated editor, simulated service checks and the same ink and
model renderers as the desktop. The sixth scene, the search calculation, is a studio
example only. Click the title bar and drag the scene, resize with the lower right grip,
drag the model to orbit in 3D, use the wheel to zoom and click a part to see its name.
F9 cuts a preview. The studio uses no microphone, live provider or desktop capture.

### Walking explanations

Run the following checks from `stage/`. Each takes the laptop lease individually.

```powershell
node test/lease.cjs node_modules/electron/dist/electron.exe test/teaching.cjs
node test/lease.cjs node_modules/electron/dist/electron.exe test/teaching.cjs --burst
node test/lease.cjs node_modules/electron/dist/electron.exe test/layout.cjs
node test/lease.cjs node_modules/electron/dist/electron.exe test/walk.cjs
node test/lease.cjs node_modules/electron/dist/electron.exe test/jet.cjs
node test/lease.cjs node_modules/electron/dist/electron.exe test/plan.cjs
node test/lease.cjs node_modules/electron/dist/electron.exe test/wake.cjs
node test/lease.cjs node_modules/electron/dist/electron.exe test/wake.cjs --recovery
node test/lease.cjs node_modules/electron/dist/electron.exe dev/desktop.cjs --check
```

The teaching check compares the first frame of 100 marks to simulated sentence
times and checks 30 actual painted points at the end of the answer and 5.3 s
later, then their disappearance by 6.4 s. The burst variant interrupts ten
answers and sends all 30 steps of the next answer immediately. The layout check reuses
recorded target coordinates and text without collecting a desktop image. The
walk check follows code forwards and backwards, cuts a trace and a live sheet,
then samples the page trace after a drag, a zoom and a scroll. The jet check
streams the recipe and sends a second copy in a burst. A normal desktop session
saves completed assemblies under the app's private user data in `recipes/`.
Tests and `--check` redirect their output to the ignored `test/out/private/`.
The plan check compares frame intervals and event loops in both views with
the main loop while the pen moves through 18 changes of presentation.
The wake check delays one asset by 320 ms and counts frame callbacks on
both layers while other commands queue during loading. With `--recovery`
it instead restores a crashed model view and measures frame gaps during
preparation as well as GPU uploads and frame times for the next four openings.

#### Reproducing the frame measurements

Use the same 1920×1080 display at 125% and 144 Hz. Time starts with the main
process stamp. A visible acknowledgement still includes waiting for assets.
Only a single gap between draws counts as a stalled frame. In the delayed
asset check, reusing the queued cancel stamp once reported a 661 ms gap
while the independent frame probe measured at most 94 ms. The test now
compares the two clocks. The endurance recorder also defers percentile
sorting until exit to avoid blocking the main loop at minute boundaries.

The following controlled comparisons on this laptop use median / P95 / P99
in ms. The baseline is the same probe before each fix. For the gap rows
each observation is the worst frame across both views during one opening.

| Probe | n | Before | After |
|---|---:|---:|---:|
| First open, stage 7 to 8 | 8 | 76.5 / 194.9 / 194.9 | 83.0 / 224.5 / 224.5 |
| Repeat open, stage 7 to 8 | 8 | 9.9 / 43.1 / 43.1 | 14.9 / 34.1 / 34.1 |
| Wake, visible including the delayed asset | 8 | 146.7 / 653.7 / 653.7 | 150.0 / 586.1 / 586.1 |
| Wake, frame gap | 8 | 56.2 / 166.7 / 166.7 | 53.6 / 147.2 / 147.2 |
| After recovery, visible | 4 | 110.8 / 220.4 / 220.4 | 133.8 / 233.0 / 233.0 |
| After recovery, frame gap | 4 | 105.9 / 215.3 / 215.3 | 130.4 / 225.1 / 225.1 |
| Style change, visible | 18 | 16.8 / 24.3 / 24.3 | 22.0 / 38.5 / 38.5 |
| Immediate sheets | 12 | 12.5 / 52.7 / 52.7 | 12.3 / 34.8 / 34.8 |
| Cut followed by 30 steps | 10 | 41.0 / 81.7 / 81.7 | 17.5 / 37.0 / 37.0 |

**Open failure in `wake.cjs --recovery`**. The restored part uses the drawing
surface while the other scenes prepare. The engine still uploads 929,400
bytes on first use. An offscreen render reduced this to 36,948 bytes and
the following four frame gaps to at most 93.2 ms. But it froze the restored
view for 2,368 ms in endurance and 2,272 ms in the isolated check. Reverting
it reduced the preparation gap to 120 ms. The next engine opening still
exceeds 150 ms. The original 1,101 ms gap in `plan` had no clock trace
and did not recur in the controlled probe. Its cause remains unconfirmed.

The half hour used 60 openings, 200 changes, 20 interruptions, five lost
connections and one forced model crash. Stage 8 also replayed all 69 walk
messages, with live turn numbers. The following rows count intervals in
each view. Times are in ms. Each late frame exceeded 33 ms.

| Run | n | Median | P95 | P99 | Max | Late |
|---|---:|---:|---:|---:|---:|---:|
| Stage 7 model | 113,280 | 7.1 | 15.3 | 22.2 | 1,100.6 | 172 |
| Stage 8 model | 113,271 | 7.0 | 14.8 | 22.9 | 220.0 | 171 |
| Stage 7 pen | 20,767 | 6.9 | 11.2 | 20.5 | 1,079.4 | 67 |
| Stage 8 pen | 33,837 | 7.0 | 10.8 | 22.2 | 150.4 | 70 |

In the three full runs with the walk, the maximum was 229 ms before the
frame clock fix, 220 ms with the retained code and 2,368 ms with the rejected
offscreen render. The retained run had 20 gaps over 100 ms, down from 32
in stage 7. At minute 5 and minute 30 the process working sets summed to
949.7 and 1,004.7 MiB, up from 918.6 and 993.6. An earlier smaller shadow
map trial raised idle memory from 715.9 to 745.6 MiB and was also reverted.
The burst test followed the half hour. Untimed numbered marks now share
one pending paint, reducing peak canvas clears per frame from 33 to 3. All
four marks in the endurance walk are timed.

The first-open probe used no new GPU programs during 122 measured actions.
Its idle sample rose from 706.2 to 792.5 MiB. The separate idle sample at
11 s of endurance was 783.1 MiB including 317.9 GPU, 134.8 browser, 50.0
utility and 83.5 and 196.8 for the two views. After a minute of inactivity,
the sleeping test with three sheets and a stopped engine used 722.4 MiB
and requested zero frames in 13.5 s.

For the silent movement review, run `node test/lease.cjs node_modules/electron/dist/electron.exe test/clips.cjs --feel`
with FFmpeg available. The test renders twelve three-second clips of the isolated ink page into ignored
`test/out/clips`, then keeps the shuffled key in order.json. Omit --feel for the quarter-speed circle.
First pass: sleep left the crop at 0.4 s and idle lids hid the asymmetric eye at 1 s. After reframing
and lifting the lids, the second mute read in shuffled order was waiting on code, sleep, puzzled, waiting
for an answer, apology, greeting, thinking, pleased, interrupted, running code, pacing, listening.
The pause for an answer is subtle. Check it in context after a question.

### Local GLB library

`npm run library` opens the studio on the quadcopter. Search by Arabic or English name,
part number or alias (try `SG90`, `608` or `ESP32-S3`). The comparison button keeps
the current assembly and opens the original engine beside it. Choose a style to change
both. A cut removes real groups listed in `section`. Picking a group shows its function.
Use the lower controls to isolate it, make it transparent, disassemble, reassemble,
change the view, play the demonstration, slow down or undo.

The disk library is `stage/parts/<id>/`. Each assembly has an offline construction
source, its named `<id>.glb` mesh in metres, a `part.json` manifest in millimetres and a
compressed `<id>.lines` file with precomputed strokes. `node parts/lines.mjs` rebuilds
the strokes for all parts and the two original mechanical scenes.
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
stage through the first drawn frame on the shared surface, then times a second request
after switching from a circuit. It also exercises the model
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

### Timing and recovery

Use the shared laptop exclusively for measurements, tests, builds and installs.
`npm run first` and `npm run endure` wait for the loopback lease on port 47613.
For other commands, run the executable and its arguments after `node test/lease.cjs`,
for example `node test/lease.cjs node_modules/electron/dist/electron.exe test/paper.cjs`.
On Windows, pass the full path of npm-cli.js to Node to wrap an npm script.

- `npm run first` starts a new process, waits 15 seconds and tests all five scenes
  and three parts twice. The table separates the first pass from a repeat in the
  same process. `test/out/first.json` includes gaps from message delivery on each
  page, the first frame following a draw, programs and buffer upload bytes.
  The pen is active throughout. Frame callbacks measure page availability, not
  monitor scanout. Use `-- --engine` to diagnose the first four engine actions.
- `npm run warm` checks preparation and shader reuse during early disassembly.
  `npm run surface` checks rapid replacement, F9, gesture handling and recovery.
  It captures the synthetic model on white and dark backgrounds in four styles.
- `npm run paper` replays the shared examples, checks unsafe text, and supplies
  the two missing speech cues separately. `electron test/react.cjs` samples idle
  frames and CPU with three sheets and a stopped engine, then simulates cursor
  coordinates and drags without moving the system pointer. Pass `--doze` to check
  the smaller character after a real minute of inactivity.
- `npm run endure` needs the Python environment above. It runs for 30 real minutes
  with a local fake core, releases and reacquires the lease halfway, switches
  connections five times and crashes the model renderer once. The full run
  includes all six turns of the walk. Its `test/out/endure.json` records minute
  samples, process memory at rest, long renderer tasks, main-loop delays
  and timestamped gaps for both views. The optional
  `-- --smoke` runs an accelerated plumbing check and writes `smoke.json`.
  Add `--handoff` in smoke mode to force a four-second pause at the midpoint
  and check the next three openings and changes by turn and message sequence.
  During the real run the two 15-minute halves exclude time waiting on the other
  lane. Each missing acknowledgement is reported by turn, reference and type.
  Memory is the sum of process working sets in MiB, including shared pages.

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
real surface from `examples/joint/circuit.jsonl` over four turns, interrupts the third and
checks that the stale update cannot reach the model. Use `npm run joint -- --record` to
regenerate the outgoing fixture in `examples/stage_messages` from the stage serializer.
The stationary performance probe uses a fixed cursor. Pointer events are synthetic. The native probe checks WS_EX_NOACTIVATE and hit targets
without injecting clicks or changing the foreground application.
The Electron tests sample slide positions, exercise model controls, probe native hit targets, lose a WebGL context, open another scene, play all recordings and check all styles.
Use `npm run review` for a shorter pass. The measurement opens the
actual transparent window with the engine already visible. It samples system load,
counts GL calls and animation frames on the stationary surface and then runs the engine. It checks native hit testing, capture exclusion with a one-pixel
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

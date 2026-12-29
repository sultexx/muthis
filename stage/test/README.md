# Tests of the stage

They drive the real page in a headless browser. No key and no network are needed, apart from the packages below.

```
cd test
npm i playwright three@0.172.0 @fontsource/readex-pro @fontsource/playpen-sans-arabic eecircuit-engine@1.9.0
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

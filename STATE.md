# State

Last change: 29 December 2026.

## Stage lane, branch `stage`

- **Implemented task 1, `stage-1`.** Run `npm start` in `stage/`. Pick Pearl or Nib in the five-state
  comparison. The transparent desktop draws four kinds of marks, a timed caption, a tool chip and five
  scenes. The sixth scene (invented search results) stays in the web prototype.
- **Tested** both drops with five invented JSONL turns, including Arabic/English and a mid-stroke cut.
  The fake core uses the v1 Hub and StageServer. A fresh `MUTHIS_STAGE_URL` skips the demo. No live provider tested.
  `npm test` passed 4 protocol cases and `test/test_replay.py` passed 2 Windows and real loopback tests.
- **Measured on Windows, RTX 4060 Laptop, 1920x1080, 144 Hz** with `npm run measure` (see `stage/test/README.md`).
  Running real engine, five warm seconds, 716/717 frame intervals within 20 ms (99.86%), p95 9.7 ms.
  Empty for 4 s, zero frame requests or canvas clears, Electron CPU 0.095% summed over processes.
  Mark 14.1 ms and cancel 28.2 ms including two frames and pixel readback. Scene cancel 21.3 ms.
  No late caption, mark or scene after cancellation, including during scene load.
  Point centre errors 1.08/1.07/1.47 physical px at 100/125/150%. Windows was at 125%, other ratios
  exercised with renderer zoom. Native hit testing passed over ink and the picker. GDI saw the swatch
  underneath a marked pixel. Windows reported capture exclusion on both windows.
  One local page load failed during concurrent software rendering. Three isolated 100% reruns passed.
- **Web tests** passed in Chrome with software rendering. 88 phrases, 20 hands checks, 6 bridge checks,
  DESK bridge, GLB in four styles and SPICE (8 V and 4 V). Hands now waits for the lesson and camera.
- **Reviewed on 29 December, on Linux:** 4 protocol tests and the loopback test passed. The Windows numbers above are the
  ones the lane reported; nobody else has measured them. Found: he jumps between places, three tool names have no form,
  the model cannot be touched, the demo ends too soon, the program quits when the core goes away.
- **The look:** Sultan likes it and wants it developed from what Mut'his is. `stage/study/` is the reference for the body, the
  movement and the tool forms. It replaces Pearl and Nib. It was checked in Chrome only.
- **Next** task 2 of `stage/PLAN.md`, which was rewritten on 29 December: bigger tasks, new numbers for the tags.

## Core lane, branch `v6`

- **Implemented, never run against a real provider:** the whole turn, marks, elements, text recognition, memory, tools,
  the contract, the socket, the overlay stage, two model modules.
- **Tested with stand-ins on Linux:** `tests/v6` 102 passed, 2 failed.
  - `test_the_editors_open_folders_are_read_without_writing`: `front_file.py` drops the leading slash of a path, which is
    right on Windows and wrong on Linux. Check it on Windows.
  - `test_the_times_of_the_provider_are_used`: the stand-in player's `abort` cannot be awaited. The test is wrong.
- **Left:** the first live run, `scripts/race.py` (only `race_screens.py` exists), five recorded message files, sorting
  the old tests, the proof by voice.
- **Blocker for the race only:** the Anthropic key was refused on 30 October and has not been replaced.

## Needed from the other lane

From the core, asked by the stage:

- `contract.py` drops `look`, because its value is a map: `{"look":{"cover":"xray"}}` arrives empty. The stage uses it to
  make one part transparent. Wanted: a flat map from a part name to `ink`, `line`, `real`, `xray` or `off`.

From the stage, asked by the core: nothing yet.

## New dependencies

- Electron 45.8.2 (MIT) hosts the sandboxed transparent window and enforces capture exclusion.
- websockets 17.4 (BSD-3-Clause) reuses the core's one-time socket for the demo.
- Existing three.js 0.172.0 (MIT), eecircuit-engine 1.9.0 (MIT), build123d 0.15 (Apache 2.0),
  Playpen Sans Arabic 6.0.0 and Readex Pro 6.0.1 (OFL), Playwright 1.66.1 (Apache 2.0).

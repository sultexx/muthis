# State

Last change: 29 December 2026.

## Stage lane, branch `stage`

- **Done:** the prototype of the stage is in `stage/`: six scenes (circuit, capacitor, engine, gears, processor, search)
  in four styles. Tested 29 December in a headless browser with software rendering: `phrases.js` 88 of 88,
  `hands.js` and `bridge.js` passed, `DESK=1 bridge.js` passed with a stand-in for the desktop window.
- **Not tested anywhere yet:** smoothness on a real graphics card, a transparent window over real programs.
- **Next:** task 1 in `stage/PLAN.md`.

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

None since the prototype. In use: three.js 0.172.0 (MIT), eecircuit-engine 1.9.0 (MIT), build123d 0.15 (Apache 2.0),
Playpen Sans Arabic and Readex Pro (OFL).

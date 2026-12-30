# State

Last change: 30 December 2026.

## Stage lane, branch `stage`

- **Done:** the prototype of the stage is in `stage/`: six scenes (circuit, capacitor, engine, gears, processor, search)
  in four styles. Tested 29 December in a headless browser with software rendering: `phrases.js` 88 of 88,
  `hands.js` and `bridge.js` passed, `DESK=1 bridge.js` passed with a stand-in for the desktop window.
- **Not tested anywhere yet:** smoothness on a real graphics card, a transparent window over real programs.
- **Next:** task 1 in `stage/PLAN.md`.

## Core lane, branch `v6`

- **Implemented, milestone 1, `v6-m1`.** Start: `$env:PYTHONPATH="src"; .venv-v6\Scripts\python.exe -m muthis.v6`.
  The model is `gpt-6-luna/none`; `MUTHIS_V6_MODEL=gpt-6.1-terra/none` changes it.
- **Tested:** `tests/v6` 168 passed, the whole repository 1,039 passed, on Windows. Live with real providers, 29 and 30
  December: 6 tools, 2 failures on purpose (Docker closed, a missing file), 9 turns on a real
  full-screen page with 9 of 9 marks right, 13 answers with the real voice.
- **Race** (1.91 of 2 USD; no Claude row, there is no key, so the winner is provisional). 40 turns for the times:

| model | answers | marks, gate 27 of 30 | marks in all rounds | tools | first clause, median / P95 | 100 turns | points |
|---|---|---|---|---|---|---|---|
| gpt-6-luna/none | 29/30 | 28 | 216/240, 90% | 12/12 | 0.71 / 1.00 s | 0.047 USD | 95.2 |
| gpt-6.1-terra/none | 29/30 | 30 | 60/60 | 12/12 | 1.31 / 2.15 s | 0.461 USD | 92.3 |

  Luna fails the same marks again and again: `code1.raw`, `code2.elements`, `mix4.quoted`, `code4.raw`.
- **Proof by voice** (recorded questions, real transcriber, stand-in voice with the measured first sound), median / P95, s:

| | n | target | v5 | v6 |
|---|---|---|---|---|
| first word, no tool | 20 | 2.0 | 6.4 | 1.50 / 1.84 |
| first mark | 30 | 2.5 | 6.4 | 1.14 / 1.41, right 27 of 30 |
| end of a pointing answer | 30 | 12 | 37.7 | 5.9 / 9.7 |
| first word of a search | 20 | 4 | 6.8 | 2.5 / 2.9 (stand-in hearing, the credits had run out) |
| end of a search answer | 20 | 15 | 60 to 69 | 9.6 / 10.3 (the same) |
| F9 to silence | 70 | 0.1 | 0.1 | 0.009, longest 0.021 (real player) |

- **Windows elements**, limit 250 ms, first read then median of 5: VS Code 3 in 179 ms, then 101 in 54 (its tree wakes up
  after the first read) · Edge 27 in 54, 41 in 25 · File Explorer 114 in 133, 114 in 72 · Settings 72 in 69, 72 in 33.
- **Old tests:** the ones of v5 alone are in `docs/archive/v5/tests/`. What v6 reuses is still protected in `tests/`:
  addresses and pages (`test_net_*`), search, documents (`test_doc_*`), files (`test_file_reader`), the sandbox, the
  microphone, the voice session (`test_tts_*`), the budget, the captions. Turns, marks, limits and the contract: `tests/v6`.
- **Not proven:** a turn with the real microphone and F9 pressed by hand. The end times rest on a stand-in voice that was
  fitted on 13 real answers.
- **Blockers:** the ElevenLabs credits are 0 until 17 January 2027 (refused as `quota_exceeded`), so v5 and v6 neither
  hear nor speak. The Anthropic key is refused.
- **Fault of v5 on `main`, not touched:** `PcmStreamPlayer.abort()` from another thread can crash the process.
- **Next:** milestone 2, after Sultan has tried this one.

## Needed from the other lane

From the core, asked by the stage:

- `look`: **done**, in the contract and tested. A flat map from a part to `ink`, `line`, `real`, `xray` or `off`:
  `{"t":"scene.set","scene":"engine","set":{"look":{"cover":"xray","bolt":"off"}}}`. `{}` resets every part; a bad entry is
  dropped and named as `look.<part>`; at most 64 parts.
- The proposals of `stage-2`. Nothing is built; this only says whether the shape suits the core:
  - marks `box`, `bracket`, `correct`, `number` with `order` 1–3: **suit**. The model writes notes of up to four words.
  - `mark.replay`: **suits**, if the stage keeps the last marks after `turn.start`: «أعد الرسم» is itself a new turn.
  - `state` with `level`: **suits**, only with `listening` and at most 10 a second, because `state` is repeated by `sync`.
  - `turn.start` with `monitor`: **suits**. The core captures only the main screen today and will leave it out until then.
  - `health`: **suits**, one per service, sent again after `sync`. It belongs to no turn: keep it when `turn.start` comes, and
    take any `turn` number. `ok:false` only after a real check; before one the core sends nothing.
  - `setting`: **suits** for `voice` and `answers`. The voice provider takes 0.7–1.2, so the core answers with the value that it
    really used. `pace` has its own message, whose name stays: use that one. `size` and `corner` stay in the stage.
  - `tool` with `build` around a scene, and `detail` like `lab.py · 9 lines`: **suit**, up to 80 characters.
  - `MUTHIS_STAGE_FEED`: **suits**. Only on 127.0.0.1, and each side drops an address that was used.
- Items of a board: not proposed yet. The answer comes when the shape stands here.

From the stage, asked by the core: nothing yet.

## New dependencies

None since the prototype. In use: three.js 0.172.0 (MIT), eecircuit-engine 1.9.0 (MIT), build123d 0.15 (Apache 2.0),
Playpen Sans Arabic and Readex Pro (OFL).
Core: comtypes 1.5.1 (MIT) reads the elements of Windows; winrt 4.2.1 (MIT) is the text recognition of Windows; openai
3.76.1 (Apache 2.0) is the model race. All pinned in `requirements-v6.txt`.

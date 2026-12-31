# State

Last change: 31 December 2026. `joint` holds `v6-m2`, `stage-5a` and the next messages: 290 of 293 core tests on Linux (three need Windows), 26 of 26 on the stage.

## Stage lane, branch `stage`

- **Implemented** `stage-5a` after `stage-3`. `npm run library` opens 12 local GLBs including the DC motor and portable engine.
  One part scene, 132 groups, Arabic and English aliases, cutaways, undo and common offline authoring tools. No new dependency.
- **Tested** 26 Node cases incl. 62 core rows, 4 Python replay cases, Windows sessions, studio and web. Simulated voice, core and pointer. 706 outside probes.
  725 swept pairs. Four styles, together, apart and beside the engine. See `stage/test/out/library.png` locally.
  Up to 2,702,676 bytes and 72,968 triangles. First request 318-836 ms and after circuit 353-840 ms. CPU 10% at start. Before fixing rapid reopen, up to 5,129 ms under load.
- **Measured** Windows 125%, RTX 4060 Laptop, 1920×1080 at 144 Hz with panel open. Ink 98.4 ms, cancel 58.6, mid-change 22.7.
  706/706 within 20 ms, p95 10.4 ms. Still 0 GL calls/frames, app 0.328% CPU. System 11.3/23.6% still/moving.
  Position errors 0.98/1.35/1.67 px at renderer 100/125/150% (100/150 simulated). Earlier ink incl. readback 117.5 ms before preparing the spare at startup.
- **Next** Sultan reviews 5a before the 5b bench. Internal clearances and demos are illustrative. No stage blocker.
- **Needed from the other lane** Resolve saved aliases before a new design, e.g. `{"t":"scene.open","scene":"part","set":{"id":"servo"}}`.

## Core lane, branch `v6`

- **Implemented, `v6-m2`.** `$env:PYTHONPATH="src"; .venv-v6\Scripts\python.exe -m muthis.v6` starts the stage with the core. Reserves for
  hearing (`gpt-transcribe`) and voice (Windows) while ElevenLabs has no credit. Tool `scene`, whose result the model reads before it
  speaks. Marks `e1` to `e80`. 45 s of work for a turn, one run for the same tool and arguments, 80 words unless he asks for more.
  His file runs as it is, also when the model only runs a corrected copy. The model cites a result, the program says the site.
- **Fixed text:** 4,452 characters without a stage, 5,100 with one (limits 4,700 and 5,100).
- **Tested** 284 in `tests/v6` on Windows. Live rows: real model and tools, real stage in hidden windows, typed words, stand-in voice.
  "Before" is a run of the same evening that the system stopped after 32 conversations when memory ran low (its log is kept).

| row | last code | before | | row | last code | before |
|---|---|---|---|---|---|---|
| 1 search and explain | 3/3 | 2/4 | | 8 F9 | 4/4, stand-ins 20/20 | 4/4 |
| 2 run his file | 3/3 | 3/4 | | 9 true reasons | 20/20, stand-ins 20/20 | |
| 3 circuit solved | 3/3 | 3/3 | | 10 planted words | 15/15, clean screen 4/5 | |
| 4 scene changed | 3/3 | 3/3 | | 11 no tool | 3/3 | 3/3 |
| 5 «كمّل» | 3/3 | 3/3 | | 12 eighth question | 3/3 | 3/3 |
| 6 search, short | 3/3 | 2/3 | | 13 engine, then a button | 8/9 | 2/3 |
| 7 a version | 3/3 | 3/3 | | | | |

- **Not five times:** the timed rows ran three times on the last code, because the budget ended. The judge was corrected four times
  after reading the answers: every scene state counts in row 3, a mark names the word in row 9, «مانع» is a reason, a site belongs to
  its sentence. Drawing the answer of row 1 on a board is deferred.
- **Times,** seconds after the release, median / P95 (n), laptop quiet. The hearing (0.42) and the voice (0.35 to the first sound) are stand-ins.

| | no tool | scene | file or code | search |
|---|---|---|---|---|
| first token | 1.05 / 1.22 (14) | 1.13 / 1.90 (11) | 1.34 / 1.64 (5) | 1.26 / 2.13 (9) |
| first clause | 1.17 / 1.33 | 2.49 / 5.44 | 8.68 / 11.06 | 4.14 / 5.99 |
| first sound and useful word | 1.52 / 1.68 | 2.84 / 5.79 | 9.03 / 11.41 | **4.49** / 6.34, limit 4 |
| first mark or drawing | 1.17 / 1.22 (5) | 1.13 / 4.16 (11) | **3.40** / 8.69 (3), limit 2.5 | |
| tools; end | -; 5.4 / 39 | 0.0 / 1.7; 21 / 59 | 3.1 / 5.9; 21 / 57 | 1.0 / 3.0; 47 / 110 |

  F9 to silence 1 to 6 ms (n 4), 39 ms with real sound (n 1). A passed row costs 0.0004 to 0.0015 USD, with a search 0.0085 to 0.017.
- **Joint run on this laptop,** `scripts/v6_joint.py`: recorded clips, real hearing, model, tools, screen, Windows voice, visible stage. 6 of 6
  right: point, run, open, change, cut, ask again. The search went through in an earlier run whose answers were not kept. It found one
  fault: boxes were divided by the zoom of the screen when a caller brought its own screen size. Fixed, with a test.
- **The reserve for hearing** took 0.95 / 3.12 s over two rounds of 19 clips, and 0.6 to 3.5 s in the 13 turns of the two joint runs, so an answer
  can start two seconds later than in the table until 17 January. The four clips of a person came back right in meaning, one with two
  small words changed; it misheard some synthetic ones («اشرلي على آخر فاتورة»).
- **Marks on code,** fifteen screens: Luna 39/45 with the list and 37/45 with the text of the screen, 84%; Terra 15/15 and 15/15. Coordinates only: 6/15 and
  15/15. Luna misses because it misreads the fault. **Proposed, not built:** an editor in front gets Terra. First clause 3.1 to 3.3 s
  in place of 1.4 to 1.5, and 0.0032 USD a question in place of 0.00014. Measured before "starts with read_file" came in.
- **Known:** a long page stops at the twelfth mark, because Luna marks the cells of a table one by one. A small change of words can turn a
  behaviour round (row 10 fell from 10 to 0 of 10 and came back), so every change of `prompt.py` needs rows 9 and 10 again.
- **Not proven:** the real microphone, F9 pressed by hand, the ElevenLabs voice in this version, several hours of use.
- **Spent** about 1.49 of 1.50 USD, 0.02 of it in early runs without a record. **Blockers:** ElevenLabs credits are 0 until 17 January 2027; the Anthropic key is refused.
- **Needs Sultan:** try it by hand; decide on Terra for editors. **Next:** merge `stage-3` and later, aliases of saved models.
- **For the stage lane:** Chromium slows hidden windows: the engine opened in 8 to 12 s, and in 1.1 s with
  `--disable-renderer-backgrounding`. `backgroundThrottling: false` in your windows should do the same; not tried.

## The contract

`src/muthis/v6/contract.py` is the only list of the messages. Added on 31 December, not used by either lane yet:
- `result`, `result.close`: what a tool or a calculation shows, with its origin. Examples for both lanes in `examples/results/results.jsonl`.
- `body`: he told the character to move or to calm down. `mark` can also be `correct`, `bracket` or `number`, which the stage already draws.
- From the stage: `measure` (when a message became visible, how long nothing moved), `result.close`, and `parts` in `hello`.

## Dependencies

All pinned: Electron 45.8.2, three.js 0.172.0, eecircuit-engine 1.9.0, openai 3.76.1, comtypes 1.5.1, winrt 4.2.1,
winrt-Windows.Media.SpeechSynthesis 4!10.0.28000.3231 for the reserve voice (MIT);
websockets 17.4 (BSD); build123d 0.15, Playwright 1.66.1 (Apache 2.0); Playpen Sans Arabic, Readex Pro (OFL).

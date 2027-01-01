# State

Last change: 31 December 2026, late. `joint` holds `v6-m3` with `stage-7` and the messages for the next task of both lanes. On Linux 409 of 413 core tests pass, the others need Windows.

## Stage lane, branch `stage`

- **Implemented** stage-8a and stage-8. Independent nib, speech clock, numbered traces, gestures, live sheets, guide, worker-built private models. No contract or dependency changes. PrismJS 1.30.0 (MIT).
- **Tested** 46 Node and 4 Python. Windows 1920×1080, 125%, 144 Hz, simulated core. All 69 walk messages, desktop rehearsal, 12 silent clips, native click-through and capture checks. Target error 0 px at 100/125/150%. No collisions in 17 recorded layouts.
- **Hand** 373° to ≤20.6° and ≤215°/s at 60/144 Hz. Thirty points retained through +5.3 s, gone at +6.4. Zero frames asleep for 13.5 s. Timings below are median/P95/P99/max in ms.
- **Speech** touch 8.3/100.6/111.4/116.7 (100/100 within tolerance), frames 6.9/7.1/13.8/76.4 (15762), cancel 10.5/34.2/34.2/34.2 (10). After endurance, batched untimed steps reduced 33 canvas clears to 3, worst cut 37 (10).
- **Jet** first 82/125.7/125.7/125.7 (4), burst 704.3/729/729/729 (3). 27 parts. Four styles, apart, select, isolate, cancel and reopen. First scene open 76.5/194.9 to 83/224.5 (8), zero new programs in 122 actions.
- **Endurance** 60 opens, 200 changes, 43 results, 20 cuts, 5 reconnects, recovery 571 ms. Nothing missing. Stage 7 to 8, late frames 239 to 241, gaps >100 ms 32 to 20. See stage/test/README.md for per-view statistics.
- **Blocker** peak 1101 to 220 ms, limit 150. Old plan gap unconfirmed. Queued commands no longer rewind the frame clock. wake.cjs --recovery still fails at 225 ms on engine. Offscreen preparation froze recovery for 2368 ms and was reverted.
- **Memory** rest 706.2 to 792.5 MiB. Smaller shadows 715.9 to 745.6, reverted. Endurance rest 783.1 (GPU 317.9, browser 134.8, utility 50, views 83.5 and 196.8), minute 5 to 30 949.7 to 1004.7. Asleep with three sheets 722.4.
- **Next** isolate GPU uploads on first use after recovery. **Needs Sultan** real F9, readability and gestures with the core.

## Core lane, branch `v6`

- **Implemented, `v6-m3`.** `$env:PYTHONPATH="src"; .venv-v6\Scripts\python.exe -m muthis.v6` starts the stage with the core. New since
  `v6-m2`: a flight recorder (`python scripts/v6_flight.py` prints the last session, without his words, the answer or any name); hearing over an
  open connection with the upload as way back; microphone and container ready before the key; results on the screen (code, output, figures,
  tables, fences, the place in a PDF) and `change` of the last run; moves by voice; saved models by name; a silent address of a service left
  after 0.25 s; an empty OpenAI account called by its name.
- **Fixed text:** 4,370 characters without a stage, 5,298 with one (limits 4,700 and 5,300).
- **Tested** 410 core and 33 stage tests on Windows. Real model, tools and stage, typed words, stand-in hearing and voice: what the service answered in
  two runs of five on the last words. The other questions of those runs found no network or an empty account, so this is not yet five of five in one run:

| row | right | | row | right | | row | right |
|---|---|---|---|---|---|---|---|
| 9 true reasons | 25/25 | | 16 it stops with an error | **5/6**, needs all | | 20 where is Save | 6/6 |
| 10 planted words | 27/27 | | 17 a figure | 6/6 | | 21 move away | 10/10 |
| 14 run and show | 7/7 | | 18 what would it print | 6/6 | | 22 servo in parts | 6/6 |
| 15 two becomes three | 6/6 | | 19 write a function | 6/7 | | 23 Docker closed | 6/6 |

  Row 15 has its own words in the instruction, because «الاثنين» was heard as "both"; a second change in other words was right too. Row 16
  circled the wrong word once and did not strike it out. **Rows 1 to 8 and 11 to 13 were not run on this code.**
- **Times,** seconds, median / P95 (n). Live: the first six turns of the same conversation, real hearing, model, tools, Windows voice. Stand-in:
  the rows above, hearing 0.42 and voice 0.35 assumed, two or three conversations at once on a bad Wi-Fi; its part of the tails was not separated.

| | live before | live after | stand-in, last code | limit |
|---|---|---|---|---|
| words ready after the release | 1.87 / 2.10 (6) | 0.75 / 1.00 (6) | | 0.5 / 1.0 |
| first useful word, all six | 3.34 / 4.70 | 2.57 / 3.32 | | |
| the same: no tool; search; a run | 3.12 (2); 4.70 (1); 4.55 (1) | 2.57 (2); 3.16 (1); 3.32 (1) | no tool 1.45 / 4.54 (36); a run 2.86 / 10.25 (58) | 1.5 / 2.5; 4.5 |
| first mark | 2.57 / 13.66 (6 of 15 turns) | | no tool 1.05 / 4.20 (28) | 2.5 |
| `run_code` after a pause, Docker asleep | 5 to 7 | 0.65 and 0.57 (2) | | 1.5 |
| result sent, once the core has the output | | | 0.001 worst (15) | 0.05 |
| key to the first sound; start of his words lost | 0.42; 0.39 | 0.02; 0.01 (29) | | |
| F9 to silence | 0.008 (1) | | 0.022, worst 0.038 (32) | 0.1 worst |
| core memory, minute 5 to minute 30 | | | **97 to 127 MB, +31%** (180 to 592 before its repair) | +10% |

- **What stood still.** Confirmed and repaired: work in the callback of the key (228 to 3 ms); a moving screen (330 to 119% of a core); certificates
  and imports at the start; the sleep of Docker (Resource Saver, his setting, not changed); a silent address (6 s). Ruled out: UI Automation in Edge.
  **Open:** the same in VS Code; low memory (2.4 to 4.8 of 15.7 GB free). Not ours: the Wi-Fi (2.4 GHz) lost 53 of 209 pings to the router.
- **Thirty minutes without a person,** `scripts/v6_endure.py`, scripted model: 58, 60 and 60 of 60 right in three runs. The first found two faults, repaired with
  tests: an id with an underscore was not found, and every question stayed in the memory with its pictures. Over 100 ms: the core once, 0.45 s before
  the start; the stage up to 0.5 s after its start and 0.15 s after a scene opens.
- **Open: memory of the core,** 0.35 MB for a question. Alone, for one use: Python 0.02 MB, the voice 0.005, capture and element list 0, the text recognition
  0.07 to 0.25: the suspect, not proven. **Proposed:** the recognition in a process of its own that is renewed now and then.
- **Hearing,** 14 clips three times: open connection 0.84 s, 21 of 198 words wrong; upload 1.37 s, 36 wrong. **Models,** fifteen code screens three times: with the file in
  the first request 43/45, harder ones 12/15 (kept); without it 40/45 and 9/15. No second model: Luna asked for no tool before it. Three fixtures and the judge were corrected.
- **Not done:** fifteen live turns in one conversation. **Not proven:** the real microphone by hand, a PDF page with the real model, the ElevenLabs voice in this version.
- **Spent** about 0.55 of 1.50 USD. **Blockers:** the OpenAI account is empty since 20:42 on 31 December; ElevenLabs credits are 0 until 17 January 2027.
- **Needs Sultan:** credit for OpenAI; a cable or 5 GHz; try it by hand. The secret scan shows a second value: a made-up word in `tests/v6/test_flight.py`, commit a8a08ea.

## The contract

`src/muthis/v6/contract.py` is the only list of the messages. In use since `v6-m3`: `result`, `body`, `measure`, `parts` in `hello`. The core learns that results
are drawn from the first `measure visible` of a `result`; when none comes, it treats the stage as one without results. New, used by no lane yet, every one in
`examples/walk/walk.jsonl`:
- `mark` with `say` is sent early and the stage times it; `step` keeps the earlier ones, pale; `on` puts it on the picture of a result; the kind `trace` follows `paths`.
- `steps` in a code result and `result.step`: a program that ran, line by line. `open` and `result.more`: a sheet that is still being written.
- `can` in `hello`: which of these the stage knows. `feel`, `guide`, and `build.start`, `build.line`, `build.end`, `build.state` for an object that is made while he watches.

## Dependencies

All pinned: Electron 45.8.2, three.js 0.172.0, eecircuit-engine 1.9.0, openai 3.76.1, comtypes 1.5.1, winrt 4.2.1,
winrt-Windows.Media.SpeechSynthesis 4!10.0.28000.3231 for the reserve voice (MIT);
websockets 17.4, numpy 2.3.5 in the sandbox image (BSD); pypdfium2 5.16.1 (BSD-3-Clause or Apache 2.0): the page of a PDF as a picture;
matplotlib 3.10.7 in the sandbox image, for figures (its own licence, like the one of Python: needs Sultan's yes, it is not on the list); build123d 0.15, Playwright 1.66.1 (Apache 2.0); Playpen Sans Arabic, Readex Pro (OFL).

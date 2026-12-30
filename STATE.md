# State

Last change: 30 December 2026. `v6-m1` and `stage-2` are joined in this commit. No code was changed by the join.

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

- **Implemented, `v6-m1`.** `$env:PYTHONPATH="src"; .venv-v6\Scripts\python.exe -m muthis.v6`. The model is `gpt-6-luna/none`,
  provisional; `MUTHIS_V6_MODEL=gpt-6.1-terra/none` changes it. `tests/v6` 168 passed on Windows, the whole repository 1,039.
- **Race,** recomputed from the raw records on 30 December. One question at a time, no conversation before it:

| model | answers | marks | on 5 code screens | on the other 25 | first clause, median / P95 | 100 turns |
|---|---|---|---|---|---|---|
| gpt-6-luna/none | 228/235 | 331/375, 88% | 33/63 | 298/312 | 0.71 / 1.00 s | 0.05 USD |
| gpt-6.1-terra/none | 43/45 | 75/75 | 13/13 | 62/62 | 1.31 / 2.15 s | 0.49 USD |

- **Times after the release,** recorded questions, real model, stand-in voice unless it says real, median / P95:
  first word 1.50 / 1.84 s (n 20); with the real voice 1.55 s, slowest 2.34 (n 6). First mark 1.14 / 1.41 s (n 30), right 27 of 30.
  First word of a search 2.95 / 4.50 s over the 58 saved turns of 30 December; the 20 turns behind the 2.5 / 2.9 of `v6-m1` are not
  in the records. F9 to silence under 0.02 s.
- **Not proven:** the real microphone and F9 pressed by hand, a second turn in one conversation, a scene opened by a real model.
- **Blockers:** the ElevenLabs credits (Starter, 61,710 a month, shared with his other work) are 0 until 17 January 2027, so nothing
  hears or speaks. The Anthropic key is refused.
- **Fault of v5 on `main`, not touched:** `PcmStreamPlayer.abort()` from another thread can crash the process.
- **Next:** milestone 2, the first joint turn. Its prompt comes from Sultan.

## Review of 30 December

Core and stage ran together on Linux: the real core, the real window, stand-in model, ears and voice. All 62 recorded messages of the
core were taken, and the contract dropped nothing that the stage sent. What failed:

1. A scene closes when he stops speaking, and F9 closes even a pinned one. The core goes on believing that it is open, sends
   `scene.set` to nobody and counts that as an answer (`window.cjs` `draw`, `turn.py` `_piece`).
2. The new facts of a scene arrive after the answer, so the model cannot know them. `{"R2":6}` silently becomes 100 ohm (`core.js` `clean`).
3. A mark goes with its own sentence, 2.2 s after it appeared, 3.3 s before he had finished.
4. `AFTER_SEARCH` orders "one sentence of at most 12 words" after every search, also for «ابحث واشرح لي». Few records: a page was
   opened 7 times of 10 just before a 12-word rule came, 0 of 5 after it, and the last saved answer quotes latestat.com.
5. Luna's 30 wrong marks on code, by cause: 11 took an element number for a line number (he says line 4, `[[circle 4]]` lands on
   the menu View); 13 were on the right line, 6 to 44 px beside the word, all of them where the program had neither a list nor the
   text of the screen; 3 were wrong answers; 2 hit the other `3000`; 1 was right and judged wrong. With a list or text: 24 of 40.
6. The fourth mark and all after it are dropped without a word (`MAX_MARKS`). In `tests/v6/messages/05-dash2.jsonl` the last 52 of 75
   seconds have no mark, and sentences lost their subject.
7. On 29 December 4 of 5 runs of a broken file ran the model's own corrected copy (`exit 0`), and he said that the file had failed.
8. A search for one version number was right 15 times of 19. Earlier, 1 of 10 read its own reasoning aloud for 95 s (the date was missing).
9. The slider «سرعة الرسم» also changes the voice: `pace` means the pen in the stage and the voice in the core.
10. `exit 1` has the green dot of success, and a failed tool shows no reason. A still panel draws on every frame.

## The contract: agreed for the next milestone

The core lane owns it and adds this to `contract.py`. The stage works against this table until then. Every old name stays.

| direction | message | meaning |
|---|---|---|
| rule | a scene | belongs to the session. Only `scene.close`, another `scene.open` or a lost connection ends it, never `turn.start`, `turn.cancel` or `idle`. After `turn.cancel` nothing of the old turn changes it |
| stage to core | `{"t":"scene.close","scene":"circuit"}` | he closed it, or it broke |
| stage to core | `scene.state` with `"pointing":"piston"` | the part under his mouse, `null` when the mouse leaves. When it changes, at most 5 a second |
| stage to core | `scene.state` with `"dropped":["R2: 6 -> 100"]` | also a value that was changed to fit |
| stage to core | `{"t":"setting","key":"voice","value":1.1}` | after `hello` and after a change; 0.7 to 1.2. `pace` is the pen only |
| core to stage | `{"t":"health","service":"docker","ok":false,"checked_ms":1798614000000,"hint":"مقفل"}` | after a real check, and again after `sync`. Services: mic, voice, model, search, docker, documents |
| core to stage | `state` with `"level":0.32` | with `listening`, at most 10 a second |
| core to stage | `tool` named `build` | around a scene that loads: `started`, then `finished` with the first `scene.state` |
| core to stage | `tool` `detail` | `Docker · area.py · exit 1`. A failure ends with one of: `not running`, `missing`, `refused`, `timeout`, `too_big`, `unsupported`, `no_text`, `no_credit`, `HTTP 403`, `failed` |
| process | `MUTHIS_STAGE_URL` | the core starts the stage, ends it, and starts it again with a new address. Without a feed the stage quits 5 s after its socket closed |

## Dependencies

All pinned: Electron 45.8.2, three.js 0.172.0, eecircuit-engine 1.9.0, openai 3.76.1, comtypes 1.5.1, winrt 4.2.1 (MIT);
websockets 17.4 (BSD); build123d 0.15, Playwright 1.66.1 (Apache 2.0); Playpen Sans Arabic, Readex Pro (OFL).

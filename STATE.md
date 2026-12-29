# State

Last change: 29 December 2026.

## Stage lane, branch `stage`

- **Implemented task 2, `stage-2`.** From the clone run `npm --prefix stage run studio`. It stays open until closed.
  The studio holds the first example for review. Pick another item or use the controls. Light and dark mock desktops,
  5 silent turns, 8 marks, the study drop, tool evidence, panels, the F9 guide, settings and status are available.
  The five desktop scenes and the studio-only simulated search calculation have four styles each.
- Run `npm --prefix stage start` for the protected desktop. The local demo stays in the tray. A launcher providing
  `MUTHIS_STAGE_URL` uses the real socket. All examples use local stand-ins. No live providers tested.
- **Tested** on Windows with the commands in `stage/test/README.md`. 15 Node and 3 Python tests passed.
  Studio played all five recordings, checked 24 scene/style pairs, mark expiry, replay, a supplied test
  audio level, silent listening and a simulated minute of inactivity. Reduced motion tested in the motion unit test.
  Protocol tests cover 80 ms tools held for 600 ms, failures, concurrent tools and stale frames after cancellation.
  The same Electron process reconnected to a replacement v1 server via the demo launcher. A simulated WebGL context
  loss closed only the panel. A new scene opened. Camera, selection, move, resize, pin, close and tray windows tested.
  Web prototype passed phrases, hands, bridge, DESK, GLB and SPICE (8 V and 4 V) in Chrome and Node.
- **Measured** RTX 4060 Laptop, 1920×1080 at 144 Hz, Windows 125%. Engine in `real`, 5 s after warm-up, 720/720 frames
  within 20 ms, p95 8.6 ms. Idle over 4 s, 0.065% CPU, zero frame requests or canvas clears.
  First visible ink 48.1 ms and cancellation 31.1 ms including two frames and readback. Scene cancel 21.7 ms.
  357 slide samples, max step 43.26 DIP, below the time-based speed bound. F9 left no previous ink or caption.
  Point errors 0.95/1.35/1.32 physical px at 100/125/150% renderer scale, Windows set to 125%.
  Windows reported capture exclusion on the overlay and panel. GDI saw only the synthetic swatch below the mark.
  Native hit tests passed inside the panel and at 706 points outside, including each edge.
- **Limits** one real screen. Monitor choice tested with simulated negative coordinates and mixed scale.
  Live integration needs the core extensions below. Status is grey until checked. Voice and answer preferences are
  stored locally. An admitted URL is single-use. Without a fresh one the stage waits.
- **Next** Sultan reviews the studio, then task 3, the board. No new dependencies.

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

- Proposed extensions below omit the v1 envelope. Keep existing id and monitor-local physical box limits.
- Several lines use `{"t":"mark","id":1,"kind":"box","box":[40,90,430,210],"say":1}`. Include say for a timed explanation.
- Bracket with a required 1–60 character note `{"t":"mark","id":2,"kind":"bracket","box":[40,90,430,210],"note":"total"}`.
- Correction with the same note limit `{"t":"mark","id":3,"kind":"correct","box":[60,80,140,110],"note":"print"}`.
- One integer 1–3 per step `{"t":"mark","id":4,"kind":"number","order":1,"box":[80,70,140,120]}`.
- On «أعد الرسم» send `{"t":"mark.replay"}`. A cancellation forgets the last mark.
- Optional live RMS normalized to 0–1 `{"t":"state","value":"listening","level":0.32}`. Omit when unavailable.
- Choose a screen on start and sync via `{"t":"turn.start","monitor":[-960,540]}`, a global physical point, two integers ±32768. Default primary.
- Report `{"t":"health","service":"mic","ok":true,"checked_ms":1798500000000,"hint":"Hold F9"}` after each check.
  Services mic, voice, model, search, docker, documents. Boolean ok, positive Unix ms up to now + 60 s, one line ≤120 chars.
- Exchange one preference per message `{"t":"setting","key":"voice","value":1.1}`. Send an initial value to opt in.
  Numeric voice/pace 0.5–2, size 0.5–1.2, answers short/full, corner top-left/top-right/bottom-left/bottom-right.
- Send `{"t":"tool","id":101,"name":"build","state":"started","detail":"Engine"}`, then finished on scene.state or failed on error.
- Give provider, domain, exit or file and pages/lines when known in tool.detail, e.g. `{"t":"tool","id":2,"name":"read_file","state":"finished","detail":"lab.py · 9 lines","ms":80}`.
- Launcher keeps a private one-use loopback `MUTHIS_STAGE_FEED` connection open across server restarts. Send a new
  `ws://127.0.0.1:<port>/?token=<new>` text frame per restart. See `stage/dev/fake_core.py`. Never log either address.

From the stage, asked by the core: nothing yet.

## New dependencies

- Electron 45.8.2 (MIT) hosts the sandboxed transparent window and enforces capture exclusion.
- websockets 17.4 (BSD-3-Clause) reuses the core's one-time socket for the demo.
- Existing three.js 0.172.0 (MIT), eecircuit-engine 1.9.0 (MIT), build123d 0.15 (Apache 2.0),
  Playpen Sans Arabic 6.0.0 and Readex Pro 6.0.1 (OFL), Playwright 1.66.1 (Apache 2.0).

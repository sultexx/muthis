# The stage: plan

Four tasks, in this order. Each one ends with something Sultan can open and judge. Save it the way `AGENTS.md` says,
report, and stop. He starts the next one.

## What is agreed

- **Mut'his is a drop of ink** that moves, writes and draws. He is not a chat window.
- **Four styles, one key `style`:** `ink` draws by hand in front of you, `plan` is a blueprint with real dimensions,
  `real` is metal, plastic and light, `xray` shows what is inside. Any model with named parts gets all four from
  `sketch.js`, `styles.js` and `model.js`.
- **Look:** handwriting `Playpen Sans Arabic`, interface `Readex Pro`, ink `#12272b`, coral `#f2380a` for Mut'his and
  what he points at, teal green for emphasis, a warm yellow only for dimensions on the blueprint.
- **State, not commands.** A scene has a small state. The brain says what changes, the stage animates the difference, and
  undo is the state before. The model never writes drawing code.
- A lesson is a list of steps, so it can be cut and continued. He sets the pace.

These stay as they are. Read `core.js`, `model.js`, `kit.js` and `scene-engine.js` before you write anything: the engine
scene is the quality bar for everything below. To see it, follow `test/README.md`, then:

    node run.js out 1280 720 1 '[["",3000,"ink"],["say:خله حقيقي",9000,"real"],["say:فكّه",7000,"apart"],["say:خله مخطط",9000,"plan"],["say:بالأشعة",9000,"xray"]]' engine

The numbers below are targets. Measure them on Sultan's laptop (RTX 4060) and report what you got, also when it is worse.

## Task 1. Mut'his on the desktop  (tag `stage-1`)

A transparent window over the real screen, in `stage/desktop/`. First candidate: Electron (MIT).

- Only Mut'his is visible: the drop, his marks, one line of caption, the tool chip, and a scene when one is open. The
  painted wallpaper, the fake window and taskbar, the row of tabs, the example question and the invented search results
  belong to the web prototype, not to this window. Keep the prototype working beside it.
- The drop has a clear shape for each state: idle, listening, thinking, speaking, and pointing. Nobody has designed
  these yet. Show Sultan two proposals side by side and let him choose.
- Marks are drawn by the pen, not stamped: `circle`, `underline`, `arrow` with a note in handwriting, `point`.
- It connects to the core's socket. The address with its one-time token comes from `MUTHIS_STAGE_URL` and is never logged.
  Follow `contract.py`: `hello` first, `turn`, `seq`, `sync` after a gap, and drop everything from an old turn.
- `stage/dev/fake_core.py` stands in for the core. It packs its messages with the real `contract.py` and replays
  `examples/v6_messages/*.jsonl`: five invented screens, one of them in Arabic and English, and one turn that is cut in
  the middle. No key, no microphone.
- `npm start` in `stage/` shows the window with the fake core. This is how Sultan looks at it.

| target | |
|---|---|
| engine scene at 1920x1080 | 95% of the frames within 20 ms |
| nothing to show | no frame is drawn, processor below 1% |
| a mark after its message | visible within 100 ms |
| `turn.cancel` | everything of that turn gone within 100 ms, and nothing arrives late |
| position of a mark | within 3 pixels at 100%, 125% and 150% display scaling |
| mouse | goes through to the program below, except over a panel that is meant to be touched |
| screen capture | the window is not in it, so the core never sees its own drawing |

If Electron misses a target, find out why, then measure one other way before you choose.

Known traps: message boxes are physical pixels of the captured monitor, while Electron counts in scaled ones. Fonts and
three.js come from the internet in the prototype and must be local files here. The page may reach `ws://127.0.0.1` and
nothing else, with `contextIsolation` and `sandbox` on. `claude.use(...)` in `talk.js` exists only inside claude.ai.

## Task 2. A board for any question  (tag `stage-2`)

The most important missing piece: the scenes that exist were all prepared in advance. The board lets Mut'his explain
anything by writing and drawing it.

- One scene, `board`. The brain sends short items: `text`, `math`, `line`, `arrow`, `circle`, `box`, `curve`, `axes`.
- The brain says what and how things relate, never pixels: `{"id":"b","kind":"math","tex":"I = V/R","place":"below:a"}`.
  The stage measures, places and avoids overlaps.
- Everything is written by the pen, in the order it is said, with the sentence it belongs to and at his pace.
- Handwritten mathematics: fractions, powers, indices, roots, Greek letters, units. An Arabic sentence runs right to
  left, and the equation inside it left to right.
- Point at an item, mark it, erase it, undo, and go on after a cut. Styles `ink` and `plan`.
- `contract.py` refuses nested values inside `scene.set`, so the items need their own message. Propose its schema and its
  limits in `STATE.md`, and use it in the fake core.
- `examples/boards/*.json`: 20 boards. Eight on circuits, electronics and logic, six on calculus and physics, three on how
  a program runs, three on everyday questions.

Done when a test proves for all 20 that nothing overlaps, nothing leaves the board and no text is smaller than 22 pixels,
the first stroke comes within 150 ms, every calculation shown is correct, and each board can be followed without sound.

## Task 3. The part library  (tag `stage-3`)

Real things he can ask for and take apart by voice.

- One folder for each, `stage/parts/<name>/`: `make.py` (build123d) or the source, `<name>.glb` with named parts, and
  `part.json`: Arabic name, and for every part its Arabic name, one sentence about what it does, material, direction and
  order when it comes apart, joints and ratios, views, facts with the page they come from, and the licence.
- One scene, `part`, opens any of them. A new part needs no new JavaScript.
- By voice, through the same state: apart, together, only this part, make this one see-through, cut it open, run it,
  slower, from the side, what is this, undo.
- **Order:** DC motor with its gearbox, ESP32-S3 board, servo, gear pair, battery, drone. Then the engine that exists, in
  the same format, which proves that the format can hold the best scene.
- **Make the DC motor first and show it to Sultan before the others.** This is the only stop inside a task.
- **Quality:** real dimensions in millimetres from a datasheet, rounded edges, screws, windings, bearings, real materials,
  and a real inside: a cut shows what is there. Put it beside the engine in all four styles. If it looks like boxes and
  cylinders, it is not finished.
- Only shapes made here, or models whose licence allows it. No logos.
- At most 3 MB and 150,000 triangles for each. Opens within 1 second.

## Task 4. Models from numbers  (tag `stage-4`)

- **Any circuit from its values.** Input: up to 16 short lines such as `R1 S A 1000`, which already pass the contract as a
  list of text. `eecircuit-engine` solves it in a worker, and the stage lays it out by itself: hand-drawn and blueprint
  schematic, and a real board. Change one value and only the difference moves. Direct current first, then a capacitor
  over time. Check against known answers: 12 V, R1 1k, R2 4k, R3 2k, R4 2k gives 8 V and 4 V.
- **Parts from parameters.** `build123d` with checked numbers, never code written by a model: a gear pair from its teeth,
  a bracket, an enclosure for a board. The same numbers return the stored file. A new one within 3 seconds.
- A value outside what is possible gets a clear answer, not a broken shape.

## After task 4: connect it to the core

This needs both lanes and Sultan's keys. Do not start it. Leave in `STATE.md` what the core has to send, with one example
message for each, and the exact command that starts the window.

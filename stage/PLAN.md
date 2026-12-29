# The stage: plan

The stage lane owns everything Sultan sees: the character, the marks, the windows, every scene, every 3D model. The core
lane owns everything that hears, thinks, searches and speaks.

Five big tasks are left, in this order. Work through a whole task, commit after every part of it, then save the way
`AGENTS.md` says, report, and stop. Sultan looks, and starts the next task in a new chat.

| task | what comes out | tag |
|---|---|---|
| 1 | the transparent window over the real screen | `stage-1`, done |
| 2 | the character and the whole interface | `stage-2` |
| 3 | a board for any question | `stage-3` |
| 4 | the part library: a pilot, then the first twelve | `stage-4` |
| 5 | the library to 60 parts, in five batches | `stage-5a` to `stage-5e` |
| 6 | models from numbers | `stage-6` |

## What is agreed

- **Mut'his is a drop of ink** that slides, writes and draws. He is not a chat window.
- **Four styles, one key `style`:** `ink` draws by hand in front of you, `plan` is a blueprint with real dimensions,
  `real` is metal, plastic and light, `xray` shows what is inside. Any model with named parts gets all four from
  `sketch.js`, `styles.js` and `model.js`.
- **Look:** handwriting `Playpen Sans Arabic`, interface `Readex Pro`, ink `#12272b`, coral `#f2380a` for Mut'his and
  what he points at, teal green for emphasis, a warm yellow only for dimensions on the blueprint.
- **State, not commands.** A scene has a small state. The brain says what changes, the stage animates the difference, and
  undo is the state before. The model never writes drawing code.
- A lesson is a list of steps, so it can be cut and continued. He sets the pace.
- **Nothing on the screen may claim more than what happened.** A tool form, a site name, a time or a green dot is shown
  only from a message of the core.

The engine scene is the quality bar for every model. To see it, follow `test/README.md`, then:

    node run.js out 1280 720 1 '[["",3000,"ink"],["say:خله حقيقي",9000,"real"],["say:فكّه",7000,"apart"],["say:خله مخطط",9000,"plan"],["say:بالأشعة",9000,"xray"]]' engine

The targets of task 1 hold for good: 95% of the frames within 20 ms, processor below 1% when nothing moves, a mark within
100 ms, everything gone within 100 ms after `turn.cancel`, marks within 3 pixels at 100, 125 and 150%, and the window never
in a screen capture. Measure again at the end of every task, and report what you got, also when it is worse.

## Task 2. The character and the whole interface  (`stage-2`)

The review of `stage-1` found the window solid and the character still a picture that is placed on it: he jumps from one
place to the next without a way between them, his tool chip does not know `run_code`, `open_page` and `ask_document`, a 3D
model cannot be touched, the demo ends before Sultan has seen it, and the program quits when the core goes away.

**The reference is `stage/study/`:** open `index.html` through any local web server and press every button. `drop.js` is the
body: one outline of 96 points that becomes other outlines. Take it as it is or write it better, but keep the idea. It
replaces both proposals of task 1.

The name comes from the Saudi word for slipping, and that is how he moves.

**2.1 The body.**
- He slides from where he is to where he is needed, overshoots a little, and leaves a wet trail that dries. He never
  jumps, also not between a mark, the caption and his corner. Under Windows' reduced motion setting he fades instead.
- The nib at his tip touches the exact end of the stroke. He never covers the word he points at, the caption, or the text
  under the user's own cursor. He looks where he is going, then at what he points at.
- He rests in the corner Sultan chose. After a minute without a turn he dozes off, and then nothing is drawn.
- Listening follows the real level of the voice if the core sends it. Without it, a calm surface: never a fake level.
- `F9` in the middle of anything: a small splash, and he gathers again.

**2.2 The tools.** While a tool runs he is that tool, and he turns back when it ends. Two at once stand side by side.

| `tool.name` | form | proof line under it |
|---|---|---|
| `search` | magnifier | Tavily, then the site it used and the time |
| `open_page` | magnifier over a page | the site, then the time |
| `run_code` | container with a prompt | Docker, then the result of the run and the time |
| `read_file`, `ask_document` | page being scanned | the file name, then what was read |
| `look` | eye | a new picture of the screen |
| a scene that loads | cube | the name of the model |

- `started`, `finished` and `failed` of the `tool` message are the only source. A tool that ends in 80 ms is still shown
  for 600 ms, so that it can be seen, without holding up the marks or the caption.
- `failed`: he melts, and the line says what did not work in plain Arabic. An unknown tool name gets the plain drop with
  its name, never the form of another tool.

**2.3 The marks.** `circle`, `underline`, `arrow` and `point`, drawn by the nib. Add to the drawing side, and propose the
message for each in `STATE.md`: a box around several lines, a bracket with a note, a cross through a mistake with the right
word written above it, and numbers 1, 2, 3 for an order. A mark that only points fades after 3 seconds. One that explains
stays until the sentence it belongs to is over. "أعد الرسم" draws the last one again.

**2.4 The panel.** The scene opens in a panel that belongs to the desktop: it grows out of the drop, can be moved, resized,
pinned so that it stays after the turn, and closed. The mouse works inside it: turn the model, zoom, click a part and see its name.
Everything outside the panel still goes through to the program below.

**2.5 The studio.** One ordinary window that stays open until Sultan closes it, so that he can judge without a rush:
`npm run studio`. Every state, every tool form, every kind of mark, every scene in all four styles, and the five recorded
turns with play, pause, one step, slower and repeat. A light and a dark desktop behind them. This is also how he looks at
the work of every later task.

**2.6 The quiet windows.** One tray icon. A settings window: his corner, his size, the pace of the drawing, the speed of
the voice, short or full answers. A first-run window that teaches F9 in three steps. A status window: microphone, voice,
model, search, Docker and documents, each with a green or a red dot, the time of its last real check, and one line on what to
do. The core does not send this yet: propose the messages `health` and `setting` in `STATE.md` with their limits, and feed
them from the fake core. Until the core sends a check, the dot is grey and says "ما انفحص".

**2.7 It keeps running.** If the core goes away, the stage waits quietly and connects again. If a scene breaks, the window
stays. It follows the monitor that the turn is about.

**Done when** Sultan can open the studio and see all of it, the targets still hold, and tests prove: no jump larger than the
fastest slide between two frames, every tool name of the core has its form, a failed tool never shows a result, nothing
of an old turn is left after `F9`, and the mouse passes through everywhere outside the panel.

## Task 3. A board for any question  (`stage-3`)

The most important missing piece: the scenes that exist were all prepared in advance. The board lets Mut'his explain
anything by writing and drawing it.

- One scene, `board`. The brain sends short items: `text`, `math`, `line`, `arrow`, `circle`, `box`, `curve`, `axes`,
  `table`, `code`, `graph` (nodes and links) and `part` (a small picture of a part from the library).
- The brain says what and how things relate, never pixels: `{"id":"b","kind":"math","tex":"I = V/R","place":"below:a"}`.
  The stage measures, places and avoids overlaps.
- Everything is written by the nib, in the order it is said, with the sentence it belongs to and at his pace.
- Handwritten mathematics: fractions, powers, indices, roots, matrices, Greek letters, units. An Arabic sentence runs right
  to left, and the equation inside it left to right.
- Built for attention: one idea on the board at a time, the one before it steps back and stays readable, and each item
  comes with its sentence and not before it.
- Point at an item, mark it, change it, erase it, undo, and go on after a cut. Styles `ink` and `plan`.
- `contract.py` refuses nested values inside `scene.set`, so the items need their own message. Propose its schema and its
  limits in `STATE.md`, and use it in the fake core.
- `examples/boards/*.json`: 40 boards. Fourteen on circuits, electronics and logic, ten on calculus and physics, eight on
  how a program or a processor works, eight on everyday questions.

Done when a test proves for all 40 that nothing overlaps, nothing leaves the board and no text is smaller than 22 pixels,
the first stroke comes within 150 ms, every calculation shown is correct, and each board can be followed without sound.

## Task 4. The part library: a pilot, then the first twelve  (`stage-4`)

Real things he can ask for and take apart by voice.

- One folder for each, `stage/parts/<name>/`: `make.py` (build123d) or the source, `<name>.glb` with named parts, and
  `part.json`: Arabic name, other names people use for it, and for every part its Arabic name, one sentence about what it
  does, material, direction and order when it comes apart, joints and ratios, views, facts with the page they come from,
  and the licence.
- One scene, `part`, opens any of them. A new part needs no new JavaScript.
- By voice, through the same state: apart, together, only this part, make this one see-through, cut it open, run it,
  slower, from the side, what is this, undo.
- **The pilot is the DC motor with its gearbox. Make it first, show it to Sultan in the studio, and stop.** This is the only
  stop inside a task. What he says about it is the standard for all the others.
- Then: ESP32-S3 board, servo, gear pair, lithium battery cell, drone, ultrasonic sensor, motor driver board, stepper motor,
  breadboard with a circuit on it, ball bearing. The engine that exists comes last, in the same format, which proves that the
  format can hold the best scene.
- **Quality:** real dimensions in millimetres from a datasheet, rounded edges, screws, windings, bearings, real materials,
  and a real inside: a cut shows what is there. Put it beside the engine in all four styles. If it looks like boxes and
  cylinders, it is not finished.
- Only shapes made here, or models under CC0, CC BY, MIT or Apache 2.0, with the source and the author in `part.json`. No
  logos and no brand names on the model.
- At most 3 MB and 150,000 triangles for each. Opens within 1 second. Large files are loaded when they are asked for.
- One command checks every part: names, triangles, size, loading time, facts with a source, nothing that intersects when it
  comes apart. It also makes one contact sheet with every part in four styles, together and apart.

## Task 5. The library to 60 parts  (`stage-5a` to `stage-5e`)

Five batches. After each one: check, contact sheet, commit, tag, push, report, stop. Quality comes before number: a part that
does not reach the pilot is left out and named in the report.

- **5a, the electronics bench:** resistor with its colour bands, ceramic and electrolytic capacitor, diode, LED, small
  transistor, power transistor, coil, transformer, relay, potentiometer.
- **5b, logic and computers:** a logic chip with its gates inside, 4-bit adder, seven-segment display, processor with its
  cover off, memory stick, solid-state drive, hard disk, cooler with fan, keyboard switch, speaker.
- **5c, robots:** wheel with encoder, tracked rover, robot arm, brushless motor with propeller, motion sensor module, infrared
  sensor, camera module, rotating distance sensor, step-down converter, solar panel.
- **5d, machines:** planetary gearbox, differential, disc brake, water pump, hydraulic cylinder, pin lock, watch movement,
  jet engine, wind turbine.
- **5e, science:** heart, eye, cell, atom, water molecule, solar system, magnet and coil, telescope, ear. For these, the facts
  come from a textbook or a university page, and the scale is written on the scene when it is not real.

Sultan may change this list at any time. A request of his goes before the list.

## Task 6. Models from numbers  (`stage-6`)

- **Any circuit from its values.** Input: up to 16 short lines such as `R1 S A 1000`, which already pass the contract as a
  list of text. `eecircuit-engine` solves it in a worker, and the stage lays it out by itself: hand-drawn and blueprint
  schematic, and a real board. Change one value and only the difference moves. Direct current first, then a capacitor
  over time. Check against known answers: 12 V, R1 1k, R2 4k, R3 2k, R4 2k gives 8 V and 4 V.
- **Any logic from its expression.** `F = A'B + C` gives the gates, the truth table and the map, and a click on an input shows the
  signal running through. Then flip-flops and a counter with a clock that he can step.
- **Families from parameters.** `build123d` with checked numbers, never code written by a model: gears from their teeth,
  screws and nuts, bearings, springs, brackets, enclosures for a board. One family gives hundreds of sizes. The same numbers
  return the stored file. A new one within 3 seconds.
- A value outside what is possible gets a clear answer, not a broken shape.

## Not yet

- **Connecting to the core.** It needs both lanes and Sultan's keys. Keep in `STATE.md` what the core has to send, with one
  example message for each, and the exact command that starts the window.
- **Marks that stay on their word while the page scrolls.** It needs positions from the core.
- **Holding attention in long answers.** A joint phase after the core works. The visual half, one idea at a time and each item
  with its sentence, is already part of task 3.

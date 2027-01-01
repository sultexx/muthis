# The stage: plan

The stage lane owns everything Sultan sees: the character, the marks, the windows, every scene, every 3D model. The core
lane owns everything that hears, thinks, searches and speaks.

Work through a whole task, commit after every part of it, then save the way `AGENTS.md` says, report, and stop. Sultan
looks, and starts the next task in a new chat.

| task | what comes out | tag |
|---|---|---|
| 1, 2 | the window, the character and the whole interface. Sultan approved the look on 30 December | `stage-2`, done |
| 3 | the stage's half of the first joint turn, then the DC motor | `stage-3a`, `stage-3` |
| 5a | first part library | `stage-5a`, done |
| 7 | first-frame measurement and preparation, then one surface, results, moods and endurance | `stage-7a`, `stage-7` |
| 8 | hand strokes and sentence-timed teaching, then gestures, live sheets, private recipes and a half-hour replay | `stage-8a`, `stage-8` |
| 4 | a board for any question | `stage-4` |
| 5b onward | the part library, in batches | `stage-5b` and on |
| 6 | models from numbers | `stage-6` |

Task 8 precedes 4, 5b and 6. The pen window hosts a persistent 3D view under the ink. No native scene panels.
Engine, gears and parts float. Diagrams, plans and results sit on paper. Only objects, controls and sheets take hits.
Pin holds position. Results and the scene survive F9. A still surface draws no frames.

## What is agreed

- **Mut'his is a drop of ink** that slides, writes and draws. He is not a chat window. The name comes from the Saudi word
  for slipping, and that is how he moves: he never jumps, and he leaves a wet trail that dries.
- **Four styles, one key `style`:** `ink` draws by hand in front of you, `plan` is a blueprint with real dimensions,
  `real` is metal, plastic and light, `xray` shows what is inside. Any model with named parts gets all four from
  `sketch.js`, `styles.js` and `model.js`.
- **Look:** handwriting `Playpen Sans Arabic`, interface `Readex Pro`, ink `#12272b`, coral `#f2380a` for Mut'his and
  what he points at, teal green for emphasis, a warm yellow only for dimensions on the blueprint.
- **State, not commands.** A scene has a small state. The brain says what changes, the stage animates the difference, and
  undo is the state before. The model never writes drawing code.
- A lesson is a list of steps, so it can be cut and continued. He sets the pace.
- **A scene belongs to the session, not to a turn.** He talks about it over many questions, so it stays until he closes it.
- **A mark stays as long as he needs it:** until the answer is over and 6 seconds more. Three ordinary marks or
  up to thirty numbered teaching steps, with the current step in full colour.
- **Nothing on the screen may claim more than what happened.** A tool form, a site name, a time or a green dot is shown
  only from a message of the core.
- **A catalogue never travels with every question.** The five scenes cost 294 characters in each request. Sixty would add about
  3,500, against 4,943 for all fixed text of the core, and `hello` stops at 40. So parts are one scene, `part`, with an `id`, and
  the core finds the words he said in the list by code.

While a tool runs he is that tool. Two at once stand side by side. An unknown tool name gets the plain drop with its name.

| `tool.name` | form | proof line under it |
|---|---|---|
| `search` | magnifier | Tavily, then the site it used and the time |
| `open_page` | magnifier over a page | the site, then the time |
| `run_code` | container with a prompt | Docker, then the result of the run and the time |
| `read_file`, `ask_document` | page being scanned | the file name, then what was read |
| `look` | eye | a new picture of the screen |
| a scene that loads | cube | the name of the model |

The engine scene is the quality bar for every model. To see it, follow `test/README.md`, then:

    node run.js out 1280 720 1 '[["",3000,"ink"],["say:خله حقيقي",9000,"real"],["say:فكّه",7000,"apart"],["say:خله مخطط",9000,"plan"],["say:بالأشعة",9000,"xray"]]' engine

Measure from receipt including cold starts. P95 16.7 ms, P99 33 ms, no stall over 100 ms, idle below 1%, a mark within
100 ms, every mark, caption and tool gone within 100 ms after `turn.cancel` while an open scene stays, marks within 3 pixels
at 100, 125 and 150%, and the window never in a screen capture. Measure again at the end of every task, and report what you got, also when it is worse.

## Task 3. The first joint turn, and the DC motor  (`stage-3a`, `stage-3`)

On 30 December the real core and the real window ran together for the first time. `STATE.md` lists what failed under "Review of
30 December", and what both lanes agreed under "The contract". Two of the faults came from the plan of task 2, not from the
code: the pin, and marks that go with their sentence.

### Part A. The stage's half

1. **The scene outlives the turn.** `turn.start`, `turn.cancel` and `idle` leave it open. It ends with its ×, with `scene.close`
   or another `scene.open` from the core, when it breaks, or when the core goes away. After `turn.cancel` a transition that is
   running goes to its end at once, and nothing of the old turn changes the scene later.
2. **The core knows.** His × and a scene that broke send `scene.close`.
3. **A still scene costs nothing.**
4. **What is under his mouse** goes out as `pointing` in `scene.state`, so that «وش هذا؟» can mean a part.
5. **No value changes in silence.** `clean` in `core.js` turns 6 ohm into 100 and tells nobody. Name it in `dropped`, and let the
   resistors go from 1 ohm to 1 megohm.
6. **Facts he can hear.** Values first, then one line for each part: its id, its Arabic name, what it does. At most 20 lines of 160
   characters, that is the limit of the contract, and 2,000 together, because they travel with every question while the scene is
   open. Today the text is cut every 150 characters, also in the middle of a word.
7. **Marks stay** as agreed above. The word under a mark must still be there to press after he has stopped speaking.
8. **The proof line says what happened.** `exit 1` is not a success: its own colour and «اشتغل ووقف بخطأ». A failure shows its reason in
   Arabic, from the last word of `detail`: `not running` is «Docker مو شغّال».
9. **The panel never takes the focus.** After a click in it, the program below is still the front window, because the core reads the
   front window to know which file he means.
10. **The core owns the life of the stage.** Without a feed the stage quits 5 seconds after its socket closed. No orphan in the tray.
11. **`pace` is the pen only.** The speed of the voice goes out as `setting`, after `hello` and after every change.
12. **Both lanes test the same lines.** `npm test` reads every line of `tests/v6/messages/*.jsonl`, which the real core recorded. Save
    what the real stage sends (hello, scene.state, pointing, a changed value, scene.close, setting) as `examples/stage_messages/*.jsonl`,
    and the tests of the core will read those. Add a recording of one scene over four turns, with a cut in the third.
13. **Cosmetic:** in the blueprint of the circuit the word `GND` stands on the lower dimension line.

Tag `stage-3a` and push: the core lane is waiting for it. Then go on with part B.

**Done when** tests prove: one scene stays through four turns and a cut, the core hears about every closed scene, an open panel in
which nothing moves draws no frame, a mark is visible 5 seconds after the last word, 6 ohm is 6 ohm, no failed run is green, and the
targets above still hold with a panel open.

### Part B. The DC motor with its gearbox

The pilot of the library. It does not exist yet: the engine in the scenes is a four-stroke one. It proves two things at once, the
way from numbers to a model (task 5 says how a part is made and how good it has to be) and the way he plays with it.

- Everything goes by messages, and by hand in the panel: name a part, select it, isolate it, make one see-through, take apart, cut
  open, run, slower, from the side, together again, undo.
- Running shows the truth: the gear ratio, the speed before and after the gearbox, which way the current goes.
- Put it beside the engine in all four styles. Show Sultan both in the studio, and stop. What he says is the standard for the rest.

## Task 4. A board for any question  (`stage-4`)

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
- `contract.py` refuses nested values inside `scene.set`, so the items need their own message. The core lane first tests with the
  live model that it can write ten such boards. Start from the schema that passed, which will stand in `STATE.md`.
- `examples/boards/*.json`: 40 boards. Fourteen on circuits, electronics and logic, ten on calculus and physics, eight on
  how a program or a processor works, eight on everyday questions.

Done when a test proves for all 40 that nothing overlaps, nothing leaves the board and no text is smaller than 22 pixels,
the first stroke comes within 150 ms, every calculation shown is correct, and each board can be followed without sound.

## Task 5. The part library, in batches  (`stage-5a` and on)

Real things he can ask for and take apart by voice.

- One folder for each, `stage/parts/<name>/`: `make.py` (build123d) or the source, `<name>.glb` with named parts, and
  `part.json`: Arabic name, other names people use for it, and for every part its Arabic name, one sentence about what it
  does, material, direction and order when it comes apart, joints and ratios, views, facts with the page they come from,
  and the licence.
- One scene, `part`, opens any of them. A new part needs no new JavaScript.
- By voice, through the same state: apart, together, only this part, make this one see-through, cut it open, run it,
  slower, from the side, what is this, undo.
- **5a, the first eleven after the motor:** ESP32-S3 board, servo, gear pair, lithium battery cell, drone, ultrasonic
  sensor, motor driver board, stepper motor, breadboard with a circuit on it, ball bearing. The engine that exists comes last, in the same format, which proves that the
  format can hold the best scene.
- **Quality:** real dimensions in millimetres from a datasheet, rounded edges, screws, windings, bearings, real materials,
  and a real inside: a cut shows what is there. Put it beside the engine in all four styles. If it looks like boxes and
  cylinders, it is not finished.
- Only shapes made here, or models under CC0, CC BY, MIT or Apache 2.0, with the source and the author in `part.json`. No
  logos and no brand names on the model.
- At most 3 MB and 150,000 triangles for each. Opens within 1 second. Large files are loaded when they are asked for.
- One command checks every part: names, triangles, size, loading time, facts with a source, nothing that intersects when it
  comes apart. It also makes one contact sheet with every part in four styles, together and apart.
- After each batch: check, contact sheet, commit, tag, push, report, stop. Quality comes before number: a part that does not reach
  the motor is left out and named in the report.
- **5b, the electronics bench:** resistor with its colour bands, ceramic and electrolytic capacitor, diode, LED, small
  transistor, power transistor, coil, transformer, relay, potentiometer.
- **5c, logic and computers:** a logic chip with its gates inside, 4-bit adder, seven-segment display, processor with its
  cover off, memory stick, solid-state drive, hard disk, cooler with fan, keyboard switch, speaker.
- **5d, robots:** wheel with encoder, tracked rover, robot arm, brushless motor with propeller, motion sensor module, infrared
  sensor, camera module, rotating distance sensor, step-down converter, solar panel.
- **5e, machines:** planetary gearbox, differential, disc brake, water pump, hydraulic cylinder, pin lock, watch movement,
  jet engine, wind turbine.
- **5f, science:** heart, eye, cell, atom, water molecule, solar system, magnet and coil, telescope, ear. For these, the facts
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

- **Marks that stay on their word while the page scrolls.** It needs positions from the core.
- **Holding attention in long answers.** A joint phase. The visual half, one idea at a time and each item with its sentence, is
  already part of task 4.

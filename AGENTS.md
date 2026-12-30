# Mut'his v6

A Saudi voice companion for Windows 11. The user holds F9 and talks. Mut'his sees the screen, answers aloud, and
marks and draws on the screen while he speaks. The owner is Sultan: write to him in short, plain Arabic. Code,
commits and files are in English.

## Two parts, one contract

- **The core**, `src/muthis/v6/` (Python): hears, sees, thinks, speaks. It never draws.
- **The stage**, `stage/` (JavaScript, three.js): draws, animates, computes. It never thinks.
- They exchange the small JSON messages checked by `src/muthis/v6/contract.py`. Every name in it stays.

## Two lanes

| branch | works in | plan |
|---|---|---|
| `stage` | `stage/`, `examples/` | `stage/PLAN.md` |
| `v6` | `src/muthis/v6/`, `tests/v6/`, `scripts/` | the core milestone |
| `main` | nothing new: it is v5, the version that runs today | |

Stay in your lane, and in `STATE.md` write only in your own section. The core lane owns `contract.py`: when the stage
needs a new message, it writes one line in `STATE.md` under "The contract", with an example, and works against that
line. The core lane also joins the branches: it merges a tag of `stage` into `v6`, never the other way round. Never
push to `main`, and never merge into it.

## How to work

1. Read this file, `STATE.md` and the plan of your lane. Do not read `docs/archive/`: it is history and it contradicts
   what is decided now.
2. Work straight through one task without asking for approval between steps. Stop at the end of the task, so Sultan
   can look at it. Stop earlier only for something that cannot be undone outside this repository.
3. Two kinds of problem:
   - **Cosmetic** (a colour, a spacing): two attempts, then the simplest version that works.
   - **Core** (speed, position on the screen, a wrong calculation, a message that arrives late, stability): find the
     root cause, write a test that fails because of it, compare two solutions, then fix. 90 minutes for each problem.
     If it is still open, write it in `STATE.md` as a blocker with its evidence and go on with what does not depend on
     it. A temporary fix is never reported as a success.
4. Say "works" only for what you ran. Keep four words apart: implemented, tested, proposed, needs Sultan.
5. Reuse before you build. A new dependency gets one line in `STATE.md`: why, its licence (MIT, Apache 2.0, BSD or OFL),
   and an exact pinned version.
6. No new rule files, ledgers or numbered decisions. Tests protect behaviour, not wording.

## Saving

Commit small and often on your branch. At the end of every big task, all of this, in this order:

1. Run the tests of your lane.
2. Update `STATE.md`: done, how it was tested, measured numbers, next, blockers. At most 80 lines, old lines go out.
3. Scan for secrets, both commands. The first one needs an empty folder:
   `python scripts/secret_scan.py <empty folder> control` must say `CONTROL PASSED`.
   `python scripts/secret_scan.py . scan` is clean when it reports one distinct value, in `tests/test_search_provider.py`.
4. Commit, tag (`stage-1`, `stage-2`, ...), and push the branch and the tag.
5. Write Sultan at most 15 lines in Arabic: what he can see now, the one command that shows it, what is tested and how,
   what needs him. Then stop.

## Safety

- The repository is public. Never commit keys, `.env`, recordings, pictures of a real screen, or personal data.
  No `Co-authored-by` lines.
- Work only inside this clone. `Desktop\Muthis_v4.1` belongs to the core lane and holds work that is not committed
  there: do not open, change or delete anything in it.
- Mut'his explains and marks. Nothing in this repository moves the mouse or types.
- The stage lane needs no API key and no paid call.

## Map

| path | what |
|---|---|
| `stage/` | the stage; `stage/test/README.md` says how to run its tests |
| `src/muthis/v6/contract.py` | the messages, standard library only |
| `src/muthis/v6/stage_server.py`, `hub.py` | the socket the stage connects to, and what `sync` sends again |
| `src/muthis/v6/turn.py` | one turn of the core, from F9 to the last word |
| `src/muthis/v6/prompt.py` | every word the model is told, 6,000 characters at most. A tool result is a status and data, never an order. A new rule replaces an old one and names the test it fixes |
| `tests/v6/` | tests of the core: `python -m pytest tests/v6` |
| `src/muthis/` outside `v6/` | v5. The core reuses some of its modules |
| `docs/archive/v5/` | old documents, not rules |

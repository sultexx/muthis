"""What a tool produced and what the model wrote, on its way to the screen. The only place that sends `result`.

The origin says who made it. `executed` comes only from a run, `generated` and `predicted` only from the model's own text, so nothing the
model writes can look like something that happened.
"""

from __future__ import annotations

import asyncio
import base64
import csv
import io
import logging
import re
from difflib import SequenceMatcher
from pathlib import PurePath
from typing import Any, Callable, Iterable, Optional

from .contract import REASONS

logger = logging.getLogger("muthis.v6.results")

COPY_NOTE = "نسخة معدّلة، ملفك ما تغيّر"
STOPPED_NOTE = "وقف بعد {} ثانية وما خلص"
LEFT_NOTE = "ما انعرض: {}"
ROWS_NOTE = "أول {} صف من {}"
NOT_A_PICTURE, TOO_LARGE, TOO_MANY, NO_ROOM = "مو صورة سليمة", "أكبر من 24 ميجابكسل", "فوق ثلاث صور", "ما تنعرض هنا"

TEXT_LIMIT, OUT_LIMIT, ERR_LIMIT = 19_000, 7_900, 3_900            # a little under those of the contract
PICTURES, PICTURE_WIDTH, PICTURE_PIXELS, PICTURE_BYTES = 3, 1600, 24_000_000, 500 * 1024
ROWS, COLUMNS = 60, 12
LEARN_S = 0.4                        # once per stage: how long to wait for the word that it drew a result
_PICTURE = (".png", ".jpg", ".jpeg", ".webp")
_LINE = re.compile(r'File "(?:/work/)?([^"\n]+)", line (\d+)|^(?:/work/)?([^\s:]+): line (\d+):', re.M)
_ROW = re.compile(r"^\s*\|.*\|\s*$")
_RULE = re.compile(r"^\s*\|?[\s:|-]*-[\s:|-]*\|?\s*$")


class Results:
    """One for the program: ids go on over all turns, because a sheet stays after F9."""

    def __init__(self, hub: Any) -> None:
        self._hub, self._last = hub, 0

    def show(self, turn: int, kind: str, origin: str, title: str, body: dict, **more: Any) -> int:
        """The number of the result, 0 when nothing went out because the turn is over."""
        self._last += 1
        more = {key: value for key, value in more.items() if value}
        return self._last if self._hub.send(turn, "result", id=self._last, kind=kind, origin=origin, title=title, body=body, **more) else 0

    async def seen(self) -> bool:
        """Whether the stage that is connected shows results. It says so itself, with the first one that it drew."""
        if self._hub.stage_ready and self._hub.draws_results is None:
            try:
                await asyncio.wait_for(self._hub.drew_result.wait(), LEARN_S)
            except TimeoutError:
                self._hub.draws_results = False
        return bool(self._hub.stage_ready and self._hub.draws_results)

    def of(self, turn: int) -> "Shelf":
        return Shelf(self, turn)


class Shelf:
    """What one turn puts on the screen."""

    def __init__(self, results: Results, turn: int) -> None:
        self._results, self._turn = results, turn

    async def seen(self) -> bool:
        return await self._results.seen()

    # ── a run ──

    def run(self, outcome: Any, *, code: str, title: str, main: str, before: Optional[str] = None, his: bool = False, of: int = 0) -> int:
        """At the moment when the program has ended. `before` is the code that this one is a changed copy of, `his` when that is his file."""
        if outcome.exit_code is None and not outcome.timed_out:
            return 0
        err = outcome.stderr_tail.replace("/work/", "").replace(f'"{main}"', f'"{title}"')
        failed = failed_line(outcome.stderr_tail, main) if outcome.exit_code else None
        marks = [failed] if failed else changed_lines(before, code) if before is not None else []
        body = {**window(code, marks), "out": tail(outcome.stdout_tail, OUT_LIMIT), "err": tail(err, ERR_LIMIT), "exit": outcome.exit_code}
        note = COPY_NOTE if before is not None and his else ""
        if outcome.timed_out:
            note = " · ".join(filter(None, (note, STOPPED_NOTE.format(round(outcome.ms / 1000)))))
        return self._results.show(self._turn, "code", "executed", title, {k: v for k, v in body.items() if v not in ("", None, [])}, note=note, of=of, ms=outcome.ms)

    def nothing_ran(self, title: str, reason: str, *, code: str = "") -> int:
        """The reason word stands in the note, like in the detail of the tool."""
        return self._results.show(self._turn, "code", "failed", title, window(code, []) if code.strip() else {}, note=reason if reason in REASONS else "failed")

    async def made(self, files: Iterable[Any]) -> list[str]:
        """What the program left in its folder: three pictures and one table. Returns the names that he sees."""
        shown, left, pictures, tables = [], [], 0, 0
        for file in files:
            kind = PurePath(file.name).suffix.lower()
            if kind in _PICTURE and pictures >= PICTURES:
                left.append(f"{file.name} ({TOO_MANY})")
            elif kind in _PICTURE and file.data:
                body, why = await asyncio.to_thread(draw_again, file.data)
                pictures += body is not None
                if body is not None and self._results.show(self._turn, "image", "executed", file.name, body):
                    shown.append(file.name)
                elif body is None:
                    left.append(f"{file.name} ({why})")
            elif kind == ".csv" and file.data and not tables:
                body, note = await asyncio.to_thread(read_table, file.data)
                tables += body is not None
                if body is not None and self._results.show(self._turn, "table", "executed", file.name, body, note=note):
                    shown.append(file.name)
            else:
                left.append(f"{file.name} ({NO_ROOM})" if kind in _PICTURE else file.name)
        if left:
            self._results.show(self._turn, "table", "executed", "/work", {"rows": [[name] for name in left[:ROWS]]}, note=LEFT_NOTE.format(len(left)))
        return shown

    # ── what the model wrote between fences ──

    def written(self, language: str, text: str, *, say: int = 0) -> int:
        language, text = language.strip().lower(), text.strip("\n")
        if not text.strip():
            return 0
        if language == "output":
            return self._results.show(self._turn, "code", "predicted", "output", {"out": tail(text, OUT_LIMIT)}, say=say)
        table = read_written_table(text, language)
        if table:
            return self._results.show(self._turn, "table", "generated", "table", table, say=say)
        return self._results.show(self._turn, "code", "generated", language or "code", window(text, []), say=say)

    # ── a page of his document ──

    def page(self, picture: bytes, *, title: str, box: Optional[list[int]] = None) -> int:
        body, _ = draw_again(picture)
        if body is None:
            return 0
        if box:
            body["box"] = box
        return self._results.show(self._turn, "image", "extracted", title, body)


# ── small things ──

def tail(text: str, limit: int) -> str:
    """The end of an output: there the program says how it went."""
    return text if len(text) <= limit else "…\n" + text[-limit:]


def window(code: str, marks: list[int]) -> dict:
    """The code, or the part of a long one that has the marked line. The numbers stay those of the whole file."""
    code = code.strip("\n") if not marks else code.rstrip("\n")
    if len(code) <= TEXT_LIMIT:
        return {"text": code, "from": 1, "marks": marks[:40]}
    lines, middle = code.split("\n"), (marks[0] if marks else 1) - 1
    first = last = min(middle, len(lines) - 1)
    size = len(lines[first])
    while size < TEXT_LIMIT and (first > 0 or last < len(lines) - 1):
        if first > 0:
            first -= 1
            size += len(lines[first]) + 1
        if last < len(lines) - 1:
            last += 1
            size += len(lines[last]) + 1
    return {"text": "\n".join(lines[first:last + 1])[:TEXT_LIMIT + 500], "from": first + 1, "marks": [m for m in marks if first < m <= last + 1][:40]}


def failed_line(errors: str, main: str) -> Optional[int]:
    """The last line of this program in the traceback. Lines inside a library are not his to repair."""
    found = [int(m[2] or m[4]) for m in _LINE.finditer(errors) if (m[1] or m[3]) == main]
    return found[-1] if found else None


def changed_lines(before: str, now: str) -> list[int]:
    """The lines of `now` that are not in `before`; where lines went away, the line that follows."""
    old, new, out = before.splitlines(), now.splitlines(), []
    for what, _, _, start, end in SequenceMatcher(None, old, new, autojunk=len(old) > 2000).get_opcodes():
        if what != "equal":
            out += range(start + 1, max(end, start + 1) + 1)
    return [n for n in dict.fromkeys(out) if n <= max(1, len(new))]


def draw_again(data: bytes) -> tuple[Optional[dict], str]:
    """A picture that this program drew itself: nothing of the old file travels but its pixels."""
    from PIL import Image
    try:
        with Image.open(io.BytesIO(data), formats=("PNG", "JPEG", "WEBP")) as picture:
            if picture.width * picture.height > PICTURE_PIXELS:
                return None, TOO_LARGE
            seen = picture.convert("RGBA")
        paper = Image.new("RGB", seen.size, "white")
        paper.paste(seen, mask=seen.getchannel("A"))
    except Exception:  # noqa: BLE001 - whatever a program can write into a file with that name
        return None, NOT_A_PICTURE
    paper.thumbnail((PICTURE_WIDTH, PICTURE_WIDTH * 2), Image.LANCZOS)
    for quality in (90, 80, 65, 50, 35, 20):
        out = io.BytesIO()
        paper.save(out, "WEBP", quality=quality, method=2)
        if out.tell() <= PICTURE_BYTES:
            return {"data": base64.b64encode(out.getvalue()).decode(), "w": paper.width, "h": paper.height}, ""
    return None, TOO_LARGE


def read_table(data: bytes) -> tuple[Optional[dict], str]:
    text = data.decode("utf-8-sig", errors="replace")
    try:
        first = text.split("\n", 1)[0]
        rows = [[cell.strip() for cell in row[:COLUMNS]] for row in csv.reader(io.StringIO(text), delimiter=max(",;\t", key=first.count)) if any(row)]
    except csv.Error:
        return None, ""
    if not rows:
        return None, ""
    return {"head": rows[0], "rows": rows[1:ROWS + 1]}, ROWS_NOTE.format(ROWS, len(rows) - 1) if len(rows) > ROWS + 1 else ""


def read_written_table(text: str, language: str) -> Optional[dict]:
    """A table in the way that models write one, with bars, or a fence named csv."""
    if language == "csv":
        return read_table(text.encode())[0]
    lines = [line for line in text.split("\n") if line.strip()]
    if len(lines) < 2 or not all(_ROW.match(line) or _RULE.match(line) for line in lines) or not _RULE.match(lines[1]):
        return None
    cells = [[cell.strip().strip("*`") for cell in line.strip().strip("|").split("|")][:COLUMNS] for line in lines]
    return {"head": cells[0], "rows": cells[2:ROWS + 2]}


Send = Callable[..., bool]

__all__ = ["COPY_NOTE", "Results", "Shelf", "changed_lines", "draw_again", "failed_line", "read_table", "read_written_table", "tail", "window"]

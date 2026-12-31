"""The six tools. A result is one status word plus data; it never tells the model how to talk.

Status words: ok, empty, missing, refused, failed, timeout, too_big, unsupported, no_text. Two more say that code did
run: `error` (it ended with an error) and `stopped` (it reached its time limit).

The `tool` message has another question to answer: did the tool do its work? `failed` means that nothing ran.
"""

from __future__ import annotations

import ast
import asyncio
import logging
import os
import re
import time
from dataclasses import dataclass, field, replace
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Awaitable, Callable, Optional
from urllib.parse import urlsplit, urlunsplit

from .. import file_reader_notes as file_notes
from ..broker.docs import notes as document_notes
from ..broker.net import address_guard, transport
from ..broker.net import extract as net_extract
from ..broker.net import fetcher as net_fetcher
from ..broker.search.protocol import NO_RESULTS_AR
from ..file_reader import MAX_FILE_BYTES, FileReader, _blocked_name
from . import flight, front_file, pages
from .prompt import front_text, says
from .results import Shelf, changed_lines
from .sandbox import Outcome, Sandbox, main_file
from .vendors.base import ToolCall, ToolResult

logger = logging.getLogger("muthis.v6.tools")

PAGE_CHARS = 9000
PASSAGES = 4
PASSAGE_CHARS = 1600
OUTPUT_CHARS = 4000
DID_RUN = ("ok", "empty", "error", "stopped")
PAGED = (".pdf", ".docx")          # read by the document service; anything else is a text file
SAID_LINES = 6                     # of a change, told to the model with the result
COPY_LIKE = 0.6                    # one changed line of three
FRONT_ENV = "MUTHIS_FRONT_FILE"     # 0: the file in front goes to the model only when it asks
LIMIT_S = 45.0                     # for one tool; most have a shorter limit of their own, and the turn has one too
_STARTS = re.compile(r"(?:python3?|bash|sh)\s+(?:\./|/work/)?[\"']?([^\s\"']+)[\"']?")
_DOMAIN = re.compile(r"\b(?:[a-z0-9-]+\.)+[a-z]{2,}\b", re.I)
_SITE_ONLY = re.compile(r"(?:site:\s*)?(?:https?://)?((?:[a-z0-9-]+\.)+[a-z]{2,})/?", re.I)
_HEADER = re.compile(r"^محتوى الملف .+ \(الأسطر (\d+)-(\d+) من (\d+)\):\n")

Report = Callable[..., Any]        # (id, name, state, detail, ms) -> the `tool` message


@dataclass
class TurnView:
    """What the tools may know about the live turn."""
    title: Callable[[], str]
    look: Callable[[], Awaitable[Optional[ToolResult]]]
    scene: Optional[Callable[[dict], Awaitable[ToolResult]]] = None
    report: Report = lambda **fields: None
    spend: Callable[[float], None] = lambda usd: None       # called when the money is spent, not when it is known
    left: Callable[[], float] = lambda: LIMIT_S             # seconds of work that the turn still has
    shelf: Optional[Shelf] = None                           # where results stand; None without a stage
    seen: Optional[Callable[[], Awaitable[list[str]]]] = None    # the text of his screen


@dataclass(frozen=True)
class Job:
    """One program to run, and what it is for him."""
    code: str
    language: str
    what: str                          # for the model: whose code it is
    staged: tuple = ()
    file: str = ""                     # the name of his file, when `code` is all of it, unchanged
    copy_of: str = ""                  # the name of his file that this is a changed copy of
    before: Optional[str] = None       # the code before the change
    first: Optional[str] = None        # the code before all changes
    now: str = ""                      # its lines that are not as in `first`

    @property
    def title(self) -> str:
        return self.file or self.copy_of or self.language


@dataclass
class Session:
    """What lives as long as the app: links that may be opened and files that were read."""
    links: set[str] = field(default_factory=set)
    said: str = ""
    asked: str = ""                    # his words in the live turn
    files: dict[str, Path] = field(default_factory=dict)
    last_file: Optional[Path] = None
    last_document: Optional[Path] = None
    cites: dict[str, str] = field(default_factory=dict)        # label of a result -> its site
    webs: int = 0                                              # searches and opened pages so far
    ran: dict[str, str] = field(default_factory=dict)          # his files that ran as they are, with their text then
    sheets: dict[str, int] = field(default_factory=dict)       # and the result that shows it
    last_run: Optional[Job] = None
    last_sheet: int = 0
    ids: int = 0


def same_link(url: str) -> str:
    """One spelling for one page: no fragment, no last slash, a lower case host."""
    parts = urlsplit(url.strip())
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower().removeprefix("www."), parts.path.rstrip("/"),
                       parts.query, ""))


def site(url: str) -> str:
    return (urlsplit(url).hostname or "").removeprefix("www.")


class Toolbox:
    def __init__(self, *, search: Any = None, fetcher: Any = None, reader: Any = None, documents: Any = None,
                 make_runner: Optional[Callable[..., Any]] = None, kill: Optional[Callable[[str], Awaitable[None]]] = None, sandbox: Optional[Sandbox] = None,
                 find_file: Callable[..., Optional[Path]] = front_file.front_file,
                 find_name: Callable[..., Optional[Path]] = front_file.find) -> None:
        self._search, self._fetcher, self._documents = search, fetcher, documents
        self._reader = reader or FileReader()
        self.sandbox = sandbox or Sandbox()
        self._make_runner, self._kill = make_runner or (lambda *, on_active: _Run(self.sandbox, on_active)), kill or _docker_kill
        self._find_file, self._find_name = find_file, find_name
        self.session = Session()
        self._fronts: dict[str, Path] = {}         # window title -> the file that it shows
        self.containers: set[str] = set()          # of ours, alive now
        self._cleanup: set[asyncio.Task] = set()

    def heard(self, words: str) -> None:
        """A link he says himself may be opened."""
        self.session.asked = words
        self.session.said = (self.session.said + " " + words.lower())[-4000:]

    async def run(self, call: ToolCall, view: TurnView) -> ToolResult:
        """One tool call. Never raises except when the turn is cancelled."""
        status, began = "cut", time.monotonic()
        flight.note("tool", name=call.name, state="started")
        try:
            result = await self._run(call, view)
            status = result.status
            return result
        finally:
            flight.note("tool", name=call.name, state="finished", status=status, ms=(time.monotonic() - began) * 1000)

    async def _run(self, call: ToolCall, view: TurnView) -> ToolResult:
        if call.name == "scene" and view.scene is not None:
            return await self._change_scene(call.args, view)
        address = _SITE_ONLY.fullmatch(str(call.args.get("query") or "").strip()) if call.name == "search" else None
        if address and self.may_open("https://" + address[1]):            # «افتح robotguide.com»: Luna searches for the address and tells the snippet
            call = replace(call, name="open_page", args={"url": address[1]})
        work = {"search": self._search_web, "open_page": self._open_page, "run_code": self._run_code,
                "read_file": self._read_file, "ask_document": self._ask_document, "look": self._look}.get(call.name)
        if work is None:
            return ToolResult("refused", says("no tool"))
        self.session.ids += 1
        chip, started = self.session.ids, time.monotonic()
        detail = {"text": SOURCES.get(call.name, "")}

        def report(state: str, more: str = "", ms: Optional[int] = None) -> None:
            text = " · ".join(p for p in (detail["text"], more) if p)
            view.report(id=chip, name=call.name, state=state, detail=text, **({} if ms is None else {"ms": ms}))

        if call.name == "search" and self._search is not None:
            detail["text"] = getattr(self._search, "name", "").capitalize()
        subject = str(call.args.get("query") or call.args.get("question") or "")
        if call.name == "open_page":
            subject = site(str(call.args.get("url") or ""))
        report("started", subject)
        try:
            async with asyncio.timeout(max(0.0, min(LIMIT_S, view.left()))):
                result, seen = await work(call.args, view)
        except asyncio.CancelledError:
            raise
        except TimeoutError:
            result, seen = ToolResult("timeout"), ""
        except Exception as error:  # noqa: BLE001 - a tool must not cost the turn
            logger.warning("[tools] %s broke (%s)", call.name, type(error).__name__)
            result, seen = ToolResult("failed", type(error).__name__), ""
        took = int((time.monotonic() - started) * 1000)
        good = result.status in DID_RUN
        report("finished" if good else "failed", seen or ("" if good else result.status), took)
        logger.info("[tools] %s %s in %d ms", call.name, result.status, took)
        return result

    # ── web ──

    async def _search_web(self, args: dict, view: TurnView) -> tuple[ToolResult, str]:
        query = str(args.get("query") or "").strip()
        if not query or self._search is None:
            return ToolResult("failed", says("no query" if not query else "no search")), ""
        price = getattr(self._search, "cost_per_query_usd", 0.0)
        view.spend(price)                      # a search that is cut is paid for too
        answer = await self._search.search(query)
        view.spend((answer.cost_usd or 0.0) - price)
        if not answer.results:
            nothing = answer.ok or answer.text_ar == NO_RESULTS_AR
            return (ToolResult("empty") if nothing else ToolResult("failed", says("search silent"))), ""
        self.session.links |= {same_link(r.url) for r in answer.results}
        labels = self._labels("search", *(r.url for r in answer.results))
        data = "\n\n".join(f"[{label}] {r.title}\n{r.url}\n{r.snippet}" for label, r in zip(labels, answer.results))
        return ToolResult("ok", data), site(answer.results[0].url)

    def _labels(self, kind: str, *urls: str) -> list[str]:
        """The labels that GPT models know from their own search, so that they cite with them."""
        labels = [f"turn{self.session.webs}{kind}{i}" for i in range(len(urls))]
        self.session.webs += 1
        self.session.cites.update(zip(labels, map(site, urls)))
        return labels

    def may_open(self, url: str) -> bool:
        """A link from this session's results, or a site whose address he said."""
        if same_link(url) in self.session.links:
            return True
        host = site(url)
        return bool(host) and host in {d.removeprefix("www.") for d in _DOMAIN.findall(self.session.said)}

    async def _open_page(self, args: dict, view: TurnView) -> tuple[ToolResult, str]:
        url = str(args.get("url") or "").strip()
        if "://" not in url and url:
            url = "https://" + url
        if not self.may_open(url):
            return ToolResult("refused", says("not offered")), ""
        page = await self._fetcher.fetch_readable(url)
        if not page.ok:
            code = f"HTTP {page.status}" if page.status else ""
            return ToolResult(_page_status(page), code), " · ".join(p for p in (page.domain, code) if p)
        text = page.content.replace(net_extract.EXTRACT_TRUNCATED_AR, "").strip()
        cut = f" {says('cut')}" if len(text) > PAGE_CHARS else ""
        label, = self._labels("view", url)
        return ToolResult("ok", f"[{label}] {page.domain}\n{text[:PAGE_CHARS]}{cut}"), page.domain

    # ── files ──

    async def front_text(self, title: str, seen: Callable[[], Awaitable[Any]]) -> str:
        """The file in front of him, for the model to have before he has finished talking. `read_file` has the same gate: a name that it
        refuses is not read here either. `seen` gives the lines of text on the screen, asked for only when the file is long."""
        if os.getenv(FRONT_ENV) == "0" or not front_file.is_editor(title):
            return ""
        path = self._fronts.get(title) or await asyncio.to_thread(self._find_file, title)
        if path is None or path.suffix.lower() in PAGED or not _HEADER.match(await self._reader.read({"path": str(path)})):
            return ""
        self._fronts[title] = path
        text = await asyncio.to_thread(path.read_text, encoding="utf-8-sig", errors="replace")
        certain = str(path).casefold() in title.casefold()                 # the title says where it is
        rows = [line.text for line in await seen()] if len(text) > front_file.WHOLE_CHARS or not certain else []
        if not certain and not await asyncio.to_thread(front_file.is_this_one, text.splitlines(), rows):
            return ""
        shown = await asyncio.to_thread(front_file.lines_for_the_model, text, rows)
        if shown is None:
            return ""
        self.session.files[path.name.casefold()] = path
        self.session.last_file = path
        return front_text(path.name, *shown, changed=title.lstrip()[:1] in ("●", "*"))

    async def _open_name(self, path: str, view: TurnView, *, documents: bool = False) -> Optional[Path]:
        """The file he means. A name without a folder is looked for; no name means the front window."""
        title = view.title()
        if path:
            given = Path(path.strip().strip('"')).expanduser()
            if given.is_absolute():
                return given
            known = self.session.files.get(given.name.casefold())
            return known or await asyncio.to_thread(self._find_name, given.name, title)
        found = await asyncio.to_thread(self._find_file, title, documents=documents)
        return found or (self.session.last_document if documents else self.session.last_file)

    async def _read_file(self, args: dict, view: TurnView) -> tuple[ToolResult, str]:
        path = await self._open_name(str(args.get("path") or ""), view)
        if path is None and not args.get("path"):
            path = await self._open_name("", view, documents=True)
        if path is None:
            wanted = args.get("path")
            return ToolResult("missing", says("file", wanted) if wanted else says("window", view.title())), ""
        if path.suffix.lower() in PAGED and self._documents is not None:
            return await self._from_document(path, self.session.asked, view)
        text = await self._reader.read({"path": str(path)})
        head = _HEADER.match(text)
        if not head:
            return ToolResult(_file_status(text), path.name), path.name
        self.session.files[path.name.casefold()] = path
        self.session.last_file = path
        body = text[head.end():].replace(file_notes.TRUNCATION_NOTE_AR, f"\n{says('cut')}")
        return ToolResult("ok", f"{says('lines', path.name, head[1], head[2], head[3])}\n{body}"), path.name

    async def _ask_document(self, args: dict, view: TurnView) -> tuple[ToolResult, str]:
        path = await self._open_name("", view, documents=True)
        if path is None:
            return ToolResult("missing", says("window", view.title())), ""
        if path.suffix.lower() not in PAGED:
            return await self._read_file({"path": str(path)}, view)
        if self._documents is None:
            return ToolResult("unsupported", path.name), path.name
        return await self._from_document(path, str(args.get("question") or "") or self.session.asked, view)

    async def _from_document(self, path: Path, question: str, view: TurnView) -> tuple[ToolResult, str]:
        """A short document whole, a long one as the passages that answer the question."""
        opened = await self._documents.open(path)
        if not opened.ok:
            status, label = _document_status(opened.note_ar or "", path)
            return ToolResult(status, says(label, path.name) if label else path.name), f"{path.name} · {status}"
        self.session.last_document = path
        if opened.text:
            return ToolResult("ok", f"{path.name}\n{opened.text}"), path.name
        passages, note = await asyncio.to_thread(self._documents.query, question)
        if note:
            return ToolResult("failed", says("no passages", path.name)), f"{path.name} · failed"
        chosen, parents = [], set()
        for passage in passages:
            if passage.parent not in parents and len(chosen) < PASSAGES:
                parents.add(passage.parent)
                chosen.append(passage)
        if not chosen:
            return ToolResult("empty", path.name), path.name
        data = "\n\n".join(says("page", p.page, p.text[:PASSAGE_CHARS]) if p.page else p.text[:PASSAGE_CHARS]
                           for p in chosen)
        shown = await self._show_page(path, chosen[0], view)
        return ToolResult("ok", f"{path.name}\n{data}" + (f"\n{says('shown', shown)}" if shown else "")), path.name

    async def _show_page(self, path: Path, passage: Any, view: TurnView) -> str:
        """The place in his PDF with the best passage, unless he has it in front of him. Returns its name, once he sees it."""
        if view.shelf is None or not passage.page or path.suffix.lower() != ".pdf":
            return ""
        try:
            if view.seen and pages.is_on_screen(passage.text, await view.seen()):
                return ""
            found = await asyncio.to_thread(pages.region, path, passage.page, passage.text)
        except Exception as error:  # noqa: BLE001 - the answer does not need the picture
            logger.info("[tools] no picture of the page (%s)", type(error).__name__)
            return ""
        title = f"{path.name} · {passage.page}"
        return title if found and view.shelf.page(found[0], title=title, box=found[1]) and await view.shelf.seen() else ""

    # ── code ──

    async def _run_code(self, args: dict, view: TurnView) -> tuple[ToolResult, str]:
        """Runs in a container made for this one call. His files go in as copies."""
        staged: list[dict] = []
        for name in [*([args["file"]] if args.get("file") else []), *(args.get("files") or [])][:10]:
            path = await self._open_name(str(name), view)
            if path is None or not path.is_file():
                return ToolResult("missing", str(name)), ""
            if _blocked_name(path.name) or _blocked_name(path.resolve().name):
                return ToolResult("refused", path.name), path.name
            if path.stat().st_size > MAX_FILE_BYTES:
                return ToolResult("too_big", path.name), path.name
            staged.append({"name": path.name, "content": await asyncio.to_thread(
                path.read_text, encoding="utf-8-sig", errors="replace")})
        if args.get("change"):
            return await self._run_changed(args["change"], staged[0] if args.get("file") else None, view)
        code, his = str(args.get("code") or ""), None
        if not code.strip() and staged:
            his = staged.pop(0)
        else:
            his = await self._his_program(code, staged)
            staged = [f for f in staged if f is not his]
        language = args.get("language") or "python"
        if his:
            return await self._one_run(_his(his, language, staged), view)
        source = await self._source(code)
        if source is None:
            what = says("with his file", ", ".join(f["name"] for f in staged)) if staged else says("new code")
            return await self._one_run(Job(code, language, what, tuple(staged)), view)
        copy = Job(code, language, says("changed copy", source["name"]), tuple(staged), copy_of=source["name"], before=source["content"], first=source["content"])
        if self.session.ran.get(source["name"]) == source["content"]:
            return await self._one_run(copy, view, of=self.session.sheets.get(source["name"], 0))
        original: asyncio.Future[int] = asyncio.get_running_loop().create_future()
        # He sees and the model reads what his file does, also when the model only ran a corrected copy of it.
        self.session.ids += 1
        chip, started = {"id": self.session.ids, "name": "run_code"}, time.monotonic()
        view.report(**chip, state="started", detail=SOURCES["run_code"])

        async def as_it_is() -> ToolResult:
            result, seen = ToolResult("timeout"), ""
            try:
                result, seen = await self._one_run(_his(source, language, staged), view, last=False)
            finally:
                original.set_result(self.session.sheets.get(source["name"], 0))
                view.report(**chip, state="finished" if result.status in DID_RUN else "failed", detail=f"{SOURCES['run_code']} · {seen or result.status}",
                            ms=int((time.monotonic() - started) * 1000))
            return result
        first, (second, seen) = await asyncio.gather(as_it_is(), self._one_run(copy, view, of=original))
        if first.status not in DID_RUN:
            return second, seen
        return ToolResult(second.status, f"{first.data}\n\n{second.data}"), seen

    async def _run_changed(self, change: Any, file: Optional[dict], view: TurnView) -> tuple[ToolResult, str]:
        """The code of the last run with a few words changed, or else the file that is named. His file stays as it is."""
        last, of = self.session.last_run, self.session.last_sheet
        if last is None and file is None:
            return ToolResult("refused", says("no run")), ""
        code, why = _changed(last.code, change) if last else ("", "")
        if not code and file:
            again, not_there = _changed(file["content"], change)
            if again:
                code, last, of = again, _his(file, "python", []), self.session.sheets.get(file["name"], 0)
            why = why or not_there
        if not code:
            return ToolResult("refused", why), ""
        his = last.file or last.copy_of
        first = last.code if last.first is None else last.first
        now = "; ".join(code.splitlines()[n - 1].strip() for n in changed_lines(first, code)[:SAID_LINES])
        what = says("changed copy", his) if his else says("changed run")
        return await self._one_run(replace(last, code=code, what=what, file="", copy_of=his, before=last.code, first=first, now=now), view, of=of)

    async def _one_run(self, job: Job, view: TurnView, *, of: Any = 0, last: bool = True) -> tuple[ToolResult, str]:
        """`of`: the result that this one stands beside, or a future of it. `last`: a later `change` starts from here."""
        outcome = await self._in_sandbox({"language": job.language, "code": job.code, "files": list(job.staged)})
        what = job.what
        if outcome.exit_code is None and not outcome.timed_out:
            reason = _sandbox_reason(outcome.note_ar)
            if view.shelf:
                view.shelf.nothing_ran(job.title, "not running" if reason == "no docker" else "failed", code=job.code)
            return ToolResult("failed", says(reason)), "not running" if reason == "no docker" else ""
        sheet, made = 0, []
        if view.shelf:
            of = await of if isinstance(of, asyncio.Future) else of
            sheet = view.shelf.run(outcome, code=job.code, title=job.title, main=main_file(job.language), before=job.before, his=bool(job.copy_of), of=of)
            made = await view.shelf.made(getattr(outcome, "made", ()))
        if job.file:
            self.session.ran[job.file], self.session.sheets[job.file] = job.code, sheet
        if last:
            self.session.last_run, self.session.last_sheet = job, sheet
        data = says("ran", what, outcome.exit_code) + (f"\n{says('changed', job.now)}" if job.now else "")
        for label, stream in (("output", outcome.stdout_tail), ("errors", outcome.stderr_tail)):
            if stream.strip():
                data += "\n" + says(label, stream.strip()[-OUTPUT_CHARS:])
        if sheet and await view.shelf.seen():
            data += "\n" + says("shown", ", ".join(["code", *(["output"] if (outcome.stdout_tail + outcome.stderr_tail).strip() else []), *made]))
        status, end = ("stopped", "stopped") if outcome.timed_out else \
            ("ok" if outcome.exit_code == 0 else "error", f"exit {outcome.exit_code}")
        return ToolResult(status, data), f"{what} · {end}"

    async def _his_program(self, code: str, staged: list[dict]) -> Optional[dict]:
        """His file, when the code only starts it or repeats it. The model likes to type a file again that it has read, and
        leaves out the empty lines: then the file itself runs, so that the line numbers are his."""
        started = _STARTS.fullmatch(code.strip())
        if started:
            return next((f for f in staged if f["name"].casefold() == started[1].casefold()), None)
        return next((file for file in [*staged, *await self._read_files()] if _same_program(file["content"], code)), None)

    async def _source(self, code: str) -> Optional[dict]:
        """His file that `code` is a changed copy of: most of its lines are the same."""
        lines = _lines(code)
        files = await self._read_files()
        alike = await asyncio.to_thread(lambda: [(SequenceMatcher(None, _lines(file["content"]), lines, autojunk=False).ratio(), i, file) for i, file in enumerate(files)])
        best = max(alike, default=(0.0, 0, None))
        return best[2] if best[0] >= COPY_LIKE else None

    async def _read_files(self) -> list[dict]:
        """The last five files that were read, as they are now."""
        found = []
        for path in list(self.session.files.values())[-5:]:
            try:
                found.append({"name": path.name, "content": await asyncio.to_thread(path.read_text, encoding="utf-8-sig", errors="replace")})
            except OSError:
                continue
        return found

    async def _in_sandbox(self, args: dict) -> Any:
        """When the turn is cut the container is killed, even if Docker is still creating it."""
        live: dict[str, Any] = {"name": None, "stop": False}

        def active(name: Optional[str]) -> bool:
            """True when the turn was cut meanwhile, and the container must not start."""
            self.containers.discard(live["name"])
            live["name"] = name
            if name:
                self.containers.add(name)
            if name and live["stop"]:
                self._later(self._kill(name))
            return live["stop"]

        task = asyncio.ensure_future(self._make_runner(on_active=active).run(args))
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            live["stop"] = True
            if live["name"]:
                self._later(self._kill(live["name"]))
            self._later(_quiet(task))         # the runner removes the container itself
            raise

    def _later(self, work: Awaitable[Any]) -> None:
        task = asyncio.ensure_future(work)
        self._cleanup.add(task)
        task.add_done_callback(self._cleanup.discard)

    async def settle(self) -> None:
        """Wait until every cut container is gone."""
        while self._cleanup:
            await asyncio.gather(*self._cleanup, return_exceptions=True)
        await self.sandbox.settle()

    # ── the screen ──

    async def _look(self, args: dict, view: TurnView) -> tuple[ToolResult, str]:
        return await view.look() or ToolResult("failed"), ""

    # ── scenes ──

    async def _change_scene(self, args: dict, view: TurnView) -> ToolResult:
        """Only a scene that loads has a chip, `build`: a change of the open one is seen at once."""
        opens, started = args.get("do") == "open", time.monotonic()
        self.session.ids += opens
        chip = {"id": self.session.ids, "name": "build"}
        if opens:
            view.report(**chip, state="started", detail=str(args.get("name") or ""))
        result = await view.scene(args)
        took = int((time.monotonic() - started) * 1000)
        if opens:
            good = result.status == "ok"
            view.report(**chip, state="finished" if good else "failed", detail=str(args.get("name") or "") if good else result.status, ms=took)
        logger.info("[tools] scene %s %s in %d ms", args.get("do"), result.status, took)
        return result

    async def aclose(self) -> None:
        await self.settle()
        await self.sandbox.aclose()
        for part in (self._search, self._fetcher):
            if part is not None and hasattr(part, "aclose"):
                await part.aclose()


SOURCES = {"run_code": "Docker"}


def _his(file: dict, language: str, staged: list[dict]) -> Job:
    """His file as it is. Its ending says the language."""
    name = file["name"]
    return Job(file["content"], {".py": "python", ".sh": "bash"}.get(Path(name).suffix.lower()) or language, says("his file", name), tuple(staged), file=name)


def _changed(code: str, change: Any) -> tuple[str, str]:
    """The code with every [old, new] of the list put in, or nothing and why not."""
    for pair in change if isinstance(change, list) else [None]:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2 or not all(isinstance(text, str) for text in pair) or not pair[0]:
            return "", says("no pairs")
        if code.count(pair[0]) != 1:
            return "", says("not once", pair[0], code.count(pair[0]))
        code = code.replace(pair[0], pair[1])
    return code, ""


async def _quiet(task: asyncio.Task) -> None:
    await asyncio.gather(task, return_exceptions=True)


class _Run:
    """One run in the sandbox that this turn may stop."""

    def __init__(self, sandbox: Sandbox, on_active: Callable[[Optional[str]], bool]) -> None:
        self._sandbox, self._on_active = sandbox, on_active

    async def run(self, args: dict) -> Outcome:
        return await self._sandbox.run(args, self._on_active)


async def _docker_kill(name: str) -> None:
    from muthis_plugins.sandbox_exec.docker_cmd import build_kill
    process = await asyncio.create_subprocess_exec(*build_kill(name), stdout=asyncio.subprocess.DEVNULL,
                                                   stderr=asyncio.subprocess.DEVNULL)
    await process.wait()


def _lines(code: str) -> list[tuple[int, str]]:
    """How deep each line stands and its signs: what a program is, however it is spaced."""
    return [(len(line) - len(line.lstrip()), "".join(line.split())) for line in code.splitlines() if line.strip()]


def _same_program(his: str, typed: str) -> bool:
    """The same, however it is spaced, quoted or commented."""
    if _lines(his) == _lines(typed):
        return True
    try:
        return ast.dump(ast.parse(his)) == ast.dump(ast.parse(typed))
    except (SyntaxError, ValueError):
        return False


def _sandbox_reason(note: Optional[str]) -> str:
    """The label of the reason, see `prompt.RESULTS`."""
    from muthis_plugins.sandbox_exec import runner
    return {runner.DOCKER_UNAVAILABLE_AR: "no docker", runner.BAD_LANGUAGE_AR: "language", runner.NO_CODE_AR: "no code",
            runner.FILES_TOO_LARGE_AR: "files too big"}.get(note or "", "nothing ran")


def _file_status(note: str) -> str:
    if note == file_notes.FILE_BLOCKED_AR:
        return "refused"
    if note == file_notes.FILE_TOO_LARGE_AR:
        return "too_big"
    if note == file_notes.FILE_NOT_TEXT_AR or "PDF" in note or "Word" in note:
        return "unsupported"
    return "failed" if note == file_notes.FILE_READ_ERROR_AR else "missing"


def _document_status(note: str, path: Path) -> tuple[str, str]:
    """The status of a document that was not opened, and the label that explains it."""
    def is_like(template: str) -> bool:
        return note.startswith(template.split("{")[0])
    if note == document_notes.PDF_SCANNED_AR:
        return "no_text", "scanned"
    if note == document_notes.DOC_EMPTY_AR:
        return "no_text", "no text"
    if is_like(document_notes.DOC_TOO_LARGE_AR):
        return "too_big", ""
    if is_like(document_notes.DOC_UNSUPPORTED_AR):
        return "unsupported", ""
    if note == document_notes.DOC_ENCODER_UNAVAILABLE_AR:
        return "failed", "no passages"
    return ("failed" if path.is_file() else "missing"), ""


def _page_status(page: Any) -> str:
    return {transport.TIMEOUT_AR: "timeout", transport.TOO_LARGE_AR: "too_big",
            net_fetcher.ROBOTS_BLOCKED_AR: "refused", net_fetcher.PDF_UNSUPPORTED_AR: "unsupported",
            net_fetcher.CONTENT_TYPE_AR: "unsupported", address_guard.BLOCKED_ADDRESS_AR: "refused",
            address_guard.SCHEME_AR: "refused", address_guard.BAD_URL_AR: "refused"}.get(page.text_ar, "failed")


__all__ = ["Session", "Toolbox", "TurnView", "same_link", "site"]

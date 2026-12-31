"""One container for one run, with one more always waiting.

The restrictions are those of `DEC3_FLAGS`, word for word: no network, nobody's user, a read-only disk and 256 MB of `/work` in memory. The
program, his files and its input go in through stdin. What the program leaves in `/work` comes back behind its output, after a word that
only this run knows, because a container without a disk is empty the moment it stops.

Docker Desktop stops its Linux machine after five idle minutes and needs 3 to 10 s to come back. `key_down` starts it again while he is still
talking. Measured on this laptop, see `STATE.md`.
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
import secrets
import time
from asyncio.subprocess import DEVNULL, PIPE
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Optional

from ..file_reader import stage_file_gate
from . import flight

logger = logging.getLogger("muthis.v6.sandbox")

SLIM = "python:3.12-slim"
WITH_PLOTS = "muthis-sandbox:1"          # made once by scripts/v6_sandbox_image.py: the slim image with numpy and matplotlib
LABEL = "muthis.owner"                   # the process that made a container, so that the next start finds what was left
LIMIT_S = 20.0
OUTPUT_BYTES = 64 * 1024                 # the end of each stream
FILES_BYTES = 40 * 1024 * 1024           # of what it brings back, in base64
SHORT_S = 15.0                           # for a command that runs nothing
QUIET_S = 240.0                          # Docker may be asleep after five minutes
RECENT_S = 600.0

# Runs inside the container. `show` of matplotlib saves the open figures and closes them, as closing their windows would. What is still open at
# the end is saved too: registered after the import of matplotlib, so that it runs before matplotlib throws its figures away.
_SHOW = r'''
import atexit
from matplotlib.backends.backend_agg import FigureCanvasAgg as FigureCanvas
from matplotlib.backend_bases import FigureManagerBase as FigureManager
count = 0
def show(*args, **kwargs):
    global count
    from matplotlib import pyplot
    for number in pyplot.get_fignums():
        if count < 3:
            count += 1
            pyplot.figure(number).savefig("/work/fig%d.png" % count, dpi=130)
        pyplot.close(number)
atexit.register(show)
'''
_BOOT = r'''
import base64, json, os, shutil, subprocess, sys
p = json.loads(sys.stdin.buffer.read() or b"{}")
if not p: sys.exit(0)
os.makedirs("/work/.boot/mpl")
for name, text in p["boot"].items():
    open("/work/.boot/" + name, "w").write(text)
if os.path.isdir("/opt/mpl"): shutil.copytree("/opt/mpl", "/work/.boot/mpl", dirs_exist_ok=True)
for name, data in p["files"].items():
    open("/work/" + name, "wb").write(base64.b64decode(data))
def there():
    return {f.name: (f.stat().st_mtime_ns, f.stat().st_size) for f in os.scandir("/work") if f.is_file()}
before = there()
env = dict(os.environ, PYTHONPATH="/work/.boot", MPLBACKEND="module://muthis_show", MPLCONFIGDIR="/work/.boot/mpl", PYTHONDONTWRITEBYTECODE="1", HOME="/work", PYTHONIOENCODING="utf-8")
try: code = subprocess.run(p["argv"], cwd="/work", input=base64.b64decode(p["stdin"]), env=env).returncode
except FileNotFoundError:
    sys.stderr.write("interpreter not available in image\n"); code = 127
made, room = [], 28000000
for name, now in sorted(there().items(), key=lambda f: f[1]):
    if before.get(name) == now or len(made) >= 20: continue
    keep = name.lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".csv")) and now[1] <= room
    room -= now[1] if keep else 0
    made.append([name, now[1], base64.b64encode(open("/work/" + name, "rb").read()).decode() if keep else None])
sys.stdout.flush(); sys.stdout.buffer.write(b"\n" + p["end"].encode() + json.dumps(made).encode()); sys.stdout.flush()
sys.exit(code if code >= 0 else 128 - code)
'''
_COMMAND = f"import base64;exec(base64.b64decode('{base64.b64encode(_BOOT.encode()).decode()}'))"
_RUN = {"python": ("main.py", ["python", "/work/main.py"]), "bash": ("main.sh", ["bash", "/work/main.sh"])}
_NO_DOCKER = ("error response from daemon", "error during connect", "cannot connect to the docker", "failed to connect to the docker", "docker desktop is", "failed to initialize")
_IN_USE = b"being used by another process"          # two docker commands, or a virus scanner, at the same file of its settings

Exec = Callable[..., Awaitable[Any]]


@dataclass(frozen=True)
class Made:
    """A file that the program left. `data` is None when it is only named."""
    name: str
    size: int
    data: Optional[bytes] = None


@dataclass(frozen=True)
class Outcome:
    exit_code: Optional[int] = None
    stdout_tail: str = ""
    stderr_tail: str = ""
    timed_out: bool = False
    note_ar: Optional[str] = None        # the reason of the old runner when nothing ran
    ms: int = 0
    made: tuple[Made, ...] = field(default=())


def main_file(language: str) -> str:
    return _RUN[language][0]


class Sandbox:
    """`key_down` while he talks, `run` for a program, `aclose` at the end."""

    def __init__(self, *, execute: Exec = asyncio.create_subprocess_exec, clock: Callable[[], float] = time.monotonic, limit_s: float = LIMIT_S) -> None:
        self._exec, self._clock, self._limit = execute, clock, limit_s
        self._image = ""
        self._spare: Optional[asyncio.Task] = None      # -> the name of a container that was created and not started, or ""
        self._used_at = -1e9                            # when Docker last did something for us
        self._ran_at = -1e9
        self._work: set[asyncio.Task] = set()
        self._closed = False

    # ── before a run ──

    def key_down(self, *, editor: bool) -> None:
        """F9: a question about code may come, and Docker may be asleep."""
        now = self._clock()
        if (editor or now - self._ran_at < RECENT_S) and now - self._used_at > QUIET_S:
            self._used_at = now
            self._later(self._wake())

    async def _wake(self) -> None:
        """One container that does nothing brings the Linux machine back. Listing alone does not."""
        began = time.monotonic()
        code, _, _ = await self._command("run", "--rm", *self._flags(), await self._which(), "true")
        flight.note("docker", what="wake", ok=code == 0, ms=(time.monotonic() - began) * 1000)
        if code == 0:
            self.ready()

    def ready(self) -> None:
        """Have one waiting for the next run."""
        if self._spare is None and not self._closed:
            self._spare = asyncio.ensure_future(self._create("spare"))

    async def _create(self, what: str) -> str:
        """The name of a new container, "" when Docker does not answer."""
        from muthis_plugins.sandbox_exec.docker_cmd import new_container_name
        began, name = time.monotonic(), new_container_name()
        code, _, _ = await self._command("create", "-i", "--name", name, *self._flags(), await self._which(), "python", "-c", _COMMAND)
        flight.note("docker", what=what, ok=code == 0, ms=(time.monotonic() - began) * 1000)
        return name if code == 0 else ""

    @staticmethod
    def _flags() -> list[str]:
        from muthis_plugins.sandbox_exec.docker_cmd import DEC3_FLAGS
        return ["--label", f"{LABEL}={os.getpid()}", *DEC3_FLAGS]

    async def _which(self) -> str:
        """The image with matplotlib when he has made it."""
        if not self._image:
            code, found, _ = await self._command("images", "-q", WITH_PLOTS)
            if code:
                return SLIM                              # Docker is closed: ask again next time
            self._image = WITH_PLOTS if found.strip() else SLIM
        return self._image

    async def plots(self) -> bool:
        return await self._which() == WITH_PLOTS

    async def sweep(self) -> int:
        """Remove what a program that ended badly left behind. A container of a process that still lives is not ours to touch."""
        code, out, _ = await self._command("ps", "-a", "--filter", f"label={LABEL}", "--format", f'{{{{.Names}}}} {{{{.Label "{LABEL}"}}}}')
        left = [line.split()[0] for line in out.decode("utf-8", "replace").splitlines() if len(line.split()) == 2 and not _lives(line.split()[1])] if code == 0 else []
        if left:
            await self._command("rm", "-f", *left)
            flight.note("docker", what="left", ok=True, ms=len(left))
        return len(left)

    # ── a run ──

    async def run(self, args: dict, on_active: Callable[[Optional[str]], Any] = lambda name: None) -> Outcome:
        """Never raises, except when it is cancelled. `on_active` gets the name of the container; True from it means: do not start."""
        from muthis_plugins.sandbox_exec import runner as old
        language, code = str(args.get("language") or "python"), str(args.get("code") or "")
        if language not in _RUN or not code.strip():
            return Outcome(note_ar=old.NO_CODE_AR if language in _RUN else old.BAD_LANGUAGE_AR)
        files = {str(f["name"]): str(f["content"]).encode() for f in args.get("files") or []}
        if sum(map(len, files.values())) > old.MAX_TOTAL_FILE_BYTES:
            return Outcome(note_ar=old.FILES_TOO_LARGE_AR)
        refused = next((note for name, data in files.items() if (note := stage_file_gate(name, data))), None)
        if refused:
            return Outcome(note_ar=refused)
        end, (main, argv) = secrets.token_hex(16), _RUN[language]
        payload = json.dumps({"boot": {"muthis_show.py": _SHOW}, "argv": argv, "end": end,
                              "stdin": base64.b64encode(str(args.get("stdin") or "").encode()).decode(),
                              "files": {name: base64.b64encode(data).decode() for name, data in {**files, main: code.encode()}.items()}}).encode()
        began, spare = time.monotonic(), self._take()
        for waiting in (True, False) if spare is not None else (False,):
            name = await asyncio.shield(spare) if waiting else await self._create("normal")
            if not name:
                continue
            stopped = on_active(name)
            try:
                outcome = Outcome(note_ar=old.INTERNAL_ERROR_AR) if stopped else await self._start(name, payload, end.encode())
            except OSError:
                outcome = None
            finally:
                on_active(None)
                self._later(self._command("rm", "-f", name))        # he does not wait for it
            if stopped:
                return outcome
            if outcome is not None:
                self._used_at = self._ran_at = self._clock()
                flight.note("docker", what="used" if waiting else "normal", ok=True, ms=(time.monotonic() - began) * 1000)
                self.ready()
                return Outcome(**{**outcome.__dict__, "ms": int((time.monotonic() - began) * 1000)})
        return Outcome(note_ar=old.DOCKER_UNAVAILABLE_AR)

    def _take(self) -> Optional[asyncio.Task]:
        spare, self._spare = self._spare, None
        return spare

    async def _start(self, name: str, payload: bytes, end: bytes, *, again: bool = True) -> Optional[Outcome]:
        """None when Docker could not start this container."""
        from muthis_plugins.sandbox_exec.docker_cmd import build_kill, build_start, tail_text
        process = await self._exec(*build_start(name), stdin=PIPE, stdout=PIPE, stderr=PIPE)
        try:
            process.stdin.write(payload)
            await process.stdin.drain()
            process.stdin.close()
        except (ConnectionError, OSError):
            pass                                          # it ended before it read: its error says why
        reading = asyncio.gather(_read(process.stdout, end), _read(process.stderr, b""))
        timed_out = False
        try:
            (out, made), (err, _) = await asyncio.wait_for(asyncio.shield(reading), self._limit)
        except TimeoutError:
            timed_out = True
            await self._command(*build_kill(name)[1:])
            (out, made), (err, _) = await reading
        except asyncio.CancelledError:
            reading.cancel()
            raise
        code, errors = await process.wait(), tail_text(err, OUTPUT_BYTES)
        if made is None and code and again and _IN_USE in err:
            await asyncio.sleep(0.1)
            return await self._start(name, payload, end, again=False)
        if made is None and not timed_out and code and errors.lower().lstrip().startswith(_NO_DOCKER):
            logger.info("[sandbox] Docker did not start it")
            return None
        return Outcome(code, tail_text(out, OUTPUT_BYTES), errors, timed_out, made=_files(made))

    # ── small things ──

    async def _command(self, *words: str, again: bool = True) -> tuple[int, bytes, bytes]:
        try:
            process = await self._exec("docker", *words, stdin=DEVNULL, stdout=PIPE, stderr=PIPE)
            out, err = await asyncio.wait_for(process.communicate(), SHORT_S)
            if process.returncode and again and _IN_USE in err:
                await asyncio.sleep(0.1)
                return await self._command(*words, again=False)
            return process.returncode, out, err
        except TimeoutError:
            process.kill()
            return -1, b"", b""
        except OSError:                                   # Docker is not installed
            return -1, b"", b""

    def _later(self, work: Awaitable[Any]) -> None:
        task = asyncio.ensure_future(work)
        self._work.add(task)
        task.add_done_callback(self._work.discard)

    async def settle(self) -> None:
        while self._work:
            await asyncio.gather(*self._work, return_exceptions=True)

    async def aclose(self) -> None:
        self._closed, spare = True, self._take()
        if spare is not None and (name := await spare):
            await self._command("rm", "-f", name)
        await self.settle()


async def _read(stream: Any, end: bytes) -> tuple[bytes, Optional[bytes]]:
    """The last part of what the program wrote, and what our own script wrote behind the word `end`."""
    kept, behind = bytearray(), None
    while chunk := await stream.read(65536):
        if behind is not None:
            behind += chunk[:max(0, FILES_BYTES - len(behind))]
            continue
        kept += chunk
        at = kept.rfind(end) if end else -1
        if at >= 0:
            behind = bytearray(kept[at + len(end):])
            del kept[max(0, at - 1):]                     # and the line break in front of it
        elif len(kept) > OUTPUT_BYTES + 2 * len(end):
            del kept[:-(OUTPUT_BYTES + len(end))]
    return bytes(kept), None if behind is None else bytes(behind)


def _files(made: Optional[bytes]) -> tuple[Made, ...]:
    try:
        return tuple(Made(str(name)[:80], int(size), base64.b64decode(data) if data else None) for name, size, data in json.loads(made or b"[]"))
    except (ValueError, TypeError):
        return ()


def _lives(owner: str) -> bool:
    """Whether the process that made a container is still running."""
    import ctypes
    if not owner.isdigit():
        return False
    kernel = ctypes.WinDLL("kernel32")
    kernel.OpenProcess.restype = ctypes.c_void_p
    process, code = kernel.OpenProcess(0x1000, False, int(owner)), ctypes.c_uint32()
    if not process:
        return False
    kernel.GetExitCodeProcess(ctypes.c_void_p(process), ctypes.byref(code))
    kernel.CloseHandle(ctypes.c_void_p(process))
    return code.value == 259                              # STILL_ACTIVE


__all__ = ["LABEL", "Made", "Outcome", "SLIM", "Sandbox", "WITH_PLOTS", "main_file"]

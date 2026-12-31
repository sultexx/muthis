"""Starts the stage, ends it with the core, and starts it again when it broke."""

from __future__ import annotations

import asyncio
import logging
import os
import time
from pathlib import Path
from typing import Any, Awaitable, Callable, Optional

from .stage_server import StageServer

logger = logging.getLogger("muthis.v6.stage_process")

ENV_URL, ENV_DIR = "MUTHIS_STAGE_URL", "MUTHIS_STAGE_DIR"
RESTARTS = 3                   # one after the other. A stage that stood for a while has earned them again
STOOD_S = 60.0
CLOSED_BY_HIM_S = 2.0          # a stage that ends well this soon after its connection was closed from the tray
ELECTRON = Path("node_modules/electron/dist/electron.exe")
# The panel is hidden until its scene is ready, and Chromium starves a hidden page: the engine opened in 8 to 12 s, and in
# 1.1 s with this switch (30 December 2026, laptop at 11 to 26% load).
SWITCHES = ("--disable-renderer-backgrounding",)

Spawn = Callable[[Path, dict], Awaitable[Any]]


async def spawn(folder: Path, env: dict) -> Any:
    process = await asyncio.create_subprocess_exec(str(folder / ELECTRON), *SWITCHES, str(folder), env=env, cwd=str(folder),
                                                   stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.DEVNULL,
                                                   stderr=asyncio.subprocess.DEVNULL)
    tie_to_us(process.pid)
    return process


def tie_to_us(pid: int) -> None:
    """Windows ends the stage when this process ends, also when it crashes: a job object that is closed with us."""
    import ctypes
    from ctypes import wintypes

    class Basic(ctypes.Structure):
        _fields_ = [("a", ctypes.c_int64), ("b", ctypes.c_int64), ("flags", wintypes.DWORD), ("c", ctypes.c_size_t),
                    ("d", ctypes.c_size_t), ("e", wintypes.DWORD), ("f", ctypes.c_size_t), ("g", wintypes.DWORD),
                    ("h", wintypes.DWORD)]

    class Extended(ctypes.Structure):
        _fields_ = [("basic", Basic), ("io", ctypes.c_uint64 * 6), ("rest", ctypes.c_size_t * 4)]
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    if not hasattr(tie_to_us, "job"):
        job, limits = kernel.CreateJobObjectW(None, None), Extended()
        limits.basic.flags = 0x2000                       # kill on job close
        kernel.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits))
        tie_to_us.job = job                               # type: ignore[attr-defined]
    process = kernel.OpenProcess(0x0101, False, pid)      # terminate, set quota
    if not process or not kernel.AssignProcessToJobObject(tie_to_us.job, process):     # type: ignore[attr-defined]
        logger.warning("[stage] not tied to this process (%d)", ctypes.get_last_error())
    if process:
        kernel.CloseHandle(process)


def pids() -> list[int]:
    """The processes of the stage: whatever is in the job, also the ones that it started itself."""
    import ctypes
    from ctypes import wintypes

    class List(ctypes.Structure):
        _fields_ = [("assigned", wintypes.DWORD), ("count", wintypes.DWORD), ("ids", ctypes.c_size_t * 64)]
    if not hasattr(tie_to_us, "job"):
        return []
    kernel, found = ctypes.WinDLL("kernel32"), List()
    kernel.QueryInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p]
    kernel.QueryInformationJobObject(tie_to_us.job, 3, ctypes.byref(found), ctypes.sizeof(found), None)
    return list(found.ids[:found.count])


class StageProcess:
    def __init__(self, server: StageServer, folder: Path, *, start: Spawn = spawn, pause_s: float = 1.0, stood_s: float = STOOD_S) -> None:
        self._server, self.folder, self._spawn, self._pause, self._stood = server, folder, start, pause_s, stood_s
        self._process: Any = None
        self._watch: Optional[asyncio.Task] = None
        self.starts = 0

    @property
    def ready(self) -> bool:
        return (self.folder / ELECTRON).is_file() and (self.folder / "node_modules/three").is_dir()

    def start(self) -> None:
        self._watch = asyncio.ensure_future(self._keep())

    async def _keep(self) -> None:
        while self.starts <= RESTARTS:
            self.starts += 1
            # The address is private: never logged, never on a command line. The stage needs none of the keys.
            env = {k: v for k, v in os.environ.items() if not k.endswith("_KEY")} | {ENV_URL: self._server.fresh_url()}
            try:
                self._process = await self._spawn(self.folder, env)
            except OSError as error:
                logger.warning("[stage] could not start (%s)", type(error).__name__)
                return
            began = time.monotonic()
            code = await self._process.wait()
            if time.monotonic() - began > self._stood:
                self.starts = 1
            await asyncio.sleep(self._pause)                               # the server notices the lost connection
            if code == 0 and self._server.left_at and time.monotonic() - self._pause - self._server.left_at < CLOSED_BY_HIM_S:
                logger.info("[stage] closed by him")
                return
            logger.warning("[stage] ended with %s, started %d time(s)", code, self.starts)

    async def close(self) -> None:
        if self._watch is not None:
            self._watch.cancel()
            await asyncio.gather(self._watch, return_exceptions=True)
        if self._process is not None and self._process.returncode is None:
            self._process.terminate()
            await self._process.wait()


__all__ = ["ENV_DIR", "ENV_URL", "RESTARTS", "StageProcess", "pids"]

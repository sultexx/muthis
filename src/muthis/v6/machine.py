"""What Windows says about this process and this laptop, read with ctypes. For the flight recorder; 0.1 to 0.5 ms a call."""

from __future__ import annotations

import ctypes
import sys
import time
from ctypes import wintypes
from typing import Iterable

MB = 1024 * 1024
WINDOWS = sys.platform == "win32"


class _Memory(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD), *((name, ctypes.c_size_t) for name in (
        "peak", "working", "peak_paged", "paged", "peak_nonpaged", "nonpaged", "pagefile", "peak_pagefile", "private"))]


class _Machine(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("load", wintypes.DWORD), *((name, ctypes.c_uint64) for name in (
        "ram", "ram_free", "commit", "commit_free", "virtual", "virtual_free", "extended"))]


if WINDOWS:
    _kernel = ctypes.WinDLL("kernel32")
    _kernel.GetCurrentProcess.restype = _kernel.OpenProcess.restype = wintypes.HANDLE
    _kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    _kernel.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD]
    _kernel.GetProcessTimes.argtypes = [wintypes.HANDLE, *[ctypes.c_void_p] * 4]
    _kernel.GetProcessHandleCount.argtypes = [wintypes.HANDLE, ctypes.c_void_p]


def awake_s() -> float:
    """A clock that stands still while the laptop sleeps. Beside `perf_counter` it tells a sleep from a standstill."""
    if not WINDOWS:
        return time.perf_counter()
    ticks = ctypes.c_uint64()
    _kernel.QueryUnbiasedInterruptTime(ctypes.byref(ticks))
    return ticks.value / 1e7


def _private_mb(process: int) -> float:
    memory = _Memory(cb=ctypes.sizeof(_Memory))
    return memory.private / MB if _kernel.K32GetProcessMemoryInfo(process, ctypes.byref(memory), memory.cb) else 0.0


def private_mb(pids: Iterable[int]) -> float:
    """What these processes hold together."""
    total = 0.0
    for pid in pids if WINDOWS else ():
        process = _kernel.OpenProcess(0x1000, False, pid)              # PROCESS_QUERY_LIMITED_INFORMATION
        if process:
            total += _private_mb(process)
            _kernel.CloseHandle(process)
    return total


_last: dict[str, float] = {}


def _cpu() -> dict:
    """Shares since the last call, in percent of the whole laptop."""
    idle, kernel, user = (wintypes.FILETIME() for _ in range(3))
    _kernel.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user))
    idle_t, kernel_t, user_t = ((t.dwHighDateTime << 32) + t.dwLowDateTime for t in (idle, kernel, user))
    now = {"all": kernel_t + user_t, "idle": idle_t, "ours": time.process_time() * 1e7}
    passed, out = {k: now[k] - _last.get(k, 0) for k in now}, {}
    if _last and passed["all"] > 0:
        out = {"cpu": 100 * (1 - passed["idle"] / passed["all"]), "core_cpu": 100 * passed["ours"] / passed["all"]}
    _last.update(now)
    return out


def load() -> dict:
    if not WINDOWS:
        return {}
    machine, handles = _Machine(size=ctypes.sizeof(_Machine)), wintypes.DWORD()
    _kernel.GlobalMemoryStatusEx(ctypes.byref(machine))
    me = _kernel.GetCurrentProcess()
    _kernel.GetProcessHandleCount(me, ctypes.byref(handles))
    return {"core_mb": _private_mb(me), "free_mb": machine.ram_free / MB, "commit_free_mb": machine.commit_free / MB, "handles": handles.value, **_cpu()}


def age_ms() -> float:
    """How long this process has been running."""
    if not WINDOWS:
        return time.process_time() * 1000
    made, other, now = wintypes.FILETIME(), wintypes.FILETIME(), wintypes.FILETIME()
    _kernel.GetProcessTimes(_kernel.GetCurrentProcess(), ctypes.byref(made), *(ctypes.byref(other),) * 3)
    _kernel.GetSystemTimeAsFileTime(ctypes.byref(now))
    return (((now.dwHighDateTime - made.dwHighDateTime) << 32) + now.dwLowDateTime - made.dwLowDateTime) / 1e4


def about() -> dict:
    """The laptop, for the first line of a session."""
    if not WINDOWS:
        return {}
    machine = _Machine(size=ctypes.sizeof(_Machine))
    _kernel.GlobalMemoryStatusEx(ctypes.byref(machine))
    return {"ram_mb": machine.ram / MB, "zoom": ctypes.windll.user32.GetDpiForSystem()}


__all__ = ["about", "age_ms", "awake_s", "load", "private_mb"]

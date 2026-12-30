"""How much of a real window Windows UI Automation gives, and how fast: VS Code, Edge, File Explorer and Settings.

    python scripts/measure_windows.py

Opens its own windows with an empty profile and a generated folder, reads each one through v6's own reader, and closes
only what it opened. It prints numbers, never a name from a window.
"""

from __future__ import annotations

import ctypes
import statistics
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO / "src"), str(REPO / "scripts")]

import race_screens  # noqa: E402
import v6_voice  # noqa: E402
from muthis.v6.elements import LIMIT_S, _Uia, choose  # noqa: E402

user32 = ctypes.windll.user32
CODE = Path.home() / "AppData/Local/Programs/Microsoft VS Code/Code.exe"


def windows() -> set[int]:
    found: set[int] = set()

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(window, _):
        if user32.IsWindowVisible(window) and user32.GetWindowTextLengthW(window):
            found.add(window)
        return True
    user32.EnumWindows(each, 0)
    return found


def opened(command, limit_s: float = 15.0) -> int:
    """The window that this command opened, or 0."""
    before = windows()
    subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    end = time.monotonic() + limit_s
    while time.monotonic() < end:
        new = [w for w in windows() - before if _size(w) > 200_000]
        if new:
            return new[0]
        time.sleep(0.05)
    return 0


def _size(window: int) -> int:
    box = wintypes.RECT()
    user32.GetWindowRect(wintypes.HWND(window), ctypes.byref(box))
    return (box.right - box.left) * (box.bottom - box.top)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    v6_voice.make_demo()
    demo, uia = v6_voice.DEMO, _Uia()
    screen = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
    print(f"screen {screen[0]}x{screen[1]}, limit {LIMIT_S * 1000:.0f} ms\n{'window':15}{'first read':>22}{'after 1.5 s':>22}{'later, median of 5':>24}")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as private:
        page = Path(private) / "form.html"
        page.write_text(race_screens.document(next(p for p in race_screens.PAGES if p.id == "form4")), encoding="utf-8")
        for name, command in (
                ("VS Code", [str(CODE), "--user-data-dir", f"{private}\\code", "--extensions-dir", f"{private}\\ext", "--new-window",
                             "--disable-workspace-trust", "--skip-welcome", str(demo / "robot.py")]),
                ("Edge", [race_screens.EDGE, f"--user-data-dir={private}\\edge", "--no-first-run", "--new-window", page.as_uri()]),
                ("File Explorer", ["explorer.exe", str(demo)]),
                ("Settings", ["cmd", "/c", "start", "ms-settings:display"])):
            if name == "VS Code" and not CODE.is_file():
                print(f"{name:15}not installed at the usual place")
                continue
            window = opened(command)
            if not window:
                print(f"{name:15}no new window (it may have been open already)")
                continue
            time.sleep(2.5)

            def read() -> tuple[int, int, float]:
                started = time.perf_counter()
                raw = uia.read(None, window)
                return len(raw.elements), len(choose(raw.elements, screen)[0]), (time.perf_counter() - started) * 1000
            first = read()
            time.sleep(1.5)
            second = read()
            later = [read() for _ in range(5)]
            shown = [f"{all_} found, {sent} sent, {ms:.0f} ms" for all_, sent, ms in
                     (first, second, (later[-1][0], later[-1][1], statistics.median(r[2] for r in later)))]
            print(f"{name:15}" + "   ".join(shown), flush=True)
            user32.PostMessageW(wintypes.HWND(window), 0x0010, 0, 0)          # WM_CLOSE, to our own window only
            time.sleep(1.0)


if __name__ == "__main__":
    main()

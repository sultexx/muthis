"""Which file is open in front of him: the name from the window title, the folder from the editor and Windows."""

from __future__ import annotations

import json
import logging
import os
import re
import sqlite3
import time
from pathlib import Path
from typing import Iterable, Iterator, Optional
from urllib.parse import unquote, urlsplit

logger = logging.getLogger("muthis.v6.front_file")

EDITORS = ("Code", "Cursor", "Windsurf", "VSCodium", "Code - Insiders")
SKIP = {".git", "node_modules", ".venv", "venv", "__pycache__", ".idea", "dist", "build", ".mypy_cache", "site-packages",
        "$recycle.bin", "appdata"}
WHOLE_CHARS = 8000             # a file up to this size goes beside the picture as a whole
AROUND = 60                    # lines before and after those on the screen, for a longer one
WINDOW_CHARS = 16_000
WALK_LIMIT_S = 1.0
WALK_ENTRIES = 40_000
CODE = {".py", ".pyw", ".ipynb", ".js", ".ts", ".jsx", ".tsx", ".html", ".css", ".ino", ".c", ".cpp", ".h", ".hpp", ".cs", ".java", ".kt", ".go", ".rs", ".rb", ".php", ".sh", ".ps1", ".sql", ".r", ".m",
        ".json", ".yaml", ".yml", ".toml", ".ini", ".xml"}
_EDITOR = re.compile(r"Visual Studio|Cursor$|Windsurf|VSCodium|PyCharm|IntelliJ|Notepad\+\+|Arduino IDE|Sublime Text|Jupyter")
_BROWSER = re.compile(r"(Google Chrome|Microsoft\W*Edge|Firefox|Brave|Opera|Vivaldi)\W*$")
DOCUMENTS = {".pdf", ".docx", ".doc", ".txt", ".md", ".pptx", ".xlsx"}
_NAME = re.compile(r"[^\\/:*?\"<>|\r\n]*?[^\\/:*?\"<>|\s]\.[A-Za-z0-9_]{1,12}(?![\w.])")


def names_in_title(title: str) -> list[str]:
    """File names in a window title, best first: «● main.py - demo - Visual Studio Code» gives main.py."""
    out: list[str] = []
    for part in re.split(r"\s+[-–—|]\s+", title):
        part = part.strip().lstrip("●*• ").strip()
        path = re.search(r"[A-Za-z]:\\[^*?\"<>|]+\.\w{1,12}", part)
        if path:
            out.insert(0, path[0])
            continue
        found = _NAME.match(part)
        if found and found[0].strip() not in out:
            out.append(found[0].strip())
    return [n for n in out if Path(n).suffix.lower() not in {".exe", ".com", ".sa", ".org", ".net"} or "\\" in n]


def is_editor(title: str) -> bool:
    """Code is in front of him: the program is one for code, or a file of code is named in the title and it is not a page of a browser."""
    return bool(_EDITOR.search(title)) or not _BROWSER.search(title) and any(Path(name).suffix.lower() in CODE for name in names_in_title(title))


def _uri_path(uri: str) -> Optional[Path]:
    parts = urlsplit(uri)
    if parts.scheme != "file" or parts.netloc:
        return None
    return Path(unquote(parts.path).lstrip("/"))


def _read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def editor_folders(roaming: Optional[Path] = None) -> list[Path]:
    """Folders open in VS Code and its relatives, then their recent ones. Read only."""
    roaming = roaming or Path(os.environ.get("APPDATA", ""))
    out: list[Path] = []
    for editor in EDITORS:
        store = roaming / editor / "User" / "globalStorage"
        if not store.is_dir():
            continue
        windows = _read_json(store / "storage.json").get("windowsState", {})
        for window in [windows.get("lastActiveWindow") or {}, *(windows.get("openedWindows") or [])]:
            out.append(_uri_path(window.get("folder") or window.get("folderUri") or ""))
        database = store / "state.vscdb"
        if database.is_file():
            try:
                with sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True, timeout=0.2) as db:
                    row = db.execute("select value from ItemTable where key='history.recentlyOpenedPathsList'").fetchone()
                for entry in json.loads(row[0]).get("entries", []) if row else []:
                    folder = _uri_path(entry.get("folderUri") or "")
                    file = _uri_path(entry.get("fileUri") or "")
                    out.append(folder or (file.parent if file else None))
            except (sqlite3.Error, ValueError, TypeError):
                pass
    return _existing(out)


def windows_recent(home: Optional[Path] = None) -> dict[str, float]:
    """File names Windows lists as recently opened, with the time of the entry."""
    recent = Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Recent" if home is None else home
    try:
        return {p.name[:-4].casefold(): p.stat().st_mtime for p in recent.glob("*.lnk")}
    except OSError:
        return {}


def _link_target(name: str) -> Optional[Path]:
    link = Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Recent" / f"{name}.lnk"
    if not link.is_file():
        return None
    try:
        import comtypes.client
        target = comtypes.client.CreateObject("WScript.Shell", dynamic=True).CreateShortcut(str(link)).TargetPath
        return Path(target) if target else None
    except Exception:  # noqa: BLE001 - COM is optional here
        return None


def _existing(paths: Iterable[Optional[Path]]) -> list[Path]:
    seen: dict[str, Path] = {}
    for path in paths:
        if path is not None and str(path) not in ("", ".") and path.is_dir():
            seen.setdefault(str(path).casefold(), path)
    return list(seen.values())


def user_folders() -> list[Path]:
    home = Path.home()
    return _existing([home / "Desktop", home / "Documents", home / "Downloads", home / "OneDrive/Desktop",
                      home / "OneDrive/Documents"])


def _walk(folder: Path, name: str, deadline: float) -> Iterator[Path]:
    wanted, seen = name.casefold(), 0
    for root, folders, files in os.walk(folder):
        folders[:] = [f for f in folders if f.casefold() not in SKIP]
        seen += len(files) + 1
        for file in files:
            if file.casefold() == wanted:
                yield Path(root) / file
        if seen > WALK_ENTRIES or time.monotonic() > deadline:
            return


def find(name: str, title: str = "", *, folders: Optional[list[Path]] = None) -> Optional[Path]:
    """The best file with this name. The folder named in the title wins, then the newest file."""
    path = Path(name)
    if path.is_absolute():
        return path if path.is_file() else None
    for shown in map(Path, names_in_title(title)):
        if shown.is_absolute() and shown.name.casefold() == path.name.casefold() and shown.is_file():
            return shown                       # the title says where it is
    direct = _link_target(path.name)
    if direct is not None and direct.is_file() and direct.name.casefold() == path.name.casefold() and folders is None:
        return direct
    deadline = time.monotonic() + WALK_LIMIT_S
    words = {w.strip().casefold() for w in re.split(r"\s+[-–—|]\s+", title)}
    for group in ([folders] if folders is not None else [editor_folders(), user_folders()]):
        found: list[tuple[bool, float, Path]] = []
        for folder in sorted(group, key=lambda f: f.name.casefold() not in words):
            for hit in _walk(folder, path.name, deadline):
                in_title = bool(words & {p.name.casefold() for p in hit.parents})
                try:
                    found.append((in_title, hit.stat().st_mtime, hit))
                except OSError:
                    continue
            if any(f[0] for f in found) or time.monotonic() > deadline:
                break
        if found:
            return max(found)[2]
    return None


def front_file(title: str, *, documents: bool = False, folders: Optional[list[Path]] = None) -> Optional[Path]:
    """The file the front window shows, or None."""
    names = names_in_title(title)
    if documents:
        names.sort(key=lambda n: Path(n).suffix.lower() not in DOCUMENTS)
    for name in names:
        hit = find(name, title, folders=folders)
        if hit is not None:
            return hit
    return None


def _found(rows: list[str], seen: Iterable[str]) -> tuple[list[int], int]:
    """The numbers of the lines that the recognised text of the screen shows, and how many lines are long enough to be known by their start."""
    from .locate import plain
    places: dict[str, int] = {}
    for number, row in enumerate(rows, 1):
        start = plain(row)[:24]
        if len(start) >= 8:
            places[start] = 0 if start in places else number          # 0: the same words twice say nothing
    found = sorted({n for text in seen for start in (plain(text), plain(text.lstrip("0123456789 "))) if (n := places.get(start[:24]))})
    return found, sum(1 for n in places.values() if n)


def is_this_one(rows: list[str], seen: Iterable[str]) -> bool:
    """Two files can have one name. The one in front of him has its lines on the screen."""
    found, known = _found(rows, seen)
    return len(found) >= min(3, max(1, known))


def on_screen(rows: list[str], seen: Iterable[str]) -> Optional[tuple[int, int]]:
    """The first and the last line of the file that he sees, or None."""
    found, _ = _found(rows, seen)
    best = max(((sum(first <= n < first + 90 for n in found), -first) for first in found), default=(0, 0))
    inside = [n for n in found if -best[1] <= n < -best[1] + 90]
    return (inside[0], inside[-1]) if len(inside) >= 3 else None


def lines_for_the_model(text: str, seen: Optional[Iterable[str]] = None) -> Optional[tuple[int, int, int, str]]:
    """First line, last line, how many there are, and the lines with their numbers. None when it is not known where he is in a long file."""
    rows = text.splitlines()
    if not rows:
        return None
    first, last = 1, len(rows)
    if len(text) > WHOLE_CHARS:
        place = on_screen(rows, seen or ())
        if place is None:
            return None
        first, last = max(1, place[0] - AROUND), min(len(rows), place[1] + AROUND)
    return first, last, len(rows), "\n".join(f"{n} {rows[n - 1]}" for n in range(first, last + 1))[:WINDOW_CHARS]


__all__ = ["CODE", "editor_folders", "is_editor", "find", "front_file", "is_this_one", "lines_for_the_model", "names_in_title", "on_screen"]

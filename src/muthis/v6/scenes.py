"""The tool `scene`: a change goes to the stage, and its result reaches the model before it speaks about it."""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any, Callable, Optional

from .contract import scene_values
from .hub import Hub
from .moves import plain
from .prompt import says
from .vendors.base import ToolResult

DOES = ("open", "set", "undo", "redo", "close")
LIMIT_S = 3.0              # for the first word of the stage
MOST_MODELS = 3            # saved models named beside one question
SAME_S = 0.4               # the stage has spoken, and nothing is as it was asked: then this is the answer


async def change(hub: Hub, turn: int, args: dict) -> ToolResult:
    do, scene, values = args.get("do"), str(args.get("name") or ""), args.get("set") or {}
    if do not in DOES or not isinstance(values, dict) or not hub.stage_ready:
        return ToolResult("refused", str(do) if hub.stage_ready else says("no stage"))
    names = [s["name"] for s in hub.scenes]
    model = saved(hub.parts, scene) if do == "open" and scene not in names and "part" in names else []
    if model:
        scene, values = "part", {"id": model[0][0], **values}       # a saved model by its own name
    if do == "open" and scene not in names:
        return ToolResult("missing", says("no scene", scene, ", ".join(names)))
    if do != "open" and not hub.scene:
        return ToolResult("missing", says("no open scene"))
    if do == "close":
        hub.send(turn, "scene.close")
        hub.scene, hub.scene_state = "", None
        return ToolResult("ok", says("closed"))
    before = hub.scene_state
    if do == "open" and (scene != hub.scene or before is None):
        clean, lost = scene_values(values)
        hub.scene, hub.scene_state = scene, None
        state = await _answer(hub, lambda: hub.send(turn, "scene.open", scene=scene, set=clean), lambda now: True)
    elif do in ("undo", "redo"):
        lost = []
        state = await _answer(hub, lambda: hub.send(turn, do), lambda now: before is None or now["state"] != before["state"])
        if state and before and state["state"] == before["state"]:
            return ToolResult("empty", says("nothing to", do))
    else:                                              # `open` of the scene that is open changes it, and never starts it again
        clean, lost = scene_values(values)
        state = before
        if clean:
            state = await _answer(hub, lambda: hub.send(turn, "scene.set", scene=hub.scene, set=clean),
                                  lambda now: all(_taken(key, value, now) for key, value in clean.items()))
        elif before and do == "open":
            return ToolResult("ok", f"{says('was open')}\n{told(before, lost)}")
        elif not before:
            state = None
    return ToolResult("ok", told(state, lost)) if state else ToolResult("timeout", says("scene", hub.scene or scene))


def _taken(key: str, value: Any, now: dict) -> bool:
    has = now["state"].get(key)
    return has == value or has == [value] or any(_about(d) == key for d in now.get("dropped", ()))


def _about(dropped: str) -> str:
    """`R2: 6 -> 100`, `sel:door` and `look.rotor` are about R2, sel and look."""
    return dropped.replace(".", ":").split(":")[0].strip()


async def _answer(hub: Hub, send: Callable[[], bool], ready: Callable[[dict], bool]) -> Optional[dict]:
    """The state that shows the change. Other reports may come first: he moves the mouse over the scene."""
    loop, last = asyncio.get_running_loop(), None
    with hub.reports() as reports:
        if not send():
            return None
        end = loop.time() + LIMIT_S
        while True:
            try:
                now = await asyncio.wait_for(reports.get(), min(SAME_S, end - loop.time()) if last else end - loop.time())
            except TimeoutError:
                return last
            if now is None:                            # closed, broken, or the stage is gone
                return None
            last = now
            if ready(now):
                return now


def told(state: dict, lost: Optional[list[str]] = None) -> str:
    """What the model reads about a scene: data only."""
    dropped = [*(lost or []), *(d for d in state.get("dropped", ()) if d not in (lost or []))]
    return json.dumps({"scene": state["scene"], "state": state["state"], "facts": state.get("facts", []),
                       **({"dropped": dropped} if dropped else {}), **({"selected": state["selected"]} if state.get("selected") else {})},
                      ensure_ascii=False, separators=(",", ":"))


def _bare(word: str) -> set[str]:
    """A word as it is, and without what Arabic writes at its front: «السيرفو», «للسيرفو» and «وبالسيرفو» are all سيرفو."""
    return {word, re.sub(r"^[وف]?(?:[بك]?ال|لل)(?=\w{2})", "", word)}


def saved(parts: list[dict], words: str) -> list[tuple[str, str]]:
    """The saved models that he names, with the name he used. Code finds them: the list never travels to the model."""
    said, found = [_bare(w) for w in plain(words.casefold().replace("_", " "))], []
    for part in parts:
        for name in [*part["names"], part["id"]]:
            wanted = [_bare(w) for w in plain(name.casefold().replace("_", " "))]
            if wanted and any(all(a & b for a, b in zip(wanted, said[i:])) for i in range(len(said) - len(wanted) + 1)):
                found.append((len(wanted), part["id"], name))
                break
    return [(id, name) for _, id, name in sorted(found, key=lambda f: -f[0])[:MOST_MODELS]]


def under_mouse(state: Optional[dict]) -> str:
    """The part of the scene under his mouse, with the name that the stage shows him."""
    part = state and state.get("pointing")
    if not part:
        return ""
    line = next((f for f in state.get("facts", ()) if f.startswith(f"{part} · ")), "")
    return f"{part} \"{line.split(' · ')[1]}\"" if line else str(part)


__all__ = ["DOES", "LIMIT_S", "change", "saved", "told", "under_mouse"]

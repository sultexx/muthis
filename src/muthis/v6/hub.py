"""The one door out of the core. Whatever carries an old turn number is dropped here."""

from __future__ import annotations

import logging
from typing import Any, Optional, Protocol

from . import contract
from .contract import Bad, Message, scene_values

logger = logging.getLogger("muthis.v6.hub")


class Sink(Protocol):
    """The overlay in this process, or one connected stage."""

    def deliver(self, t: str, turn: int, fields: dict) -> None: ...


class Hub:
    def __init__(self) -> None:
        self.live = 0
        self._sinks: list[Sink] = []
        self._reserve: Optional[Sink] = None    # the built-in overlay: it draws only while no stage is connected
        self._stages = 0
        self._now: dict[str, Any] = {}          # what the live turn has shown so far, for `sync`
        self.scenes: list[dict] = []            # from the stage's hello
        self.scene: str = ""                    # the open scene
        self.scene_state: Optional[dict] = None  # the last scene.state
        self.voice = 1.0                        # the speed of the voice he chose; the pen is the stage's own
        self.health: dict[str, dict] = {}       # the last real check of every service
        self._reset()

    def _reset(self) -> None:
        self._now = {"state": None, "heard": None, "say": [], "mark": {}, "tool": {}}

    def add(self, sink: Sink, *, stage: bool = False, reserve: bool = False) -> None:
        if reserve:
            self._reserve = sink
            return
        self._sinks.append(sink)
        self._stages += stage
        if stage and self._stages == 1 and self._reserve:
            self._reserve.deliver("turn.cancel", self.live, {})     # two drawings of one answer are one too many

    def remove(self, sink: Sink, *, stage: bool = False) -> None:
        if sink not in self._sinks:
            return
        self._sinks.remove(sink)
        self._stages -= stage
        if stage and not self._stages and self._reserve:
            for t, fields in [("state", {"value": "idle"}), *self.full_state()]:
                self._reserve.deliver(t, self.live, fields)

    # ── core to stage ──

    def begin(self, turn: int, *, cancelled: bool) -> None:
        """A new press of F9. From here on the old number is dead."""
        if cancelled:
            self.send(self.live, "turn.cancel")
        self.live = turn
        self._reset()
        self.send(turn, "turn.start")

    def send(self, turn: int, t: str, **fields: Any) -> bool:
        """False when the turn is over or the message is not valid; then nothing went out."""
        if turn != self.live:
            return False
        try:
            clean, dropped = contract.check(contract.CORE_TO_STAGE, t, fields)
        except Bad as problem:
            logger.warning("[hub] not sent: %s", problem)
            return False
        if dropped:
            logger.info("[hub] %s dropped %d field(s)", t, len(dropped))
        self._remember(t, clean)
        for sink in [*self._sinks, *([self._reserve] if self._reserve and not self._stages else [])]:
            try:
                sink.deliver(t, turn, clean)
            except Exception:  # noqa: BLE001 - one broken stage must not cost the turn
                logger.exception("[hub] a sink failed on %s", t)
        return True

    def _remember(self, t: str, fields: dict) -> None:
        if t == "state":
            self._now[t] = {"value": fields["value"]}
        elif t == "heard":
            self._now[t] = fields
        elif t == "health":
            self.health[fields["service"]] = fields
        elif t == "say":
            self._now["say"].append(fields)
        elif t in ("mark", "tool"):
            self._now[t][fields["id"]] = fields
        elif t == "mark.clear":
            for i in list(self._now["mark"]) if fields.get("all") else fields.get("ids", []):
                self._now["mark"].pop(i, None)

    def full_state(self) -> list[tuple[str, dict]]:
        """Everything a stage needs after a gap, in order."""
        now = self._now
        out: list[tuple[str, dict]] = [("turn.start", {})]
        out += [(t, now[t]) for t in ("state", "heard") if now[t]]
        out += [("say", s) for s in now["say"][-20:]]
        out += [("mark", m) for m in now["mark"].values()] + [("tool", m) for m in now["tool"].values()]
        if self.scene:
            out.append(("scene.open", {"scene": self.scene, "set": (self.scene_state or {}).get("state", {})}))
        return out + [("health", row) for row in self.health.values()]

    # ── scenes ──

    @property
    def stage_ready(self) -> bool:
        return bool(self.scenes)

    def change_scene(self, turn: int, op: str, scene: str, values: Optional[dict]) -> list[str]:
        """A change the model wrote. Returns what was refused, which goes back to the model as data."""
        if turn != self.live or not self.stage_ready:
            return []
        if op in ("undo", "redo", "close"):
            if not self.scene:
                return [op]
            self.send(turn, "scene.close" if op == "close" else op)
            if op == "close":
                self.scene, self.scene_state = "", None
            return []
        if op == "open":
            if scene not in {s["name"] for s in self.scenes}:
                return [f"scene {scene}"]
            clean, dropped = scene_values(values or {})
            self.scene, self.scene_state = scene, None
            self.send(turn, "scene.open", scene=scene, set=clean)
            return dropped
        if not self.scene:
            return ["no open scene"]
        keys = (self.scene_state or {}).get("keys")
        clean, dropped = scene_values(values or {}, set(keys) if keys else None)
        if clean:
            self.send(turn, "scene.set", scene=self.scene, set=clean)
        return dropped

    # ── stage to core ──

    def receive(self, message: Message) -> bool:
        """False when nothing was taken. The open scene belongs to the session, so what the stage says about it counts
        whatever turn it carries. Anything else from an old turn is dropped."""
        t, fields = message.t, message.fields
        if t == "hello":
            self.scenes = fields["scenes"]
            return True
        if t == "setting":
            self.voice = fields["value"]
            return True
        if t == "pace":
            return True
        if message.turn != self.live and not (t.startswith("scene.") and fields["scene"] == self.scene):
            return False
        if t == "scene.state":
            self.scene, self.scene_state = fields["scene"], fields
        elif t == "scene.set" and self.scene_state and fields["scene"] == self.scene:
            self.scene_state = {**self.scene_state, "state": {**self.scene_state["state"], **fields["set"]}}
        elif t == "scene.close" and fields["scene"] == self.scene:
            self.scene, self.scene_state = "", None
        elif t == "error":
            logger.warning("[stage] %s: %s", fields["about"], fields["message"])
        return True

    def stage_gone(self) -> None:
        self.scenes, self.scene, self.scene_state = [], "", None


__all__ = ["Hub", "Sink"]

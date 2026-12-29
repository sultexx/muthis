"""Short memory: the last eight turns as text. No pictures and no tool output."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

TURNS = 8
CUT = "[cut]"


@dataclass(frozen=True)
class Exchange:
    asked: str
    answered: str
    cut: bool = False


class Memory:
    def __init__(self, turns: int = TURNS) -> None:
        self._turns: deque[Exchange] = deque(maxlen=turns)

    def add(self, asked: str, answered: str, *, cut: bool = False) -> None:
        if asked.strip():
            self._turns.append(Exchange(asked.strip(), answered.strip(), cut))

    def messages(self) -> list[tuple[str, str]]:
        """(role, text) pairs. A cut answer keeps only the words that were heard, then [cut]."""
        out: list[tuple[str, str]] = []
        for turn in self._turns:
            answer = f"{turn.answered} {CUT}".strip() if turn.cut else turn.answered
            out += [("user", turn.asked), ("assistant", answer or CUT)]
        return out

    def __len__(self) -> int:
        return len(self._turns)

    def last(self) -> Exchange | None:
        return self._turns[-1] if self._turns else None


__all__ = ["CUT", "Exchange", "Memory", "TURNS"]

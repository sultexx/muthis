"""One line of times for every turn, counted from the release of F9."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

from . import flight

# An opening like these is heard, but it is not an answer yet.
OPENINGS = {"ابشر", "لحظه", "ثواني", "ثانيه", "طيب", "تمام", "حاضر", "سم", "اوكي", "اوكيه", "خلني", "اشوف", "شوف", "يلا",
            "هلا", "ايه", "ايوه", "اي", "نعم", "اكيد", "ولا", "يهمك", "عيوني", "من", "دقيقه", "وحده", "طال", "عمرك"}
ORDER = ("transcript", "first_token", "first_clause", "first_word", "useful_word", "first_mark", "first_drawing", "end")


def useful_word_index(text: str) -> int:
    """Index of the first word that is not an opening; len(words) when there is none."""
    words = text.split()
    for i, word in enumerate(words):
        bare = re.sub(r"[^\w]", "", word.translate(str.maketrans("أإآةى", "اااهي")))
        if bare and bare not in OPENINGS:
            return i
    return len(words)


@dataclass
class Timeline:
    turn: int
    clock: Callable[[], float] = time.monotonic
    released: Optional[float] = None
    at: dict[str, float] = field(default_factory=dict)
    cost_usd: float = 0.0
    model_calls: int = 0
    tools: list[str] = field(default_factory=list)
    cut: bool = False

    def release(self) -> None:
        self.released = self.clock()

    def mark(self, name: str, when: Optional[float] = None) -> None:
        """The first time counts."""
        if name not in self.at:
            self.at[name] = self.clock() if when is None else when
            if self.released is not None:
                flight.note("step", self.turn, name=name, ms=(self.at[name] - self.released) * 1000)

    def after_release(self, name: str) -> Optional[float]:
        if self.released is None or name not in self.at:
            return None
        return self.at[name] - self.released

    def line(self) -> str:
        parts = [f"{name} {value:.2f}" for name in ORDER if (value := self.after_release(name)) is not None]
        return (f"[turn {self.turn}] " + " | ".join(parts) + f" | calls {self.model_calls}"
                + (f" | tools {','.join(self.tools)}" if self.tools else "") + (" | cut" if self.cut else "")
                + f" | {self.cost_usd:.5f} USD")


__all__ = ["ORDER", "Timeline", "useful_word_index"]

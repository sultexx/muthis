"""What the core needs from any model vendor."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Optional, Protocol, Union


@dataclass(frozen=True)
class Price:
    """USD for one million tokens, and the day it was read from the vendor's own page."""
    fresh: float
    cached: float
    written: float
    out: float
    checked: str
    source: str

    def cost(self, *, fresh: int, cached: int, written: int, out: int) -> float:
        return (fresh * self.fresh + cached * self.cached + written * self.written + out * self.out) / 1e6


@dataclass(frozen=True)
class Setting:
    vendor: str
    model: str
    thinking: str                  # the vendor's own word for it: "none", "low", "disabled"
    price: Price


@dataclass(frozen=True)
class TextDelta:
    text: str


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    args: dict


@dataclass(frozen=True)
class Finished:
    """The end of one model call. `served` is the model id the provider itself reported."""
    cost_usd: float
    served: str = ""
    fresh: int = 0
    cached: int = 0
    written: int = 0
    out: int = 0
    stop: str = ""


Event = Union[TextDelta, ToolCall, Finished]


@dataclass(frozen=True)
class ToolResult:
    """`status` is one word. `data` is what the tool found. A picture only comes from look()."""
    status: str
    data: str = ""
    image: Optional[bytes] = None
    media: str = "image/jpeg"
    cost_usd: float = 0.0

    @property
    def text(self) -> str:
        return f"{self.status}\n{self.data}" if self.data else self.status


@dataclass(frozen=True)
class Context:
    """What can be sent before he has finished talking."""
    text: str
    image: Optional[bytes] = None
    media: str = "image/jpeg"


class BrainTurn(Protocol):
    """One turn. `prepare` may be called again when the screen changes; the last one counts.
    With `early=False` the context is only kept, and travels with the question."""

    def prepare(self, context: Context, *, early: bool = True) -> None: ...
    def ask(self, words: str) -> AsyncIterator[Event]: ...
    def answer_tools(self, results: list[tuple[ToolCall, ToolResult]]) -> AsyncIterator[Event]: ...
    async def close(self) -> None: ...
    extra_cost: float


class Brain(Protocol):
    setting: Setting

    def begin(self, history: list[tuple[str, str]]) -> BrainTurn: ...
    async def warm(self) -> None: ...
    async def aclose(self) -> None: ...


class ModelFailed(RuntimeError):
    """The provider refused or broke. The message is a short reason without private data."""


__all__ = ["Any", "Brain", "BrainTurn", "Context", "Event", "Finished", "ModelFailed", "Price", "Setting", "TextDelta",
           "ToolCall", "ToolResult", "field"]

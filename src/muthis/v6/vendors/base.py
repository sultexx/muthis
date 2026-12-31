"""What the core needs from any model vendor."""

from __future__ import annotations

import math
from dataclasses import dataclass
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


@dataclass(frozen=True)
class Progress:
    """The model is working on something that cannot be shown yet, such as the code of a tool call."""


Event = Union[TextDelta, ToolCall, Finished, Progress]


@dataclass(frozen=True)
class ToolResult:
    """`status` is one word. `data` is what the tool found. A picture only comes from look()."""
    status: str
    data: str = ""
    image: Optional[bytes] = None
    media: str = "image/jpeg"

    @property
    def text(self) -> str:
        return f"{self.status}\n{self.data}" if self.data else self.status


@dataclass(frozen=True)
class Context:
    """What can be sent before he has finished talking."""
    text: str
    image: Optional[bytes] = None
    media: str = "image/jpeg"


class Meter:
    """The part of a turn's bill that no `Finished` reports: preparations, and requests that were cut.

    A provider bills a cut request and never says how much. It is estimated, rather too high than too low:
    all input at the full price, and every character that arrived."""

    def __init__(self, price: Price, picture_tokens: int) -> None:
        self._price, self._picture = price, picture_tokens
        self._known = 0.0
        self._waiting = [0.0, 0.0]            # tokens in and out of the request that is still running

    def asked(self, *request: Any) -> None:
        """A request went out. One that was still running is counted as cut."""
        self._known, self._waiting = self.unreported, [self._weigh(list(request)), 0.0]

    def _weigh(self, part: Any) -> float:
        if isinstance(part, str):
            return tokens(part)
        if isinstance(part, dict):
            if part.get("type") in ("input_image", "image"):
                return self._picture
            return sum(self._weigh(v) for k, v in part.items() if k not in ("encrypted_content", "signature"))
        return sum(map(self._weigh, part)) if isinstance(part, list) else 0.0

    def heard(self, text: str) -> None:
        self._waiting[1] += tokens(text)

    def reported(self) -> None:
        """The provider said what it cost."""
        self._waiting = [0.0, 0.0]

    def prepared(self, cost_usd: float) -> None:
        self._known += cost_usd

    @property
    def unreported(self) -> float:
        fresh, out = (math.ceil(n) for n in self._waiting)
        return self._known + self._price.cost(fresh=fresh, cached=0, written=0, out=out)


def tokens(text: str) -> float:
    """A rough count, on the high side: four Latin characters or two Arabic ones for a token."""
    plain = sum(c.isascii() for c in text)
    return plain / 4 + (len(text) - plain) / 2


class BrainTurn(Protocol):
    """One turn. `prepare` may be called again when the screen changes; the last one counts.
    With `early=False` the context is only kept, and travels with the question. Once the question
    was asked it does nothing: the answer has the connection for itself.
    `final=True` takes the tools away, so that the model has to answer.
    `extra_cost` is what no `Finished` reported, at any moment."""

    def prepare(self, context: Context, *, early: bool = True) -> None: ...
    def ask(self, words: str) -> AsyncIterator[Event]: ...
    def answer_tools(self, results: list[tuple[ToolCall, ToolResult]], *, final: bool = False) -> AsyncIterator[Event]: ...
    async def close(self) -> None: ...
    @property
    def extra_cost(self) -> float: ...


class Brain(Protocol):
    setting: Setting

    def begin(self, history: list[tuple[str, str]], tools: list[dict] = ...) -> BrainTurn: ...
    async def warm(self) -> None: ...
    async def aclose(self) -> None: ...


class ModelFailed(RuntimeError):
    """The provider refused or broke. The message is a short reason without private data."""


class NoMoney(ModelFailed):
    """The account is empty. Asking again changes nothing until it is filled."""


NO_MONEY = ("credit_balance_exhausted", "insufficient_quota", "billing_hard_limit_reached")          # the first one was seen on 31 December 2026


__all__ = ["Brain", "BrainTurn", "Context", "Event", "Finished", "Meter", "ModelFailed", "NO_MONEY", "NoMoney", "Price", "Progress", "Setting",
           "TextDelta", "ToolCall", "ToolResult", "tokens"]

"""OpenAI. One Responses socket per turn; the picture is sent while he is still talking.

`generate: false` prepares the request without an answer, so after the release only his words
travel. Measured 27 Dec 2026 on a generated screen, median to the first token: gpt-6-luna 0.71 s
plain and 0.54 s prepared, gpt-6.1-terra 1.52 s and 1.06 s (effort none, n=5).
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
from typing import Any, AsyncIterator, Optional

from ..prompt import SYSTEM, TOOLS
from .base import Context, Event, Finished, ModelFailed, Price, Setting, TextDelta, ToolCall, ToolResult

logger = logging.getLogger("muthis.v6.openai")

_PAGE = "https://developers.openai.com/api/docs/pricing"
LUNA = Price(0.10, 0.01, 0.125, 0.50, "2026-12-27", _PAGE)
TERRA = Price(1.00, 0.05, 1.25, 5.00, "2026-12-27", _PAGE)
SETTINGS = {f"{model}/{effort}": Setting("openai", model, effort, price)
            for model, price in (("gpt-6-luna", LUNA), ("gpt-6.1-terra", TERRA)) for effort in ("none", "low")}

MAX_OUTPUT = 2000
EVENT_LIMIT_S = 30.0
PREPARE_GRACE_S = 0.35            # how long a release waits for a preparation that is still running


def tool_list() -> list[dict]:
    return [{"type": "function", "name": t["name"], "description": t["description"], "parameters": t["schema"],
             "strict": False} for t in TOOLS]


def _picture(image: bytes, media: str) -> dict:
    return {"type": "input_image", "detail": "original",
            "image_url": f"data:{media};base64,{base64.b64encode(image).decode()}"}


def _context(context: Context) -> dict:
    content: list[dict] = [_picture(context.image, context.media)] if context.image else []
    return {"role": "user", "content": [*content, {"type": "input_text", "text": context.text}]}


class OpenAIBrain:
    def __init__(self, setting: Setting, key: str, *, client: Any = None) -> None:
        self.setting = setting
        if client is None:
            import openai
            client = openai.AsyncOpenAI(api_key=key, max_retries=1, timeout=EVENT_LIMIT_S)
        self.client = client
        self._spare: Optional[asyncio.Task] = None

    def base(self) -> dict:
        return {"model": self.setting.model, "instructions": SYSTEM, "tools": tool_list(), "store": False,
                "reasoning": {"effort": self.setting.thinking}, "max_output_tokens": MAX_OUTPUT}

    async def _connect(self):
        manager = self.client.responses.connect(max_retries=0)
        return manager, await manager.__aenter__()

    async def warm(self) -> None:
        """Keep one open connection waiting for the next press."""
        if self._spare is None:
            self._spare = asyncio.ensure_future(self._connect())
            self._spare.add_done_callback(lambda task: task.cancelled() or task.exception())

    def take(self) -> asyncio.Task:
        spare, self._spare = self._spare, None
        if spare is not None and spare.done() and (spare.cancelled() or spare.exception() or not _open(spare.result()[1])):
            spare = None
        return spare or asyncio.ensure_future(self._connect())

    def begin(self, history: list[tuple[str, str]]) -> "OpenAITurn":
        return OpenAITurn(self, history)

    async def aclose(self) -> None:
        if self._spare is not None:
            await _hang_up(self._spare)
        await self.client.close()


def _open(socket: Any) -> bool:
    """False when the provider closed the waiting connection."""
    state = getattr(getattr(socket, "_connection", None), "state", None)
    return state is None or getattr(state, "name", "OPEN") == "OPEN"


async def _hang_up(connecting: asyncio.Task) -> None:
    connecting.cancel() if not connecting.done() else None
    try:
        manager, _ = await connecting
        await manager.__aexit__(None, None, None)
    except (Exception, asyncio.CancelledError):  # noqa: BLE001 - closing must always end
        pass


class OpenAITurn:
    def __init__(self, brain: OpenAIBrain, history: list[tuple[str, str]]) -> None:
        self._brain = brain
        self._line = brain.take()
        self._items: list[dict] = [
            {"role": role, "content": [{"type": "input_text" if role == "user" else "output_text", "text": text}]}
            for role, text in history]
        self._context: Optional[Context] = None
        self._preparing: Optional[asyncio.Task] = None
        self._stale = False                # a newer picture was kept but not sent
        self._last_id = ""                 # what the next request on this socket continues from
        self._full: list[dict] = []         # the whole request, for the plain way
        self._live = True                  # False after the socket broke: use plain requests
        self.extra_cost = 0.0
        self.prepared = False

    # ── before the release ──

    def prepare(self, context: Context, *, early: bool = True) -> None:
        self._context, self._stale = context, not early
        if early:
            self._preparing = asyncio.ensure_future(self._prepare(context, self._preparing))

    async def _prepare(self, context: Context, previous: Optional[asyncio.Task]) -> str:
        """Returns the id to continue from, or "" when this did not work."""
        if previous is not None:
            await asyncio.wait({previous})
        try:
            _, socket = await asyncio.shield(self._line)
            await socket.response.create(**self._brain.base(), input=[*self._items, _context(context)], generate=False)
            while True:
                event = await asyncio.wait_for(socket.recv(), EVENT_LIMIT_S)
                if event.type == "response.completed":
                    # Bills nothing visible today: usage is empty for a preparation.
                    self.extra_cost += self._usage(event.response).cost_usd
                    return event.response.id
                if event.type in ("error", "response.failed", "response.incomplete"):
                    raise ModelFailed(event.type)
        except asyncio.CancelledError:
            raise
        except Exception as error:  # noqa: BLE001
            logger.warning("[openai] preparation failed (%s)", type(error).__name__)
            return ""

    # ── after the release ──

    async def ask(self, words: str) -> AsyncIterator[Event]:
        said = {"role": "user", "content": [{"type": "input_text", "text": words}]}
        before = [*self._items, *([_context(self._context)] if self._context else [])]
        self._full = [*before, said]
        ready = ""
        if self._preparing is not None:
            done, _ = await asyncio.wait({self._preparing}, timeout=PREPARE_GRACE_S)
            ready = self._preparing.result() if done and not self._preparing.cancelled() and not self._stale else ""
            if not done:
                # The socket answers in order, so a half-finished preparation would block the question.
                self._preparing.cancel()
                self._live = False
        self.prepared = bool(ready)
        self._last_id = ready
        async for event in self._run([said] if ready else self._full):
            yield event

    async def answer_tools(self, results: list[tuple[ToolCall, ToolResult]]) -> AsyncIterator[Event]:
        items = []
        for call, result in results:
            output: Any = result.text
            if result.image:
                output = [{"type": "input_text", "text": result.text}, _picture(result.image, result.media)]
            items.append({"type": "function_call_output", "call_id": call.id, "output": output})
        self._full += items
        async for event in self._run(items if self._last_id else self._full):
            yield event

    async def _run(self, items: list[dict]) -> AsyncIterator[Event]:
        if self._live:
            said_something = False
            try:
                _, socket = await asyncio.wait_for(asyncio.shield(self._line), 6.0)
                more = {"previous_response_id": self._last_id} if self._last_id else {}
                await socket.response.create(**self._brain.base(), input=items, **more)
                async for event in self._read(self._from_socket(socket)):
                    said_something = said_something or not isinstance(event, Finished)
                    yield event
                return
            except asyncio.CancelledError:
                raise
            except Exception as error:  # noqa: BLE001
                self._live, self._last_id = False, ""
                if said_something:
                    raise ModelFailed(type(error).__name__) from None
                logger.warning("[openai] socket lost (%s), sending a plain request", type(error).__name__)
        try:
            stream = await self._brain.client.responses.create(**self._brain.base(), input=self._full, stream=True,
                                                               include=["reasoning.encrypted_content"])
            async with stream:
                async for event in self._read(stream):
                    yield event
        except asyncio.CancelledError:
            raise
        except ModelFailed:
            raise
        except Exception as error:  # noqa: BLE001
            raise ModelFailed(f"{type(error).__name__} {getattr(error, 'status_code', '')}".strip()) from None

    @staticmethod
    async def _from_socket(socket) -> AsyncIterator[Any]:
        while True:
            yield await asyncio.wait_for(socket.recv(), EVENT_LIMIT_S)

    async def _read(self, events) -> AsyncIterator[Event]:
        async for event in events:
            kind = event.type
            if kind == "response.output_text.delta":
                yield TextDelta(event.delta)
            elif kind == "response.output_item.done" and event.item.type == "function_call":
                try:
                    args = json.loads(event.item.arguments or "{}")
                except ValueError:
                    args = {}
                yield ToolCall(event.item.call_id, event.item.name, args if isinstance(args, dict) else {})
            elif kind in ("response.completed", "response.incomplete"):
                self._last_id = event.response.id if self._live else ""
                self._full += [_echo(item) for item in event.response.output]
                yield self._usage(event.response)
                return
            elif kind in ("error", "response.failed"):
                raise ModelFailed(kind)

    def _usage(self, response: Any) -> Finished:
        usage = getattr(response, "usage", None)
        if usage is None:
            return Finished(0.0, response.model or "")
        details = usage.input_tokens_details
        cached = getattr(details, "cached_tokens", 0) or 0
        written = getattr(details, "cache_write_tokens", 0) or 0
        fresh = max(0, usage.input_tokens - cached - written)
        return Finished(self._brain.setting.price.cost(fresh=fresh, cached=cached, written=written,
                                                       out=usage.output_tokens),
                        response.model or "", fresh, cached, written, usage.output_tokens, response.status or "")

    async def close(self) -> None:
        """Drops the connection, which stops the model at the provider."""
        if self._preparing is not None and not self._preparing.done():
            self._preparing.cancel()
        await _hang_up(self._line)


def _echo(item: Any) -> dict:
    """An output item as the input of a later plain request."""
    data = item.to_dict() if hasattr(item, "to_dict") else dict(item)
    return {k: v for k, v in data.items() if v is not None and k != "status"}


__all__ = ["OpenAIBrain", "OpenAITurn", "SETTINGS", "tool_list"]

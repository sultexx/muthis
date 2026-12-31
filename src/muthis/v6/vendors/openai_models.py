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
import re
from typing import Any, AsyncIterator, Optional

from .. import flight
from ..moves import plain
from ..net import SOON, tls
from ..prompt import SYSTEM, TOOLS
from .base import NO_MONEY, Context, Event, Finished, Meter, ModelFailed, NoMoney, Price, Progress, Setting, TextDelta, ToolCall, ToolResult

logger = logging.getLogger("muthis.v6.openai")

_PAGE = "https://developers.openai.com/api/docs/pricing"
LUNA = Price(0.10, 0.01, 0.125, 0.50, "2026-12-29", _PAGE)
TERRA = Price(1.00, 0.05, 1.25, 5.00, "2026-12-29", _PAGE)
SETTINGS = {f"{model}/{effort}": Setting("openai", model, effort, price)
            for model, price in (("gpt-6-luna", LUNA), ("gpt-6.1-terra", TERRA)) for effort in ("none", "low")}

MAX_OUTPUT = 2000
EVENT_LIMIT_S = 10.0              # between two events of an answer that has begun
SOCKET_LIMIT_S = 3.5              # a socket that says nothing for so long is left for a plain request
PREPARE_GRACE_S = 0.35            # how long a release waits for a preparation that is still running
PICTURE_TOKENS = 1500             # for the estimate of a cut request only


def tool_list(tools: list[dict]) -> list[dict]:
    return [{"type": "function", "name": t["name"], "description": t["description"], "parameters": t["schema"],
             "strict": False} for t in tools]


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
            client = openai.AsyncOpenAI(api_key=key, max_retries=1, timeout=EVENT_LIMIT_S, http_client=openai.DefaultAsyncHttpxClient(verify=tls()))
        self.client = client
        self._spare: Optional[asyncio.Task] = None

    def base(self, tools: list[dict] = TOOLS) -> dict:
        return {"model": self.setting.model, "instructions": SYSTEM, "tools": tool_list(tools), "store": False,
                "reasoning": {"effort": self.setting.thinking}, "max_output_tokens": MAX_OUTPUT,
                "include": ["reasoning.encrypted_content"]}

    async def _connect(self):
        manager = self.client.responses.connect(max_retries=0, websocket_connection_options={"ssl": tls(), **SOON})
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

    def begin(self, history: list[tuple[str, str]], tools: list[dict] = TOOLS) -> "OpenAITurn":
        return OpenAITurn(self, history, tools)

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
    def __init__(self, brain: OpenAIBrain, history: list[tuple[str, str]], tools: list[dict]) -> None:
        self._brain, self._tools = brain, tools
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
        self._asked = False
        self._meter = Meter(brain.setting.price, PICTURE_TOKENS)
        self.prepared = False

    @property
    def extra_cost(self) -> float:
        return self._meter.unreported

    # ── before the release ──

    def prepare(self, context: Context, *, early: bool = True) -> None:
        if self._asked:
            return                         # a second reader on the socket would take events of the answer
        self._context, self._stale = context, not early
        if early:
            self._preparing = asyncio.ensure_future(self._prepare(context, self._preparing))

    async def _prepare(self, context: Context, previous: Optional[asyncio.Task]) -> str:
        """Returns the id to continue from, or "" when this did not work."""
        if previous is not None:
            await asyncio.wait({previous})
        clock = asyncio.get_running_loop().time
        started = clock()
        try:
            _, socket = await asyncio.shield(self._line)
            await socket.response.create(**self._brain.base(self._tools), input=[*self._items, _context(context)], generate=False)
            while True:
                event = await asyncio.wait_for(socket.recv(), EVENT_LIMIT_S)
                if event.type == "response.completed":
                    usage = self._usage(event.response)
                    self._meter.prepared(usage.cost_usd)
                    logger.info("[openai] picture prepared in %d ms; tokens fresh %d cached %d written %d",
                                (clock() - started) * 1000, usage.fresh, usage.cached, usage.written)
                    flight.note("prepared", ok=True, ms=(clock() - started) * 1000, fresh=usage.fresh, cached=usage.cached, written=usage.written)
                    return event.response.id
                if event.type in ("error", "response.failed", "response.incomplete"):
                    raise ModelFailed(event.type)
        except asyncio.CancelledError:
            raise
        except Exception as error:  # noqa: BLE001
            logger.warning("[openai] preparation failed (%s)", type(error).__name__)
            flight.note("prepared", ok=False, ms=(clock() - started) * 1000)
            return ""

    # ── after the release ──

    async def ask(self, words: str) -> AsyncIterator[Event]:
        self._asked = True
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

    async def answer_tools(self, results: list[tuple[ToolCall, ToolResult]], *,
                           final: bool = False) -> AsyncIterator[Event]:
        items = []
        for call, result in results:
            output: Any = result.text
            if result.image:
                output = [{"type": "input_text", "text": result.text}, _picture(result.image, result.media)]
            items.append({"type": "function_call_output", "call_id": call.id, "output": output})
        self._full += items
        async for event in self._run(items if self._last_id else self._full, final=final):
            yield event

    async def _run(self, items: list[dict], *, final: bool = False) -> AsyncIterator[Event]:
        base = {**self._brain.base(self._tools), **({"tool_choice": "none"} if final else {})}
        if self._live:
            said_something = False
            try:
                clock = asyncio.get_running_loop().time
                by = clock() + SOCKET_LIMIT_S
                _, socket = await asyncio.wait_for(asyncio.shield(self._line), SOCKET_LIMIT_S)
                more = {"previous_response_id": self._last_id} if self._last_id else {}
                self._meter.asked(SYSTEM, tool_list(self._tools), self._full)
                await socket.response.create(**base, input=items, **more)
                async for event in self._read(self._from_socket(socket, max(0.5, by - clock()))):
                    said_something = said_something or not isinstance(event, Finished)
                    yield event
                return
            except asyncio.CancelledError:
                raise
            except NoMoney:
                raise
            except Exception as error:  # noqa: BLE001
                self._live, self._last_id = False, ""
                if said_something:
                    raise ModelFailed(type(error).__name__) from None
                logger.warning("[openai] socket lost (%s), sending a plain request", type(error).__name__)
        try:
            self._meter.asked(SYSTEM, tool_list(self._tools), self._full)
            stream = await self._brain.client.responses.create(**base, input=self._full, stream=True)
            async with stream:
                async for event in self._read(stream):
                    yield event
        except asyncio.CancelledError:
            raise
        except ModelFailed:
            raise
        except Exception as error:  # noqa: BLE001
            if getattr(error, "status_code", None):
                self._meter.reported()               # refused, so nothing was charged
            if getattr(error, "code", None) in NO_MONEY:
                raise NoMoney(error.code) from None
            raise ModelFailed(f"{type(error).__name__} {getattr(error, 'status_code', '')}".strip()) from None

    @staticmethod
    async def _from_socket(socket, first_s: float) -> AsyncIterator[Any]:
        limit = first_s
        while True:
            yield await asyncio.wait_for(socket.recv(), limit)
            limit = EVENT_LIMIT_S

    async def _read(self, events) -> AsyncIterator[Event]:
        clock = asyncio.get_running_loop().time
        started, created, first = clock(), 0.0, 0.0
        said, again = "", None             # the text so far, and a later message until it is complete
        async for event in events:
            kind = event.type
            created = created or clock() - started
            if kind.endswith(".delta"):
                first = first or clock() - started
            if kind == "response.output_text.delta":
                self._meter.heard(event.delta)
                if again is None:
                    said += event.delta
                    yield TextDelta(event.delta)
                else:
                    again += event.delta
                    yield Progress()
            elif kind == "response.output_item.added" and event.item.type == "message" and said.strip():
                again = ""
            elif kind == "response.output_item.done" and event.item.type == "message":
                new = _new_in(again or "", said)
                if new:
                    said += new
                    yield TextDelta("\n" + new)
                again = None
            elif kind == "response.function_call_arguments.delta":
                self._meter.heard(event.delta)
                yield Progress()
            elif kind == "response.output_item.done" and event.item.type == "function_call":
                try:
                    args = json.loads(event.item.arguments or "{}")
                except ValueError:
                    args = {}
                yield ToolCall(event.item.call_id, event.item.name, args if isinstance(args, dict) else {})
            elif kind in ("response.completed", "response.incomplete"):
                self._last_id = event.response.id if self._live else ""
                self._full += [_echo(item) for item in event.response.output]
                self._meter.reported()
                usage = self._usage(event.response)
                logger.info("[openai] %s prepared=%s, first event %d ms, first output %d ms, all %d ms; tokens fresh %d "
                            "cached %d written %d out %d", usage.served, self.prepared, created * 1000, first * 1000,
                            (clock() - started) * 1000, usage.fresh, usage.cached, usage.written, usage.out)
                yield usage
                return
            elif kind in ("error", "response.failed"):
                self._meter.reported()
                raise (NoMoney if _reason(event) in NO_MONEY else ModelFailed)(f"{kind} {_reason(event)}".strip())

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


_MARK = re.compile(r"\[\[.*?\]\]")


AN_ANSWER = 9                        # words: the first message said something, it did not only announce


def _new_in(later: str, first: str) -> str:
    """The model may send its answer as `commentary` and then once more as `final_answer`. The voice is still busy with
    the first when the second is complete, so waiting for it costs no time. Of a repeated answer only a mark is new."""
    new, old = ({re.sub(r"^[وف](?=\w{3})", "", word) for word in plain(_MARK.sub(" ", text))} for text in (later, first))
    if len(new & old) < (0.4 if len(old) >= AN_ANSWER else 0.6) * len(new):
        return later
    return " ".join(_MARK.findall(later)) if "[[" not in first else ""


def _reason(event: Any) -> str:
    """The provider's short code for an error, never its message."""
    error = getattr(getattr(event, "response", None), "error", None) or getattr(event, "error", None) or event
    return str(getattr(error, "code", "") or "")[:60]


def _echo(item: Any) -> dict:
    """An output item as the input of a later plain request."""
    data = item.to_dict() if hasattr(item, "to_dict") else dict(item)
    return {k: v for k, v in data.items() if v is not None and k != "status"}


__all__ = ["OpenAIBrain", "OpenAITurn", "SETTINGS", "tool_list"]

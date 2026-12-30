"""Anthropic. One client stays alive; the picture is written to the prompt cache while he is still talking.

The SDK builds its own HTTP client: 2.x refuses an `httpx` one with a TypeError.
NOT RUN LIVE YET: the key in `.env` was refused (401) on 27 Dec 2026.
"""

from __future__ import annotations

import asyncio
import base64
import logging
from typing import Any, AsyncIterator, Optional

from ..prompt import SYSTEM, TOOLS
from .base import Context, Event, Finished, Meter, ModelFailed, Price, Progress, Setting, TextDelta, ToolCall, ToolResult

logger = logging.getLogger("muthis.v6.anthropic")

_DOCS = "https://platform.claude.com/docs/en/models"
HAIKU = Price(0.10, 0.01, 0.125, 0.50, "2026-12-27", f"{_DOCS}/haiku-5-5/overview")
SONNET = Price(2.00, 0.10, 2.50, 10.00, "2026-12-27", f"{_DOCS}/sonnet-5-6/overview")
SETTINGS = {
    "claude-haiku-5-5/disabled": Setting("anthropic", "claude-haiku-5-5", "disabled", HAIKU),
    "claude-sonnet-5-6/low": Setting("anthropic", "claude-sonnet-5-6", "low", SONNET),   # always thinks a little
}

MAX_OUTPUT = 2000
TIMEOUT_S = 10.0
PREPARE_GRACE_S = 0.35
PICTURE_TOKENS = 1500            # for the estimate of a cut request only
_CACHE = {"type": "ephemeral"}


def tool_list(tools: list[dict]) -> list[dict]:
    return [{"name": t["name"], "description": t["description"], "input_schema": t["schema"]} for t in tools]


def _picture(image: bytes, media: str) -> dict:
    return {"type": "image", "source": {"type": "base64", "media_type": media,
                                        "data": base64.b64encode(image).decode()}}


class AnthropicBrain:
    def __init__(self, setting: Setting, key: str, *, client: Any = None) -> None:
        self.setting = setting
        if client is None:
            import anthropic
            client = anthropic.AsyncAnthropic(api_key=key, max_retries=1, timeout=TIMEOUT_S)
        self.client = client
        self._warm = False

    def base(self, tools: list[dict] = TOOLS) -> dict:
        mode = {"thinking": {"type": "disabled"}} if self.setting.thinking == "disabled" \
            else {"output_config": {"effort": self.setting.thinking}}
        return {"model": self.setting.model, "tools": tool_list(tools),
                "system": [{"type": "text", "text": SYSTEM, "cache_control": _CACHE}], **mode}

    async def warm(self) -> None:
        """Open the connection and write the instructions to the cache, once, before the first press."""
        if self._warm:
            return
        self._warm = True
        try:
            await self.client.messages.create(**self.base(), max_tokens=0,
                                              messages=[{"role": "user", "content": "."}])
        except Exception as error:  # noqa: BLE001
            logger.warning("[anthropic] warm failed (%s)", type(error).__name__)

    def begin(self, history: list[tuple[str, str]], tools: list[dict] = TOOLS) -> "AnthropicTurn":
        return AnthropicTurn(self, history, tools)

    async def aclose(self) -> None:
        await self.client.close()


class AnthropicTurn:
    def __init__(self, brain: AnthropicBrain, history: list[tuple[str, str]], tools: list[dict]) -> None:
        self._brain, self._tools = brain, tools
        self._messages: list[dict] = [{"role": role, "content": text} for role, text in history]
        self._context: list[dict] = []
        self._preparing: Optional[asyncio.Task] = None
        self._reply: list[dict] = []
        self._asked = False
        self._meter = Meter(brain.setting.price, PICTURE_TOKENS)
        self.prepared = False

    @property
    def extra_cost(self) -> float:
        return self._meter.unreported

    def prepare(self, context: Context, *, early: bool = True) -> None:
        if self._asked:
            return
        self._context = [*([_picture(context.image, context.media)] if context.image else []),
                         {"type": "text", "text": context.text, "cache_control": _CACHE}]
        if self._preparing is not None:
            self._preparing.cancel()
        self._preparing = asyncio.ensure_future(self._prepare(list(self._context))) if early else None

    async def _prepare(self, context: list[dict]) -> bool:
        try:
            reply = await self._brain.client.messages.create(
                **self._brain.base(self._tools), max_tokens=0,
                messages=[*self._messages, {"role": "user", "content": [*context, {"type": "text", "text": "."}]}])
            self._meter.prepared(self._usage(reply.usage, reply.model, "").cost_usd)
            return True
        except asyncio.CancelledError:
            raise
        except Exception as error:  # noqa: BLE001
            logger.warning("[anthropic] preparation failed (%s)", type(error).__name__)
            return False

    async def ask(self, words: str) -> AsyncIterator[Event]:
        self._asked = True
        if self._preparing is not None:
            done, _ = await asyncio.wait({self._preparing}, timeout=PREPARE_GRACE_S)
            self.prepared = bool(done) and not self._preparing.cancelled() and self._preparing.result()
        self._messages.append({"role": "user", "content": [*self._context, {"type": "text", "text": words}]})
        async for event in self._run():
            yield event

    async def answer_tools(self, results: list[tuple[ToolCall, ToolResult]], *,
                           final: bool = False) -> AsyncIterator[Event]:
        self._messages.append({"role": "assistant", "content": self._reply})
        self._messages.append({"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": call.id,
             "content": [{"type": "text", "text": result.text},
                         *([_picture(result.image, result.media)] if result.image else [])]}
            for call, result in results]})
        async for event in self._run(final=final):
            yield event

    async def _run(self, *, final: bool = False) -> AsyncIterator[Event]:
        choice = {"tool_choice": {"type": "none"}} if final else {}
        self._meter.asked(SYSTEM, tool_list(self._tools), self._messages)
        try:
            async with self._brain.client.messages.stream(**self._brain.base(self._tools), **choice, max_tokens=MAX_OUTPUT,
                                                          messages=self._messages) as stream:
                async for event in stream:
                    if event.type == "text":
                        self._meter.heard(event.text)
                        yield TextDelta(event.text)
                    elif event.type == "input_json":
                        self._meter.heard(event.partial_json)
                        yield Progress()
                    elif event.type == "thinking":
                        yield Progress()
                    elif event.type == "content_block_stop" and event.content_block.type == "tool_use":
                        block = event.content_block
                        yield ToolCall(block.id, block.name, block.input if isinstance(block.input, dict) else {})
                whole = await stream.get_final_message()
            # Thinking blocks go back exactly as they came, or the next call is refused.
            self._reply = [block.to_dict() for block in whole.content]
            self._meter.reported()
            yield self._usage(whole.usage, whole.model, whole.stop_reason or "")
        except asyncio.CancelledError:
            raise
        except Exception as error:  # noqa: BLE001
            if getattr(error, "status_code", None):
                self._meter.reported()               # refused, so nothing was charged
            raise ModelFailed(f"{type(error).__name__} {getattr(error, 'status_code', '')}".strip()) from None

    def _usage(self, usage: Any, served: str, stop: str) -> Finished:
        cached, written = usage.cache_read_input_tokens or 0, usage.cache_creation_input_tokens or 0
        return Finished(self._brain.setting.price.cost(fresh=usage.input_tokens, cached=cached, written=written,
                                                       out=usage.output_tokens),
                        served, usage.input_tokens, cached, written, usage.output_tokens, stop)

    async def close(self) -> None:
        """The stream itself is closed by cancelling the task that reads it."""
        if self._preparing is not None and not self._preparing.done():
            self._preparing.cancel()


__all__ = ["AnthropicBrain", "AnthropicTurn", "SETTINGS", "tool_list"]

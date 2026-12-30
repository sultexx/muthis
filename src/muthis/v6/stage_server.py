"""The same messages on ws://127.0.0.1, for a stage in another process.

The port is random and the token works once. After a stage leaves, a new token is made.
"""

from __future__ import annotations

import asyncio
import hmac
import logging
import secrets
import time
from typing import Optional
from urllib.parse import parse_qs, urlsplit

from . import contract
from .contract import Bad
from .hub import Hub

logger = logging.getLogger("muthis.v6.stage")


class _Link:
    """One connected stage: its own counter in each direction."""

    def __init__(self, socket) -> None:
        self._socket, self._sent, self.seen = socket, 0, 0
        self._queue: asyncio.Queue[str] = asyncio.Queue(maxsize=1000)

    def deliver(self, t: str, turn: int, fields: dict) -> None:
        self._sent += 1
        try:
            self._queue.put_nowait(contract.pack(t, turn, self._sent, fields))
        except asyncio.QueueFull:
            pass                      # the stage sees the gap in `seq` and asks for `sync`

    async def pump(self) -> None:
        while True:
            await self._socket.send(await self._queue.get())


class StageServer:
    def __init__(self, hub: Hub) -> None:
        self._hub, self._server, self._link = hub, None, None
        self._token: Optional[str] = None
        self.left_at = 0.0            # when the last stage went away

    async def start(self) -> None:
        from websockets.asyncio.server import serve
        self._token = secrets.token_urlsafe(32)
        self._server = await serve(self._serve, "127.0.0.1", 0, process_request=self._admit,
                                   max_size=contract.MAX_BYTES, compression=None)
        logger.info("[stage] listening on 127.0.0.1:%d", self.port)

    @property
    def port(self) -> int:
        return self._server.sockets[0].getsockname()[1]

    @property
    def url(self) -> str:
        """The address with its token. Hand it to the stage; never log it."""
        return f"ws://127.0.0.1:{self.port}/?token={self._token}"

    @property
    def connected(self) -> bool:
        return self._link is not None

    def fresh_url(self) -> str:
        """A new address for a stage that is started again; the old one may have been used up."""
        if self._link is None:
            self._token = secrets.token_urlsafe(32)
        return self.url

    async def _admit(self, connection, request):
        given = parse_qs(urlsplit(request.path).query).get("token", [""])[0]
        if self._link is not None or not self._token or not hmac.compare_digest(given.encode(), self._token.encode()):
            return connection.respond(403, "forbidden\n")
        self._token = None            # one use
        return None

    async def _serve(self, socket) -> None:
        link = self._link = _Link(socket)
        pump = asyncio.create_task(link.pump())
        self._hub.add(link, stage=True)
        self._sync(link)
        try:
            async for raw in socket:
                self._receive(link, raw)
        except Exception as error:  # noqa: BLE001 - a dropped connection
            logger.info("[stage] connection ended (%s)", type(error).__name__)
        finally:
            pump.cancel()
            self._hub.stage_gone()
            self._hub.remove(link, stage=True)
            self._link, self._token, self.left_at = None, secrets.token_urlsafe(32), time.monotonic()

    def _receive(self, link: _Link, raw) -> None:
        try:
            message = contract.unpack(raw)
        except Bad as problem:
            logger.warning("[stage] refused: %s", problem)
            return
        if message.seq <= link.seen:
            return                    # a repeat
        gap, link.seen = message.seq != link.seen + 1, message.seq
        if gap:
            link.deliver("sync", self._hub.live, {})
        if message.t == "sync":
            self._sync(link)
            return
        self._hub.receive(message)

    def _sync(self, link: _Link) -> None:
        for t, fields in self._hub.full_state():
            link.deliver(t, self._hub.live, fields)

    async def close(self) -> None:
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()


__all__ = ["StageServer"]

"""One set of trusted certificates for every connection. Reading it from Windows took 1.2 to 2 s at a start of this laptop, and each library
reads it again for each connection, on the loop."""

from __future__ import annotations

import platform
import ssl
from functools import lru_cache


# A service has several addresses. asyncio waits for the first one until it gives up, and on a weak network that was 6 s; with this the next one
# is tried beside it after a quarter of a second, as a browser does. (httpx does it by itself.)
SOON = {"happy_eyeballs_delay": 0.25}


@lru_cache(maxsize=1)
def tls() -> ssl.SSLContext:
    return ssl.create_default_context()


def prepare() -> None:
    """What the first connection would stand still for. In a thread, before the first key."""
    tls()
    platform.platform()                  # the OpenAI library asks Windows for its version: 250 to 390 ms, kept by Python afterwards


__all__ = ["SOON", "prepare", "tls"]

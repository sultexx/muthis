"""One set of trusted certificates for every connection. Reading it from Windows took 1.2 to 2 s at a start of this laptop, and each library
reads it again for each connection, on the loop."""

from __future__ import annotations

import platform
import ssl
from functools import lru_cache


@lru_cache(maxsize=1)
def tls() -> ssl.SSLContext:
    return ssl.create_default_context()


def prepare() -> None:
    """What the first connection would stand still for. In a thread, before the first key."""
    tls()
    platform.platform()                  # the OpenAI library asks Windows for its version: 250 to 390 ms, kept by Python afterwards


__all__ = ["prepare", "tls"]

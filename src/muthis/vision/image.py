"""The picture that is sent to the model, and the factors back to physical pixels."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class DownscaledImage:
    """The API-payload COPY of a screenshot plus the factors that map the
    model's returned pixel coordinates back to physical pixels.

    `sent_bytes` is the (possibly downscaled) PNG actually sent to the provider;
    physical pixels stay the single source of truth in screen_capture.py.
    scale_x and scale_y are computed PER-AXIS (sent_height rounds, so for aspect
    ratios that don't divide cleanly they can differ by a hair) — the overlay
    step multiplies x by scale_x and y by scale_y; nothing applies them in this
    phase. None bytes → identity scale (1.0).
    """
    sent_bytes: Optional[bytes]
    sent_width: int
    sent_height: int
    scale_x: float
    scale_y: float


__all__ = ["DownscaledImage"]

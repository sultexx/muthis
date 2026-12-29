# src/muthis/overlay/tool_chip.py
"""One small line that shows which tool really ran, beside the mouse or in the corner (v6)."""

from __future__ import annotations

from typing import Optional

from .style import CAPTION_PAD_PX, OverlayStyle, caption_font, color_for, round_rect_points

TOOL_CHIP_TAG = "muthis-tool-chip"
OFFSET_PX = 26
MARGIN_PX = 48


class ToolChip:
    def __init__(self, canvas, screen_size: tuple[int, int], style: Optional[OverlayStyle] = None) -> None:
        self._canvas, self._screen, self._style = canvas, screen_size, style or OverlayStyle.from_env()

    def show(self, text: str, point: Optional[tuple[int, int]] = None) -> None:
        """Replace the chip. No point, or one outside this monitor, means the top-left corner."""
        self._canvas.delete(TOOL_CHIP_TAG)
        if not text:
            return
        width, height = self._screen
        inside = point is not None and 0 <= point[0] < width and 0 <= point[1] < height
        x, y = (point[0] + OFFSET_PX, point[1] + OFFSET_PX) if inside else (MARGIN_PX, MARGIN_PX)
        family, size, weight = caption_font(self._style)
        color = color_for(self._style, "highlight")
        item = self._canvas.create_text(x, y, text=text, anchor="nw", fill=color,
                                        font=(family, max(9, size - 4), weight), tags=TOOL_CHIP_TAG)
        bounds = self._canvas.bbox(item)
        if bounds is None:
            return
        x1, y1, x2, y2 = bounds
        # Near an edge the chip moves to the other side of the mouse, so it is never cut off.
        dx = min(0, width - 8 - CAPTION_PAD_PX - x2)
        dy = min(0, (point[1] - OFFSET_PX - y2) if inside and y2 > height - 60 else 0)
        if dx or dy:
            self._canvas.move(item, dx, dy)
            x1, y1, x2, y2 = x1 + dx, y1 + dy, x2 + dx, y2 + dy
        plate = self._canvas.create_polygon(
            round_rect_points(x1 - CAPTION_PAD_PX, y1 - CAPTION_PAD_PX // 2, x2 + CAPTION_PAD_PX,
                              y2 + CAPTION_PAD_PX // 2, radius=CAPTION_PAD_PX),
            smooth=True, fill=self._style.label_plate, outline=color, tags=TOOL_CHIP_TAG)
        self._canvas.tag_lower(plate, item)

    def clear(self) -> None:
        self._canvas.delete(TOOL_CHIP_TAG)


__all__ = ["TOOL_CHIP_TAG", "ToolChip"]

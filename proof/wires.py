"""Proof, not part of the product: from one rough point to the whole connection (node) in a circuit drawing. No model.

Straight horizontal and vertical strokes are wires. What is slanted, round, a small closed box or the side of a triangle is a part, so the
connection ends there. A point up to `near` pixels away is enough, because the model only has to say roughly where.
"""

from __future__ import annotations

import numpy as np
from PIL import Image
from scipy import ndimage

_ALL = np.ones((3, 3))


def _runs(ink: np.ndarray, least: int) -> np.ndarray:
    """The pixels in horizontal strokes of at least `least` pixels."""
    out = np.zeros_like(ink)
    for y, row in enumerate(ink):
        steps = np.diff(np.concatenate(([0], row.astype(np.int8), [0])))
        for start, end in zip(np.flatnonzero(steps == 1), np.flatnonzero(steps == -1)):
            if end - start >= least:
                out[y, start:end] = True
    return out


def _boxes(solid: np.ndarray, thick: float) -> np.ndarray:
    """Small closed rectangles, such as a European resistor."""
    holes, _ = ndimage.label(~solid)
    cut, pad = np.zeros_like(solid), int(thick + 2)
    for number, (rows, columns) in enumerate(ndimage.find_objects(holes), 1):
        high, wide = rows.stop - rows.start, columns.stop - columns.start
        if 3.5 * thick < min(high, wide) < 40 * thick and 1.8 < max(high, wide) / min(high, wide) < 6 and (holes[rows, columns] == number).mean() > .97:
            cut[max(0, rows.start - pad):rows.stop + pad, max(0, columns.start - pad):columns.stop + pad] = True
    return cut


def _triangle_sides(ink: np.ndarray, across: np.ndarray, upright: np.ndarray, thick: float) -> np.ndarray:
    """Upright strokes with a long slanted stroke at both ends: the side of an amplifier, where its inputs must not become one."""
    slanted, count = ndimage.label(ink & ~ndimage.binary_dilation(across | upright), _ALL)
    if not count:
        return np.zeros_like(ink)
    sizes = ndimage.sum_labels(np.ones_like(slanted), slanted, range(1, count + 1))
    touch = ndimage.binary_dilation(np.isin(slanted, np.flatnonzero(sizes > 18 * thick ** 2) + 1), iterations=int(thick + 3))
    strokes, _ = ndimage.label(upright)
    out, end = np.zeros_like(ink), int(3 * thick)
    for number, (rows, columns) in enumerate(ndimage.find_objects(strokes), 1):
        if touch[rows.start:rows.start + end, columns].any() and touch[rows.stop - end:rows.stop, columns].any():
            out |= strokes == number
    return out


def connection(picture: Image.Image, x: float, y: float, near: int = 40) -> np.ndarray | None:
    """The pixels of the connection next to (x, y), or None when there is no wire near."""
    ink = np.asarray(picture.convert("L")) < 140
    depth = ndimage.distance_transform_edt(ink)
    middle = depth[(depth >= 1) & (depth == ndimage.maximum_filter(depth, 3))]
    if not middle.size:
        return None
    thick = max(1.0, 2 * float(np.median(middle)))
    least = int(max(12, 7 * thick))
    across, upright = _runs(ink, least), _runs(ink.T, least).T
    wires = (across | upright) & ~_boxes(across | upright, thick) & ~_triangle_sides(ink, across, upright, thick)
    labels, _ = ndimage.label(wires, _ALL)
    rows, columns = np.nonzero(labels)
    if not rows.size:
        return None
    away = np.hypot(columns - x, rows - y)
    best = int(away.argmin())
    return labels == labels[rows[best], columns[best]] if away[best] <= near else None

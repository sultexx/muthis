"""python proof/test_wires.py, with schemdraw 0.22 (MIT) and scipy: three drawings, five ways to spoil them, eight rough points for each node."""

import io
import tempfile
from pathlib import Path

import numpy as np
import schemdraw
import schemdraw.elements as e
from PIL import Image, ImageFilter
from scipy import ndimage

from wires import connection

schemdraw.use("matplotlib")
folder = Path(tempfile.mkdtemp())


def drawings():
    with schemdraw.Drawing(file=str(folder / "divider.png"), dpi=110, show=False) as d:
        source = d.add(e.SourceV().up()); d.add(e.Resistor().right()); d.add(e.Dot()); d.push(); d.add(e.Resistor().down()); d.add(e.Dot()); d.pop()
        d.add(e.Resistor().right()); d.add(e.Dot()); d.add(e.Resistor().down()); d.add(e.Line().left().tox(source.start)); d.add(e.Ground())
    with schemdraw.Drawing(file=str(folder / "amplifier.png"), dpi=110, show=False) as d:
        op = d.add(e.Opamp(leads=True)); d.add(e.Line().down(d.unit / 4).at(op.in2)); d.add(e.Ground(lead=False)); d.add(e.Resistor().at(op.in1).left())
        d.add(e.Dot(open=True)); d.add(e.Line().up(d.unit / 2).at(op.in1)); d.add(e.Resistor().tox(op.out).right()); d.add(e.Line().toy(op.out).down())
        d.add(e.Dot()); d.add(e.Line().right(d.unit / 4).at(op.out)); d.add(e.Dot(open=True))
    with schemdraw.Drawing(file=str(folder / "european.png"), dpi=110, show=False) as d:
        source = d.add(e.Battery().up()); d.add(e.ResistorIEC().right()); d.add(e.Dot()); d.push(); d.add(e.Capacitor().down()); d.add(e.Dot()); d.pop()
        d.add(e.ResistorIEC().right()); d.add(e.ResistorIEC().down()); d.add(e.Line().left().tox(source.start))
    return {path.stem: Image.open(path).convert("RGB") for path in folder.glob("*.png")}


def spoiled(picture, how, rng):
    if how == "jpeg":
        out = io.BytesIO(); picture.save(out, "JPEG", quality=40); return Image.open(out).convert("RGB"), 1
    if how == "scan":
        soft = np.asarray(picture.rotate(.6, fillcolor="white", resample=Image.BICUBIC).filter(ImageFilter.GaussianBlur(.8))).astype(float)
        return Image.fromarray((soft * .9 + rng.normal(8, 7, (picture.height, picture.width, 1))).clip(0, 255).astype(np.uint8)), 1
    size = {"clean": 1, "larger": 1.25, "smaller": .7}[how]
    return picture.resize((round(picture.width * size), round(picture.height * size)), Image.LANCZOS), size


def nodes(picture):
    """Every connection of a clean drawing, once."""
    found, taken = [], np.zeros((picture.height, picture.width), bool)
    for y in range(0, picture.height, 6):
        for x in range(0, picture.width, 6):
            one = None if taken[y, x] else connection(picture, x, y, 6)
            if one is not None and not (one & taken).any():
                found.append(one); taken |= ndimage.binary_dilation(one, iterations=3)
    return found


rng = np.random.default_rng(3)
for how in ("clean", "larger", "smaller", "jpeg", "scan"):
    right = all_of = 0
    for name, picture in drawings().items():
        other, size = spoiled(picture, how, rng)
        truth = nodes(picture)
        for one in truth:
            rows, columns = np.nonzero(one)
            for pick in rng.integers(0, rows.size, 8):
                x, y = columns[pick] + rng.uniform(-6, 6), rows[pick] + rng.uniform(-6, 6)
                got, all_of = connection(other, x * size, y * size), all_of + 1
                if got is None:
                    continue
                back = np.asarray(Image.fromarray((got * 255).astype(np.uint8)).resize(picture.size)) > 100
                a, b = (ndimage.binary_dilation(m, iterations=4) for m in (one, back))
                right += (a & b).sum() / (a | b).sum() > .7
        if how == "clean":
            print(name, len(truth), "nodes")
    print(how, right, "of", all_of)

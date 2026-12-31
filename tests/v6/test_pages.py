"""The place in his PDF that an answer comes from: found by its words, drawn once, and never when he has it in front of him."""

import base64
import hashlib
import io
from types import SimpleNamespace

import pytest
from PIL import Image
from test_tools import call, view

from muthis.v6 import pages
from muthis.v6.tools import Toolbox

LINES = ["Chapter 4  Warranty", "The warranty of the motor driver is eighteen months from the day of", "purchase, and it does not cover a battery that was connected",
         "the wrong way round by the owner of the robot.", "Chapter 5  Storage", "Keep the battery between ten and twenty five degrees."]
PASSAGE = " ".join(LINES[1:4])


def write_pdf(path, lines=LINES):
    """Two pages without a library: an empty one, and one with these lines from the top."""
    text = "BT /F1 14 Tf 72 720 Td 22 TL " + " ".join(f"({line}) Tj T*" for line in lines) + " ET"
    parts = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R 4 0 R] /Count 2 >>", "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] >>",
             "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 5 0 R /Resources << /Font << /F1 6 0 R >> >> >>",
             f"<< /Length {len(text)} >>\nstream\n{text}\nendstream", "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, places = b"%PDF-1.4\n", []
    for n, part in enumerate(parts, 1):
        places.append(len(out))
        out += f"{n} 0 obj\n{part}\nendobj\n".encode()
    start = len(out)
    out += f"xref\n0 {len(parts) + 1}\n0000000000 65535 f \n".encode() + b"".join(f"{at:010} 00000 n \n".encode() for at in places)
    path.write_bytes(out + f"trailer\n<< /Size {len(parts) + 1} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF".encode())
    return path


def test_the_box_goes_around_the_passage_and_nothing_else(tmp_path):
    data, box = pages.region(write_pdf(tmp_path / "guide.pdf"), 2, PASSAGE)
    picture = Image.open(io.BytesIO(data)).convert("L")
    scale = pages.WIDTH / 612
    assert picture.width == pages.WIDTH and picture.height < 400, "only the part of the page around it"
    assert box[0] == pytest.approx(72 * scale - 8, abs=6) and box[3] - box[1] == pytest.approx((2 * 22 + 14) * scale + 16, abs=16)
    inside = picture.crop(box)
    assert inside.getextrema()[0] < 80, "the words are in the box"
    assert pages.region(tmp_path / "guide.pdf", 1, PASSAGE) is None, "a page without these words gives no picture"


def test_what_he_has_in_front_of_him_is_not_shown_again():
    assert pages.is_on_screen(PASSAGE, ["File  Edit  View", *LINES])
    assert not pages.is_on_screen(PASSAGE, ["File  Edit  View", LINES[0], LINES[5]])
    assert not pages.is_on_screen(PASSAGE, [])


class Shelf:
    def __init__(self):
        self.pages = []

    def page(self, picture, *, title, box=None):
        self.pages.append((title, box, len(picture)))
        return 1

    async def seen(self):
        return True


@pytest.mark.parametrize("screen, shown", [(["Mut'his"], 1), (LINES, 0)])
async def test_the_answer_from_a_long_document_comes_with_its_place(screen, shown, tmp_path):
    file = write_pdf(tmp_path / "guide.pdf")
    before = hashlib.sha256(file.read_bytes()).hexdigest()

    class Documents:
        async def open(self, path):
            return SimpleNamespace(ok=True, text="")

        def query(self, question):
            return [SimpleNamespace(parent=1, page=2, text=PASSAGE)], ""

    async def seen():
        return screen
    box, now, shelf = Toolbox(documents=Documents(), find_file=lambda title, documents=False: file), view(), Shelf()
    now.shelf, now.seen = shelf, seen
    result = await box.run(call("ask_document", question="How long is the warranty?"), now)
    assert result.status == "ok" and "eighteen months" in result.data and [title for title, _, _ in shelf.pages] == ["guide.pdf · 2"] * shown
    assert ("shown to him: guide.pdf · 2" in result.data) == bool(shown)
    assert hashlib.sha256(file.read_bytes()).hexdigest() == before


async def test_a_picture_that_cannot_be_made_costs_no_answer(tmp_path, monkeypatch):
    file = tmp_path / "guide.pdf"
    file.write_bytes(b"%PDF-1.4")

    class Documents:
        async def open(self, path):
            return SimpleNamespace(ok=True, text="")

        def query(self, question):
            return [SimpleNamespace(parent=1, page=2, text=PASSAGE)], ""
    box, now, shelf = Toolbox(documents=Documents(), find_file=lambda title, documents=False: file), view(), Shelf()
    now.shelf = shelf
    result = await box.run(call("ask_document", question="How long is the warranty?"), now)
    assert result.status == "ok" and not shelf.pages and "shown" not in result.data


def test_the_box_follows_the_picture_that_is_really_sent(tmp_path):
    from muthis.v6.results import draw_again
    data, box = pages.region(write_pdf(tmp_path / "guide.pdf"), 2, PASSAGE)
    body, _ = draw_again(data)
    sent = Image.open(io.BytesIO(base64.b64decode(body["data"])))
    assert (body["w"], body["h"]) == sent.size == Image.open(io.BytesIO(data)).size and box[2] <= sent.width and box[3] <= sent.height

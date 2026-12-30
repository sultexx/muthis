"""What the OpenAI module makes of the provider's stream. Event shapes as seen on 30 December 2026."""

from datetime import date
from types import SimpleNamespace as Bag

import pytest

from muthis.v6.prompt import context_text
from muthis.v6.vendors.base import TextDelta
from muthis.v6.vendors.openai_models import SETTINGS, OpenAIBrain


def message(phase, *deltas):
    yield Bag(type="response.output_item.added", item=Bag(type="message", phase=phase))
    for delta in deltas:
        yield Bag(type="response.output_text.delta", delta=delta)
    yield Bag(type="response.output_item.done", item=Bag(type="message", phase=phase))


async def heard(*messages):
    async def events():
        for part in messages:
            for event in part:
                yield event
        yield Bag(type="response.completed", response=Bag(id="r1", output=[], usage=None, model="m", status="completed"))

    async def never(**_):
        raise OSError
    client = Bag(responses=Bag(connect=lambda **_: Bag(__aenter__=never)), close=never)
    turn = OpenAIBrain(next(iter(SETTINGS.values())), "k", client=client).begin([])
    out = [event.text async for event in turn._read(events()) if isinstance(event, TextDelta)]
    await turn.close()
    return "".join(out)


@pytest.mark.parametrize("second", [
    ["[[circle e17]] هذي أحدث فاتورة حسب التاريخ ", "الظاهر: INV-2045.pdf."], [""], [],
    ["[[circle e17]] آخر فاتورة حسب التاريخ هي INV-2045.pdf، بتاريخ 12/23/2026."]])
async def test_an_answer_that_comes_twice_is_spoken_once(second):
    first = "[[circle e17]] آخر فاتورة حسب التاريخ هي INV-2045.pdf، بتاريخ 12/23/2026."
    assert await heard(message("commentary", first), message("final_answer", *second)) == first


async def test_a_second_message_that_says_something_new_is_kept_and_starts_a_new_sentence():
    text = await heard(message("commentary", "الملف مفتوح قدامك"), message("final_answer", "[[circle e3]] الخطأ ", "بالسطر السابع."))
    assert text == "الملف مفتوح قدامك\n[[circle e3]] الخطأ بالسطر السابع."


async def test_a_mark_that_only_the_second_message_has_is_kept_without_its_words():
    for second in ("[[circle e3]]", "[[circle e3]] الخطأ بالسطر السابع."):
        both = message("commentary", "الخطأ بالسطر السابع."), message("final_answer", second)
        assert await heard(*both) == "الخطأ بالسطر السابع.\n[[circle e3]]"


def test_the_model_knows_what_day_it_is():
    """Without it the model took new search results for impossible ones and named an old version."""
    assert context_text("SCREEN ELEMENTS", "").endswith(f"TODAY {date.today():%Y-%m-%d, %A}")

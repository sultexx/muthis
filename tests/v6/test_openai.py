"""What the OpenAI module makes of the provider's stream. Event shapes as seen on 30 December 2026."""

from datetime import date
from types import SimpleNamespace as Bag

import pytest

from muthis.v6.hearing import NoCredit, OpenAIEars
from muthis.v6.prompt import context_text
from muthis.v6.vendors.base import NoMoney, TextDelta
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


@pytest.mark.parametrize("first, second", [
    ("الملف حاول يشتغل، بس وقف لأن pritn مكتوبة غلط؛ بدّلها إلى print وشغّله من جديد.", "الملف وقف بسبب خطأ إملائي: غيّر pritn إلى print ثم شغّله من جديد."),
    ("لو خلّينا المقاومة والجهد ثلاثة، النتيجة بتكون I = 1.0 A، بس الكود المعروض ما تغيّر؛ غيّر السطرين يدوي وشغّله.",
     "إذا صار كلّ من المقاومة والجهد ٣، فالنتيجة بتكون واحد أمبير. الكود اللي ظاهر ما تغيّر، فعدّل السطرين وشغّله.")])
async def test_the_same_answer_in_other_words_is_spoken_once(first, second):
    """Both were heard twice on 31 December."""
    assert await heard(message("commentary", first), message("final_answer", second)) == first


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


@pytest.mark.parametrize("where", ["socket", "plain"])
async def test_an_empty_account_is_named_and_not_asked_twice(where):
    asked = []

    class Refused(Exception):
        status_code, code = 429, "credit_balance_exhausted"

    async def connect():
        if where == "plain":
            raise OSError
        async def create(**_):
            asked.append("socket")

        async def recv():
            return Bag(type="error", error=Bag(code="credit_balance_exhausted"))
        return Bag(response=Bag(create=create), recv=recv)

    async def plain(**_):
        asked.append("plain")
        raise Refused

    async def nothing(*_):
        return None
    client = Bag(responses=Bag(connect=lambda **_: Bag(__aenter__=connect, __aexit__=nothing), create=plain), close=nothing)
    turn = OpenAIBrain(next(iter(SETTINGS.values())), "k", client=client).begin([])
    with pytest.raises(NoMoney):
        async for _ in turn.ask("وين زر الحفظ؟"):
            pass
    assert asked == [where]
    await turn.close()


async def test_hearing_with_an_empty_account_names_it():
    class Refused(Exception):
        code = "insufficient_quota"

    async def create(**_):
        raise Refused
    ears = OpenAIEars("k", client=Bag(audio=Bag(transcriptions=Bag(create=create))))
    with pytest.raises(NoCredit) as problem:
        await ears(b"")
    assert problem.value.who == "OpenAI"

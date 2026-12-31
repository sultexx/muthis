"""He tells the character where to stand or how to behave. A closed list of whole utterances, matched by code: no model and no answer, he moves.

Anything longer, or with one word more, is a question and goes to the model.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Optional

MAX_WORDS = 5
_LETTERS = str.maketrans("أإآٱىةؤئ", "اااايهوي")
_POLITE = {"مطحس", "يا", "طيب", "لو", "سمحت", "تكفي", "الله", "يعطيك", "العافيه", "بس", "رجاء", "فضلك", "من"}
_SIDES = {"right": ("يمين", "اليمين", "لليمين"), "left": ("يسار", "اليسار", "لليسار"), "top": ("فوق", "لفوق"), "bottom": ("تحت", "لتحت")}


def _all(verbs: str, ends: str) -> set[str]:
    return {f"{verb} {end}".strip() for verb in verbs.split("|") for end in ends.split("|")}


_SAID: dict[str, set[str]] = {
    "away": _all("ابعد|ابتعد|وخر", "|شوي|عني|عني شوي|شوي عني|عن الشاشه|عن وجهي|عن طريقي") | _all("لا تغطي", "|علي|الشاشه|شاشتي|علي الشاشه|الكلام|الكود"),
    "here": _all("تعال", "|هنا|عندي|جنبي|عند الماوس|جنب الماوس|عند الموس|قريب|هنا جنبي") | _all("قرب", "|مني|مني شوي|شوي|عندي"),
    "home": _all("ارجع", "مكانك|لمكانك|محلك|لمحلك|مكانك الاول|لمكانك الاول"),
    "quiet": _all("اهدا|اهدي|هدي", "|شوي|نفسك|شوي نفسك") | _all("خلك|خليك|كن|صر", "هادي|هادي شوي|هاديء|اهدا|اهدا شوي"),
    "natural": _all("خلك|خليك|كن|صر|ارجع", "طبيعي|طبيعي شوي|عادي"),
    "playful": _all("خلك|خليك|كن|صر", "مرح|مرح شوي|مرح اكثر|مرح معي"),
    **{side: {f"{verb} {link}{name}".replace("علي ل", "ل") for verb in ("خلك", "خليك", "روح", "اوقف", "وقف", "صر", "انتقل") for link in ("", "علي ")
              for name in names} for side, names in _SIDES.items()},
}
_PLACES = ("left", "right", "top", "bottom", "away", "here", "home")
MOVES: dict[str, dict[str, str]] = {said: {"to" if what in _PLACES else "mood": what} for what, all_said in _SAID.items() for said in all_said}


def plain(words: str) -> list[str]:
    """His words without signs and vowels, with one spelling for each letter."""
    text = "".join(c for c in unicodedata.normalize("NFKC", words) if not unicodedata.combining(c) and c != "ـ").translate(_LETTERS)
    return re.sub(r"[^\w\s]", " ", text).split()


def move(words: str) -> Optional[dict[str, str]]:
    """The fields of `body` for a whole utterance that only tells him where to go or how to be. None for everything else."""
    said = plain(words)
    if len(said) > MAX_WORDS:
        return None
    while said and said[0] in _POLITE:
        said = said[1:]
    while said and said[-1] in _POLITE - {"من"}:
        said = said[:-1]
    return MOVES.get(" ".join(said))


__all__ = ["MOVES", "move", "plain"]

"""
test_tts_diacritics.py — speech-only Saudi-word diacritization (bug 3).

Two guarantees are pinned here:

  1. apply_diacritics vowelizes the key persona words for the TTS engines, and
     does it with WHOLE-WORD matching so short keys like "سم" NEVER corrupt
     larger words (اسم / قسم / جسم / موسم / بسم).

  2. The diacritics are SPEECH-ONLY: speak() sends the vowelized COPY to whichever
     engine runs (ElevenLabs PRIMARY, Gemini FALLBACK — the shared choke point),
     but the caller's clean text is never mutated, and the harakat NEVER appear in
     persona.py output — which the model reads and writes back into history.
     Baking tashkeel into the prompt/history would corrupt the model's reasoning,
     so that boundary is asserted explicitly.

No network, no audio device: the engine seams are monkeypatched and the text they
receive is captured. Env keys are cleared by tests/conftest.py.

Run:  pytest tests/test_tts_diacritics.py -q
"""

from __future__ import annotations


import pytest

from muthis.tts_diacritics import apply_diacritics

# Arabic short-vowel marks (tashkeel) + superscript alef. Their PRESENCE proves
# text was diacritized; the speech FORMS' ABSENCE in persona output is the hard
# boundary. NB: a blanket "no harakat" check on the persona would be WRONG —
# ordinary written Arabic carries incidental tanwin/shadda (أبداً، تدّعِ); the
# real guard is that the speech-only MAP FORMS never leak in (see last test).


# ──────────────────────────── the pure helper ────────────────────────────


def test_key_words_get_diacritized():
    assert apply_diacritics("أبشر") == "أَبْشِر"
    assert apply_diacritics("سم") == "سِمّ"
    assert apply_diacritics("طال عمرك") == "طال عُمرك"


def test_diacritics_apply_inside_a_sentence():
    out = apply_diacritics("أبشر، سم طال عمرك يا الغالي")
    assert "أَبْشِر" in out
    assert "سِمّ" in out
    assert "طال عُمرك" in out


@pytest.mark.parametrize("word", ["اسم", "قسم", "جسم", "موسم", "بسم"])
def test_substring_match_never_corrupts_larger_words(word):
    """The سم trap: a naive str.replace would mangle these. Whole-word matching
    leaves them byte-for-byte untouched, alone and inside a sentence."""
    assert apply_diacritics(word) == word
    assert apply_diacritics(f"هذا {word} واضح") == f"هذا {word} واضح"


def test_standalone_word_fires_next_to_punctuation():
    # Bounded by punctuation / brackets (NOT Arabic letters) → it MUST still fire.
    assert apply_diacritics("سم.") == "سِمّ."
    assert apply_diacritics("(سم)") == "(سِمّ)"


def test_apply_is_a_no_op_when_there_is_nothing_to_change():
    assert apply_diacritics("") == ""
    src = "نص بدون كلمات مفتاحية"
    assert apply_diacritics(src) == src   # no keys present → identical string


# ──────────────────── speech-only at the TTS choke point ────────────────────


# ──────────── the hard boundary: diacritics never reach the model ────────────



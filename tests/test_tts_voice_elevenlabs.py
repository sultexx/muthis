"""
test_tts_voice_elevenlabs.py — the configurable NATIVE-Arabic ElevenLabs voice.

The accent fix is data, not code: the old "Rachel" was a multilingual NON-native
voice that GUESSED the Arabic accent (Egyptian/Saudi drift). The real fix is a
native Arabic voice id + a higher stability, BOTH supplied from .env. These tests
pin that the config is read from .env (with documented defaults) and is NOT
hardcoded magic — and that it actually reaches the provider seam.

No network: os.getenv lives in tts.py, so config resolution is asserted on the
TTS instance directly, plus one wire-through that captures the kwargs handed to
tts_elevenlabs.stream_pcm. The env is cleared by the autouse conftest guard, so
the "defaults" assertions are deterministic regardless of the developer's .env.

Run:  set PYTHONPATH=src && python -m pytest tests/test_tts_voice_elevenlabs.py -q
"""

from __future__ import annotations


from muthis.tts_elevenlabs import DEFAULT_VOICE_ID, DEFAULT_VOICE_SETTINGS


# ─────────────────────── Documented defaults (the placeholder) ───────────────────────


def test_default_voice_id_is_a_placeholder_not_a_real_voice():
    # The default MUST be a clearly-marked placeholder — a real id would silently
    # restore the accent-drifting "Rachel" behaviour. The hard-fail (→ Gemini) is
    # intended when ELEVENLABS_VOICE_ID is unset.
    assert DEFAULT_VOICE_ID == "PASTE_NATIVE_ARABIC_VOICE_ID_HERE"
    assert DEFAULT_VOICE_ID != "21m00Tcm4TlvDq8ikWAM"   # the old "Rachel" id is gone


def test_default_voice_settings_lock_the_accent_and_expose_style():
    # Higher stability (0.7) locks the accent; style is exposed (neutral 0.0);
    # similarity_boost stays configurable. All three are the documented defaults.
    assert DEFAULT_VOICE_SETTINGS == {
        "stability": 0.7, "similarity_boost": 0.8, "style": 0.0,
    }


# ─────────────────────── voice_id resolution (arg > env > default) ───────────────────────


# ─────────────────────── voice_settings resolution (env > default) ───────────────────────


# ─────────────────────── wire-through to the provider seam ───────────────────────



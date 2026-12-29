"""Cuts the reply into pieces for the voice: the first clause as early as possible, then sentences."""

from __future__ import annotations

import re

_END = ".!?؟…\n"
_SOFT = "،,؛;:"
_SURE = "،؛؟!\n"       # never part of a number or a name, so they cut without waiting for the next character
_FIRST_MIN = 8        # letters; a shorter opening waits for its next word
_LONG = 120           # a sentence longer than this may also be cut at a comma


class ClauseCutter:
    """`feed` returns complete pieces. A dot or comma inside a number or a name never cuts."""

    def __init__(self) -> None:
        self._text = ""
        self._first = True

    @property
    def pending(self) -> str:
        return self._text

    def feed(self, text: str) -> list[str]:
        self._text += text
        out: list[str] = []
        while True:
            cut = self._cut()
            if cut is None:
                return out
            piece, self._text = self._text[:cut].strip(), self._text[cut:].lstrip(_END)
            if piece:
                out.append(re.sub(r"\s+", " ", piece))
                self._first = False

    def sentence_over(self) -> list[str]:
        """A mark arrived: a sentence that waits only for its next character is complete."""
        return self.finish() if self._text.rstrip().endswith(tuple(_END)) else []

    def finish(self) -> list[str]:
        piece, self._text = re.sub(r"\s+", " ", self._text).strip(), ""
        if not re.search(r"\w", piece):
            return []
        self._first = False
        return [piece]

    def _cut(self) -> int | None:
        letters = 0
        for i, c in enumerate(self._text):
            letters += c.isalnum()
            hard, soft = c in _END, c in _SOFT
            if not (hard or soft) or not letters:
                continue
            if c not in _SURE or self._text[i - 1].isdigit():
                if i + 1 >= len(self._text):
                    return None                     # the next character decides
                following = self._text[i + 1]
                if following in _END:
                    continue
                if not following.isspace():
                    continue                        # 3.13, espressif.com, 10:30
            if hard or (self._first and letters >= _FIRST_MIN) or letters >= _LONG:
                return i + 1
        return None


__all__ = ["ClauseCutter"]

"""Cuts the reply into pieces for the voice: the first clause as early as possible, then sentences."""

from __future__ import annotations

import re
from typing import Callable

_END = ".!?؟…\n"
_SOFT = "،,؛;:"
_SURE = "،؛؟!\n"       # never part of a number or a name, so they cut without waiting for the next character
_FIRST_MIN = 8        # letters; a shorter opening waits for its next word
_LONG = 120           # a sentence longer than this may also be cut at a comma


_LINK = re.compile(r"!?\[([^\]]+)\]\((?:https?://|www\.)[^)\s]*\)")
_ADDRESS = re.compile(r"\s*\(?https?://[^\s)]+\)?")
_CITED = re.compile("\\s*(?:[\ue200-\ue2ff]?cite|[\\[【(])((?:[\ue200-\ue2ff‡†, ]*turn\\d+[a-z]+\\d+)+)[\ue200-\ue2ff‡†\\])】]?")   # how GPT cites a result
_MARKUP = re.compile(r"\*{1,3}(?=\S)|(?<=\S)\*{1,3}|`+|^\s*(?:#{1,6}|[-*•])\s+", re.M)


_FORMULA = ((re.compile(r"\\[()\[\]]|\$(?=\\)"), " "), (re.compile(r"\\(?:text|mathrm|mathbf|operatorname)\s*\{([^{}]*)\}"), r"\1"),
            (re.compile(r"(?<=\w)_\{?(\w+)\}?(?=\W|$)(?<![a-z]{2})"), r"\1"), (re.compile(r"\\[,;! ]"), " "))


def bare(text: str) -> str:
    """The words without written markup: stars, backticks, headings, list signs, link addresses, citation codes and the
    brackets of formulas. A star between two spaces is a multiplication and stays."""
    text = _CITED.sub("", text)
    if "\\" in text:
        for mark, plain in _FORMULA:
            text = mark.sub(plain, text)
    return re.sub(r"\s+", " ", _MARKUP.sub("", _ADDRESS.sub("", _LINK.sub(r"\1", text)))).strip()


def is_sentence_end(piece: str) -> bool:
    """A piece ends at a comma only when it is the first one or very long."""
    return not piece.rstrip().endswith(tuple(_SOFT))


class ClauseCutter:
    """`feed` returns complete pieces. A dot or comma inside a number or a name never cuts.
    `source` gets the labels of the results that the model cites and returns the words for them, or nothing."""

    def __init__(self, source: Callable[[list[str]], str] = lambda labels: "") -> None:
        self._source = source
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
            piece = self._plain(piece)
            if re.search(r"\w", piece):
                out.append(piece)
                self._first = False

    def sentence_over(self) -> list[str]:
        """A mark arrived: a sentence that waits only for its next character is complete."""
        return self.finish() if self._text.rstrip().endswith(tuple(_END)) else []

    def finish(self) -> list[str]:
        piece, self._text = self._plain(self._text), ""
        if not re.search(r"\w", piece):
            return []
        self._first = False
        return [piece]

    def _plain(self, piece: str) -> str:
        def named(code: re.Match) -> str:
            words = self._source(re.findall(r"turn\d+[a-z]+\d+", code[1]))
            before, after = piece[:code.start()].rstrip(), piece[code.end():].lstrip()
            return words and ("" if not before or before[-1] in _END + _SOFT else "،") + f" {words}" + ("،" if re.match(r"\w", after) else "")
        return bare(_CITED.sub(named, piece))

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


__all__ = ["ClauseCutter", "bare", "is_sentence_end"]

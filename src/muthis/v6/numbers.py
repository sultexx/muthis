"""Digits to Arabic words, for the voice only. Captions and memory keep the digits.

Saudi forms: مية، ميتين، ثلاثمية. Digits glued to Latin letters (ESP32, main2.py, GPT-6)
stay as they are, because they are names and not amounts.
"""

from __future__ import annotations

import re

_EASTERN = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫٪", "01234567890123456789.%")
_UNITS = ["صفر", "واحد", "اثنين", "ثلاثة", "أربعة", "خمسة", "ستة", "سبعة", "ثمانية", "تسعة", "عشرة",
          "أحد عشر", "اثنا عشر", "ثلاثة عشر", "أربعة عشر", "خمسة عشر", "ستة عشر", "سبعة عشر",
          "ثمانية عشر", "تسعة عشر"]
_TENS = ["", "", "عشرين", "ثلاثين", "أربعين", "خمسين", "ستين", "سبعين", "ثمانين", "تسعين"]
_HUNDREDS = ["", "مية", "ميتين", "ثلاثمية", "أربعمية", "خمسمية", "ستمية", "سبعمية", "ثمانمية", "تسعمية"]
_COUNT = {3: "ثلاث", 4: "أربع", 5: "خمس", 6: "ست", 7: "سبع", 8: "ثمان", 9: "تسع", 10: "عشر"}
_HOURS = ["", "وحدة", "ثنتين", "ثلاث", "أربع", "خمس", "ست", "سبع", "ثمان", "تسع", "عشر", "إحدى عشر", "اثنا عشر"]
_SCALES = [(10 ** 9, "مليار", "مليارين", "مليارات"), (10 ** 6, "مليون", "مليونين", "ملايين"),
           (10 ** 3, "ألف", "ألفين", "آلاف")]
_MEASURES = {"gb": "قيقا", "mb": "ميقا", "kb": "كيلوبايت", "tb": "تيرا", "v": "فولت", "a": "أمبير", "ma": "ملي أمبير",
             "w": "واط", "ω": "أوم", "ohm": "أوم", "mm": "ملي", "cm": "سنتي", "m": "متر", "km": "كيلو", "kg": "كيلو",
             "g": "جرام", "ms": "ملي ثانية", "s": "ثانية", "hz": "هرتز", "khz": "كيلوهرتز", "mhz": "ميقاهرتز",
             "ghz": "قيقاهرتز", "px": "بكسل", "°c": "درجة", "°": "درجة", "$": "دولار", "€": "يورو"}
_LABELS = {"سطر", "رقم", "صفحة", "خطوة", "نسخة", "إصدار", "اصدار", "سنة", "عام", "يوم", "منفذ", "بورت"}
_JOINERS = {"في", "فيه", "فيها", "من", "أو", "او", "إلى", "الى", "على", "عن", "هو", "هي", "يعني", "وبعدها", "بعدها",
            "بس", "لكن", "مو", "ما", "لأن", "عشان", "مع", "قبل", "بعد", "ثم", "كان", "يكون", "صار", "بالضبط"}
_VERSION = re.compile(r"(?:إصدار|اصدار|الإصدار|الاصدار|نسخة|النسخة|بايثون|python|node|version|windows|ويندوز)(?:\s+\S+)?\W*$", re.I)

_NUM = r"\d{1,3}(?:[,٬]\d{3})+|\d+"
_TOKEN = re.compile(
    r"(?<![A-Za-z0-9_@#/\\.])(?<![A-Za-z]-)(?:"
    r"(?P<iso>\d{4}-\d{1,2}-\d{1,2})"
    r"|(?P<date>\d{1,2}/\d{1,2}/\d{4})"
    r"|(?P<time>\d{1,2}:\d{2})(?!\d)"
    r"|(?P<phone>\+?\d{11,}|0\d{6,})"
    r"|(?P<dots>\d+(?:\.\d+){2,})"
    rf"|(?P<range>(?:{_NUM})\s?[-–]\s?(?:{_NUM}))(?P<rpct>\s?%)?"
    rf"|(?P<cur>[$€])?(?P<neg>(?<!\S)-)?(?P<whole>{_NUM})(?:\.(?P<frac>\d+))?(?:\s?(?P<pct>%))?"
    r"(?:\s?(?P<unit>°C|°|Ω|[$€]|(?:GB|MB|KB|TB|kHz|MHz|GHz|Hz|mA|ohm|px|mm|cm|km|kg|ms|V|A|W|m|g|s)(?![A-Za-z0-9_])))?"
    r")(?![A-Za-z0-9_])(?!\.\w)")


def words(n: int) -> str:
    """A whole number in words, up to the billions."""
    if n < 0:
        return "ناقص " + words(-n)
    if n < 20:
        return _UNITS[n]
    if n >= 10 ** 12:
        return digits(str(n))
    parts: list[str] = []
    for size, one, two, many in _SCALES:
        count, n = divmod(n, size)
        if count == 1:
            parts.append(one)
        elif count == 2:
            parts.append(two)
        elif 3 <= count <= 10:
            parts.append(f"{_COUNT[count] if size == 1000 else _UNITS[count]} {many}")
        elif count:
            parts.append(f"{words(count)} {one}")
    hundreds, n = divmod(n, 100)
    if hundreds:
        parts.append(_HUNDREDS[hundreds])
    if 0 < n < 20:
        parts.append(_UNITS[n])
    elif n:
        tens, unit = divmod(n, 10)
        parts.append(f"{_UNITS[unit]} و{_TENS[tens]}" if unit else _TENS[tens])
    return " و".join([*parts[:1], *("متين" if p == "ميتين" else p for p in parts[1:])])


def digits(text: str) -> str:
    """Digit by digit, for phone numbers and long codes."""
    return " ".join(_UNITS[int(c)] for c in text if c.isdigit())


def _int(text: str) -> int:
    return int(re.sub(r"[,٬]", "", text))


def _whole(text: str) -> str:
    plain = re.sub(r"[,٬]", "", text)
    return digits(plain) if len(plain) > 1 and plain[0] == "0" else words(int(plain))


def _clock(text: str) -> str | None:
    hour, minute = (int(x) for x in text.split(":"))
    if hour > 24 or minute > 59:
        return None
    if minute == 45:
        return f"{_HOURS[(hour % 12) + 1]} إلا ربع"
    name = _HOURS[(hour - 1) % 12 + 1]
    tail = {0: "", 15: " وربع", 30: " ونص"}.get(minute)
    return name + (tail if tail is not None else f" و{words(minute)} دقيقة")


def _day(day: str, month: str, year: str) -> str | None:
    if not (1 <= int(day) <= 31 and 1 <= int(month) <= 12):
        return None
    return f"{words(int(day))} شهر {words(int(month))} {words(int(year))}"


def _counted(whole: str, before: str, after: str) -> str | None:
    """«3 أخطاء» is «ثلاث أخطاء», but «السطر 3» stays «ثلاثة»."""
    value = _int(whole)
    follow = re.match(r"\s([ء-ي]+)", after)
    if value not in _COUNT or not follow or follow[1] in _JOINERS or follow[1].startswith("و"):
        return None
    last = re.search(r"([ء-ي]+)\s*$", before)
    if last and (last[1].startswith(("ال", "لل", "بال")) or last[1] in _LABELS):
        return None
    return _COUNT[value]


def _say(match: re.Match[str]) -> str:
    text, before, after = match[0], match.string[:match.start()], match.string[match.end():]
    said: str | None = None
    if match["iso"]:
        year, month, day = match["iso"].split("-")
        said = _day(day, month, year)
    elif match["date"]:
        said = _day(*match["date"].split("/"))
    elif match["time"]:
        said = _clock(match["time"])
    elif match["phone"]:
        said = digits(match["phone"])
    elif match["dots"]:
        said = " نقطة ".join(_whole(p) for p in match["dots"].split("."))
    elif match["range"]:
        low, high = re.split(r"\s?[-–]\s?", match["range"])
        said = f"{_whole(low)} إلى {_whole(high)}" + (" بالمية" if match["rpct"] else "")
    elif match["whole"]:
        if match["frac"]:
            if _VERSION.search(before):
                said = f"{_whole(match['whole'])} نقطة {_whole(match['frac'])}"
            else:
                said = f"{_whole(match['whole'])} فاصلة {digits(match['frac'])}"
        else:
            said = (None if match["pct"] or match["unit"] else _counted(match["whole"], before, after)) \
                or _whole(match["whole"])
        if match["neg"]:
            said = "ناقص " + said
        if match["pct"]:
            said += " بالمية"
        unit = match["unit"] or match["cur"]
        if unit:
            said += " " + _MEASURES[unit.lower()]
    return said if said is not None else text


def speak_numbers(text: str) -> str:
    """The copy of `text` that goes to the voice."""
    plain = text.translate(_EASTERN)
    return _TOKEN.sub(_say, plain) if re.search(r"\d", plain) else text


__all__ = ["digits", "speak_numbers", "words"]

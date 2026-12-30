"""Text normalization shared by every document-extraction demo.

Demo 10 (engineering/contract documents) reuses this module unchanged:
digit normalization, Jalali date validation, card masking and Persian
amount-in-words parsing are document-type independent.
"""
from __future__ import annotations

import re

_FA_DIGITS = "۰۱۲۳۴۵۶۷۸۹"
_AR_DIGITS = "٠١٢٣٤٥٦٧٨٩"


def normalize_digits(text: str) -> str:
    """Convert Persian/Arabic digits to Latin digits."""
    out = []
    for ch in text:
        if ch in _FA_DIGITS:
            out.append(str(_FA_DIGITS.index(ch)))
        elif ch in _AR_DIGITS:
            out.append(str(_AR_DIGITS.index(ch)))
        else:
            out.append(ch)
    return "".join(out)


def to_persian_digits(text: str) -> str:
    return "".join(_FA_DIGITS[int(ch)] if ch.isdigit() else ch for ch in text)


def parse_int(text: str | None) -> int | None:
    if text is None:
        return None
    cleaned = normalize_digits(str(text)).replace(",", "").replace("٬", "").strip()
    cleaned = re.sub(r"[^0-9-]", "", cleaned)
    if not cleaned or cleaned == "-":
        return None
    return int(cleaned)


def mask_card(number: str | None) -> str | None:
    """Mask a card/account number as first4-****-****-last4."""
    if not number:
        return None
    digits = re.sub(r"\D", "", normalize_digits(number))
    if len(digits) < 8:
        return "****"
    return f"{digits[:4]}-****-****-{digits[-4:]}"


_CARD_RE = re.compile(r"(?<!\d)(?:\d[ -]?){15}\d(?!\d)")


def find_and_mask_cards(text: str) -> tuple[str, bool]:
    """Mask any full 16-digit card number in text. Returns (text, found)."""
    found = False

    def repl(m: re.Match) -> str:
        nonlocal found
        found = True
        return mask_card(m.group(0)) or "****"

    return _CARD_RE.sub(repl, normalize_digits(text)), found


# --- Jalali dates -----------------------------------------------------------

_JALALI_MONTH_DAYS = [31, 31, 31, 31, 31, 31, 30, 30, 30, 30, 30, 29]


def is_valid_jalali(year: int, month: int, day: int) -> bool:
    if not (1300 <= year <= 1500 and 1 <= month <= 12):
        return False
    max_day = _JALALI_MONTH_DAYS[month - 1]
    if month == 12 and _is_jalali_leap(year):
        max_day = 30
    return 1 <= day <= max_day


def _is_jalali_leap(year: int) -> bool:
    # 33-year cycle approximation, exact for the years used in this demo.
    return ((year + 12) % 33) % 4 == 1


def parse_jalali(text: str | None) -> tuple[int, int, int] | None:
    if not text:
        return None
    m = re.search(r"(\d{4})[/-](\d{1,2})[/-](\d{1,2})", normalize_digits(text))
    if not m:
        return None
    y, mo, d = (int(g) for g in m.groups())
    return (y, mo, d) if is_valid_jalali(y, mo, d) else None


def format_jalali(parts: tuple[int, int, int]) -> str:
    return f"{parts[0]:04d}/{parts[1]:02d}/{parts[2]:02d}"


# --- Persian amount in words ------------------------------------------------

_ONES = ["", "یک", "دو", "سه", "چهار", "پنج", "شش", "هفت", "هشت", "نه"]
_TEENS = ["ده", "یازده", "دوازده", "سیزده", "چهارده", "پانزده", "شانزده",
          "هفده", "هجده", "نوزده"]
_TENS = ["", "", "بیست", "سی", "چهل", "پنجاه", "شصت", "هفتاد", "هشتاد", "نود"]
_HUNDREDS = ["", "یکصد", "دویست", "سیصد", "چهارصد", "پانصد", "ششصد",
             "هفتصد", "هشتصد", "نهصد"]
_SCALES = [(10**12, "تریلیون"), (10**9, "میلیارد"), (10**6, "میلیون"),
           (10**3, "هزار")]


def _three_digits(n: int) -> str:
    parts = []
    h, rest = divmod(n, 100)
    if h:
        parts.append(_HUNDREDS[h])
    if rest >= 20:
        t, o = divmod(rest, 10)
        parts.append(_TENS[t])
        if o:
            parts.append(_ONES[o])
    elif rest >= 10:
        parts.append(_TEENS[rest - 10])
    elif rest:
        parts.append(_ONES[rest])
    return " و ".join(parts)


def amount_to_words(amount: int) -> str:
    if amount == 0:
        return "صفر"
    parts = []
    for value, name in _SCALES:
        q, amount = divmod(amount, value)
        if q:
            parts.append(f"{_three_digits(q)} {name}")
    if amount:
        parts.append(_three_digits(amount))
    return " و ".join(parts)


_WORD_VALUES: dict[str, int] = {}
for _i, _w in enumerate(_ONES):
    if _w:
        _WORD_VALUES[_w] = _i
for _i, _w in enumerate(_TEENS):
    _WORD_VALUES[_w] = 10 + _i
for _i, _w in enumerate(_TENS):
    if _w:
        _WORD_VALUES[_w] = _i * 10
for _i, _w in enumerate(_HUNDREDS):
    if _w:
        _WORD_VALUES[_w] = _i * 100
_WORD_VALUES["صد"] = 100
_SCALE_VALUES = {name: value for value, name in _SCALES}


def words_to_amount(text: str | None) -> int | None:
    """Parse a Persian amount-in-words phrase back to an integer."""
    if not text:
        return None
    cleaned = text.replace("تومان", "").replace("ریال", "").strip()
    tokens = [t for t in re.split(r"\s+", cleaned) if t and t != "و"]
    if not tokens:
        return None
    total = 0
    current = 0
    seen = False
    for token in tokens:
        if token in _SCALE_VALUES:
            current = (current or 1) * _SCALE_VALUES[token]
            total += current
            current = 0
            seen = True
        elif token in _WORD_VALUES:
            current += _WORD_VALUES[token]
            seen = True
        else:
            return None
    return total + current if seen else None

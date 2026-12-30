"""Deterministic field parser over OCR text.

This is real extraction logic (label-anchored regex + normalization), used
by the mock provider over its simulated OCR text and usable as a fallback
for any OCR engine. Confidence reflects how cleanly each label matched.
"""
from __future__ import annotations

import re

from .normalize import find_and_mask_cards, mask_card, normalize_digits, parse_int

_LABELS = {
    "amount": r"(?:مبلغ|amount)",
    "amount_text": r"(?:مبلغ به حروف|amount in words)",
    "date": r"(?:تاریخ|date)",
    "time": r"(?:ساعت|time)",
    "tracking": r"(?:شماره پیگیری|شمارهٔ پیگیری|tracking(?: number)?)",
    "source": r"(?:از حساب|حساب مبدا|source account)",
    "destination": r"(?:به نام|گیرنده|destination)",
    "bank": r"(?:بانک|bank)",
    "description": r"(?:توضیحات|description)",
    "invoice_number": r"(?:شماره فاکتور|invoice number)",
    "seller": r"(?:فروشنده|seller)",
    "buyer": r"(?:خریدار|buyer)",
    "subtotal": r"(?:جمع اقلام|subtotal)",
    "tax": r"(?:مالیات|tax)",
    "total": r"(?:مبلغ کل|total)",
}


def _find(text: str, key: str) -> str | None:
    pattern = re.compile(_LABELS[key] + r"\s*[:：]\s*(.+)", re.IGNORECASE)
    m = pattern.search(text)
    return m.group(1).strip() if m else None


def detect_doc_type(text: str) -> str:
    if re.search(r"شماره فاکتور|invoice number", text, re.IGNORECASE):
        return "invoice"
    if re.search(r"رسید|شماره پیگیری|receipt|tracking", text, re.IGNORECASE):
        return "bank_receipt"
    if re.search(r"فاکتور|invoice", text, re.IGNORECASE):
        return "invoice"
    return "unknown"


def parse_ocr_text(raw_text: str, quality: float = 1.0) -> tuple[str, dict, dict]:
    """Return (doc_type, fields, field_confidence).

    `quality` (0..1) models OCR degradation: it lowers confidence, and at
    very low quality digits get dropped the way a weak OCR would drop them.
    """
    text, _ = find_and_mask_cards(raw_text)
    doc_type = detect_doc_type(text)
    fields: dict = {"doc_type": doc_type}
    confidence: dict[str, float] = {}

    def put(name, value, base=0.98):
        fields[name] = value
        confidence[name] = round(base * quality, 3) if value is not None else 0.0

    if doc_type == "bank_receipt":
        put("amount_toman", parse_int(_find(text, "amount")))
        put("amount_text", _find(text, "amount_text"), 0.95)
        date = _find(text, "date")
        put("date_jalali", normalize_digits(date) if date else None)
        put("time", _find(text, "time"), 0.95)
        tracking = _find(text, "tracking")
        tracking = re.sub(r"\D", "", normalize_digits(tracking)) if tracking else None
        if tracking and quality < 0.75:
            tracking = tracking[:-1]  # weak OCR drops a digit
        put("tracking_number", tracking or None)
        source = _find(text, "source")
        put("source_account_masked", mask_card(source) if source else None, 0.95)
        put("destination_name", _find(text, "destination"), 0.95)
        put("bank_name", _find(text, "bank"), 0.95)
        put("description", _find(text, "description"), 0.9)
    elif doc_type == "invoice":
        put("invoice_number", _find(text, "invoice_number"))
        put("seller_name", _find(text, "seller"), 0.95)
        put("buyer_name", _find(text, "buyer"), 0.95)
        date = _find(text, "date")
        put("issue_date_jalali", normalize_digits(date) if date else None)
        items = []
        for m in re.finditer(
                r"-\s*(.+?)\s*\|\s*(\d+)\s*\|\s*([\d,٬]+)\s*\|\s*([\d,٬]+)", text):
            items.append({
                "description": m.group(1).strip(),
                "quantity": int(m.group(2)),
                "unit_price_toman": parse_int(m.group(3)) or 0,
                "line_total_toman": parse_int(m.group(4)) or 0,
            })
        fields["items"] = items
        confidence["items"] = round(0.95 * quality, 3) if items else 0.0
        put("subtotal_toman", parse_int(_find(text, "subtotal")))
        put("tax_toman", parse_int(_find(text, "tax")), 0.95)
        put("total_toman", parse_int(_find(text, "total")))
    return doc_type, fields, confidence

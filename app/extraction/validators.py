"""Deterministic validators. Money/date/tracking checks are code, never
left to the model. Demo 10 registers its own validators the same way.
"""
from __future__ import annotations

import os
import re

from .normalize import normalize_digits, parse_jalali, words_to_amount
from .schemas import BankReceiptFields, DocTypeSpec, InvoiceFields, register

MAX_AMOUNT_TOMAN = int(os.environ.get("MAX_AMOUNT_TOMAN", "100000000000"))
# Demo "today": documents dated after this are treated as future-dated.
REFERENCE_JALALI = (1404, 12, 29)


def _amount_errors(amount: int | None, label: str = "amount_toman") -> list[str]:
    if amount is None:
        return [f"{label}_missing"]
    if amount <= 0:
        return [f"{label}_not_positive"]
    if amount > MAX_AMOUNT_TOMAN:
        return [f"{label}_above_cap"]
    return []


def _date_errors(value: str | None, label: str) -> list[str]:
    if not value:
        return [f"{label}_missing"]
    parsed = parse_jalali(value)
    if parsed is None:
        return [f"{label}_invalid_jalali"]
    if parsed > REFERENCE_JALALI:
        return [f"{label}_in_future"]
    return []


def validate_receipt(fields: dict) -> list[str]:
    errors: list[str] = []
    errors += _amount_errors(fields.get("amount_toman"))
    errors += _date_errors(fields.get("date_jalali"), "date_jalali")
    tracking = fields.get("tracking_number")
    if not tracking:
        errors.append("tracking_number_missing")
    elif not re.fullmatch(r"\d{6,20}", normalize_digits(str(tracking))):
        errors.append("tracking_number_invalid")
    amount_text = fields.get("amount_text")
    if amount_text and fields.get("amount_toman") is not None:
        words_value = words_to_amount(amount_text)
        if words_value is not None and words_value != fields["amount_toman"]:
            errors.append("amount_words_mismatch")
    masked = fields.get("source_account_masked") or ""
    if re.search(r"\d{16}", normalize_digits(masked).replace("-", "")):
        errors.append("unmasked_account_number")
    return errors


def validate_invoice(fields: dict) -> list[str]:
    errors: list[str] = []
    errors += _amount_errors(fields.get("total_toman"), "total_toman")
    errors += _date_errors(fields.get("issue_date_jalali"), "issue_date_jalali")
    if not fields.get("invoice_number"):
        errors.append("invoice_number_missing")
    items = fields.get("items") or []
    if items and fields.get("total_toman") is not None:
        lines = sum(int(i.get("line_total_toman") or 0) for i in items)
        for item in items:
            expected = int(item.get("quantity") or 0) * int(
                item.get("unit_price_toman") or 0)
            if expected != int(item.get("line_total_toman") or 0):
                errors.append("invoice_line_total_mismatch")
                break
        subtotal = fields.get("subtotal_toman")
        if subtotal is not None and lines != subtotal:
            errors.append("invoice_subtotal_mismatch")
        tax = fields.get("tax_toman") or 0
        total = fields["total_toman"]
        if total and abs((lines + tax) - total) > max(1, total * 0.01):
            errors.append("invoice_total_mismatch")
    return errors


def register_financial_doc_types() -> None:
    register(DocTypeSpec(
        name="bank_receipt",
        schema=BankReceiptFields,
        required_fields=["amount_toman", "date_jalali", "tracking_number"],
        validators=[validate_receipt],
        report_fields=["amount_toman", "date_jalali", "tracking_number",
                       "destination_name", "bank_name"],
    ))
    register(DocTypeSpec(
        name="invoice",
        schema=InvoiceFields,
        required_fields=["invoice_number", "issue_date_jalali", "total_toman"],
        validators=[validate_invoice],
        report_fields=["invoice_number", "issue_date_jalali", "total_toman",
                       "seller_name", "buyer_name"],
    ))


register_financial_doc_types()

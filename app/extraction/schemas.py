"""Extraction schemas and the document-type registry.

The registry is the extension point shared with demo 10: a new document
type registers its Pydantic schema, required fields and validators, and
the pipeline, routing, review queue and audit trail work unchanged.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from pydantic import BaseModel, Field


class BankReceiptFields(BaseModel):
    doc_type: str = "bank_receipt"
    amount_toman: int | None = None
    amount_text: str | None = None
    date_jalali: str | None = None
    time: str | None = None
    tracking_number: str | None = None
    source_account_masked: str | None = None
    destination_name: str | None = None
    bank_name: str | None = None
    description: str | None = None


class InvoiceItem(BaseModel):
    description: str
    quantity: int = 1
    unit_price_toman: int = 0
    line_total_toman: int = 0


class InvoiceFields(BaseModel):
    doc_type: str = "invoice"
    invoice_number: str | None = None
    seller_name: str | None = None
    buyer_name: str | None = None
    issue_date_jalali: str | None = None
    items: list[InvoiceItem] = Field(default_factory=list)
    subtotal_toman: int | None = None
    tax_toman: int | None = None
    total_toman: int | None = None


@dataclass
class DocTypeSpec:
    name: str
    schema: type[BaseModel]
    required_fields: list[str]
    # validators(fields_dict) -> list of validation error strings
    validators: list[Callable[[dict], list[str]]] = field(default_factory=list)
    # fields shown in exports / accuracy reports, in order
    report_fields: list[str] = field(default_factory=list)


REGISTRY: dict[str, DocTypeSpec] = {}


def register(spec: DocTypeSpec) -> DocTypeSpec:
    REGISTRY[spec.name] = spec
    return spec


def get_spec(doc_type: str) -> DocTypeSpec | None:
    return REGISTRY.get(doc_type)

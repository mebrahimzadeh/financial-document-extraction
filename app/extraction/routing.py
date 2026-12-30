"""Confidence routing, shared by all extraction demos."""
from __future__ import annotations

import os

from .schemas import get_spec

AUTO_APPROVE_THRESHOLD = float(
    os.environ.get("AUTO_APPROVE_CONFIDENCE_THRESHOLD", "0.90"))
REQUIRED_FIELD_THRESHOLD = 0.85


def route(doc_type: str, field_confidence: dict, overall_confidence: float,
          validation_errors: list[str]) -> tuple[str, str | None]:
    """Return (status, review_reason). Auto-approve only when every gate
    passes: overall >= 0.90, each required field >= 0.85, no validation
    errors, known document type."""
    spec = get_spec(doc_type)
    if spec is None or doc_type == "unknown":
        return "needs_review", "unknown_doc_type"
    if validation_errors:
        return "needs_review", "validation_failed"
    if overall_confidence < AUTO_APPROVE_THRESHOLD:
        return "needs_review", "low_confidence"
    for name in spec.required_fields:
        if float(field_confidence.get(name, 0.0)) < REQUIRED_FIELD_THRESHOLD:
            return "needs_review", "low_confidence"
    return "auto_approved", None

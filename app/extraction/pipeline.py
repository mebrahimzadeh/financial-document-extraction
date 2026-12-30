"""Extraction pipeline: provider -> schema validation -> deterministic
validators -> confidence routing -> persistence + audit.

Document-type agnostic: demo 10 registers its types and reuses this file.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import uuid
from pathlib import Path

from ..db import UPLOAD_DIR, audit, now
from . import validators as _validators  # noqa: F401  (registers doc types)
from .base import ExtractionProvider
from .mock import MockProvider
from .routing import route
from .schemas import get_spec
from .vision_llm import VisionLLMProvider


def get_provider() -> ExtractionProvider:
    if os.environ.get("EXTRACTION_PROVIDER", "mock") == "vision_llm":
        return VisionLLMProvider()
    return MockProvider()


def process_document(conn: sqlite3.Connection, file_bytes: bytes, file_name: str,
                     mime_type: str, sender_label: str,
                     source_channel: str = "whatsapp_simulator",
                     provider: ExtractionProvider | None = None) -> dict:
    provider = provider or get_provider()
    doc_id = str(uuid.uuid4())
    sha = hashlib.sha256(file_bytes).hexdigest()
    stored_name = f"{doc_id}{Path(file_name).suffix.lower() or '.png'}"
    (UPLOAD_DIR / stored_name).write_bytes(file_bytes)
    conn.execute(
        "INSERT INTO documents VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (doc_id, source_channel, sender_label, file_name, stored_name, mime_type,
         len(file_bytes), sha, "unknown", "extracting", now(), now()))
    audit(conn, doc_id, "system", "received", after={"sender_label": sender_label})

    result = provider.extract(file_bytes, mime_type, file_name)
    spec = get_spec(result.doc_type)
    fields = dict(result.fields)
    validation_errors: list[str] = []
    if spec is not None:
        try:
            fields = spec.schema.model_validate(fields).model_dump()
        except Exception as exc:  # noqa: BLE001
            validation_errors.append(f"schema_invalid: {exc.__class__.__name__}")
        for validator in spec.validators:
            validation_errors += validator(fields)
    status, reason = route(result.doc_type, result.field_confidence,
                           result.overall_confidence, validation_errors)

    conn.execute(
        "INSERT INTO extractions VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (str(uuid.uuid4()), doc_id, result.provider, result.model_name,
         result.raw_ocr_text, json.dumps(fields, ensure_ascii=False),
         json.dumps(result.field_confidence, ensure_ascii=False),
         result.overall_confidence,
         json.dumps(validation_errors, ensure_ascii=False),
         result.latency_ms, result.cost_usd, now()))
    conn.execute("UPDATE documents SET doc_type=?, status=?, updated_at=? WHERE id=?",
                 (result.doc_type, status, now(), doc_id))
    audit(conn, doc_id, "system", "status_changed",
          before={"status": "extracting"},
          after={"status": status, "reason": reason,
                 "overall_confidence": result.overall_confidence,
                 "validation_errors": validation_errors})
    if status == "needs_review":
        conn.execute("INSERT INTO review_tasks VALUES (?,?,?,?,?,?,?,?)",
                     (str(uuid.uuid4()), doc_id, reason, "pending", None, None,
                      now(), None))
    conn.commit()
    return {
        "document_id": doc_id,
        "status": status,
        "review_reason": reason,
        "doc_type": result.doc_type,
        "extraction": {
            "fields": fields,
            "field_confidence": result.field_confidence,
            "overall_confidence": result.overall_confidence,
            "validation_errors": validation_errors,
            "provider": result.provider,
            "latency_ms": result.latency_ms,
        },
    }

"""SQLite storage for local runs. docker-compose.yml provides PostgreSQL 16
with the same tables for the composed deployment; the schema below mirrors
the spec (documents, extractions, review_tasks, audit_log)."""
from __future__ import annotations

import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(os.environ.get("DEMO_DB_PATH", "data/demo.db"))
UPLOAD_DIR = Path(os.environ.get("UPLOAD_DIR", "data/uploads"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY, source_channel TEXT, sender_label TEXT,
    file_name TEXT, file_path TEXT, mime_type TEXT, file_size_bytes INTEGER,
    sha256 TEXT, doc_type TEXT, status TEXT, created_at TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS extractions (
    id TEXT PRIMARY KEY, document_id TEXT, provider TEXT, model_name TEXT,
    raw_ocr_text TEXT, fields TEXT, field_confidence TEXT,
    overall_confidence REAL, validation_errors TEXT, latency_ms INTEGER,
    cost_usd REAL, created_at TEXT
);
CREATE TABLE IF NOT EXISTS review_tasks (
    id TEXT PRIMARY KEY, document_id TEXT, reason TEXT, status TEXT,
    reviewer_label TEXT, corrected_fields TEXT, created_at TEXT, resolved_at TEXT
);
CREATE TABLE IF NOT EXISTS audit_log (
    id TEXT PRIMARY KEY, document_id TEXT, actor TEXT, action TEXT,
    before TEXT, after TEXT, created_at TEXT
);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def audit(conn: sqlite3.Connection, document_id: str, actor: str, action: str,
          before=None, after=None) -> None:
    conn.execute(
        "INSERT INTO audit_log VALUES (?,?,?,?,?,?,?)",
        (str(uuid.uuid4()), document_id, actor, action,
         json.dumps(before, ensure_ascii=False) if before is not None else None,
         json.dumps(after, ensure_ascii=False) if after is not None else None,
         now()))

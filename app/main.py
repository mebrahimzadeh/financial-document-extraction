"""Financial document extraction API.

WhatsApp simulator upload -> extraction pipeline -> confidence routing ->
human review -> Excel export + accuracy report. Synthetic demo data only;
no real WhatsApp connection.
"""
from __future__ import annotations

import io
import json
import os
import time
import uuid
from collections import defaultdict
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse
from openpyxl import Workbook

from .db import UPLOAD_DIR, audit, connect, now
from .extraction.pipeline import process_document

app = FastAPI(title="Financial Document Extraction (synthetic demo)")
MAX_UPLOAD_MB = int(os.environ.get("MAX_UPLOAD_MB", "10"))
ALLOWED = {"image/png": ".png", "image/jpeg": ".jpg", "application/pdf": ".pdf"}
STATIC = Path(__file__).parent / "static"
_hits: dict[str, list[float]] = defaultdict(list)


def _rate_limit(request: Request) -> None:
    ip = request.client.host if request.client else "unknown"
    cutoff = time.time() - 60
    _hits[ip] = [t for t in _hits[ip] if t > cutoff]
    if len(_hits[ip]) >= 30:
        raise HTTPException(429, "rate limit: 30 uploads/minute")
    _hits[ip].append(time.time())


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return (STATIC / "index.html").read_text(encoding="utf-8")


@app.get("/api/health")
def health() -> dict:
    conn = connect()
    conn.execute("SELECT 1")
    return {"status": "ok", "database": "ok",
            "provider": os.environ.get("EXTRACTION_PROVIDER", "mock"),
            "data": "Synthetic demo data"}


@app.post("/api/documents")
async def upload(request: Request, file: UploadFile = File(...),
                 sender_label: str = Form("فرستندهٔ نمونه")) -> JSONResponse:
    _rate_limit(request)
    if file.content_type not in ALLOWED:
        raise HTTPException(415, "only png/jpg/pdf documents are accepted")
    data = await file.read()
    if len(data) > MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(413, f"file larger than {MAX_UPLOAD_MB}MB")
    conn = connect()
    result = process_document(conn, data, file.filename or "document.png",
                              file.content_type, sender_label)
    result["request_id"] = str(uuid.uuid4())
    return JSONResponse(result)


@app.get("/api/samples")
def samples() -> dict:
    sample_dir = Path("data/synthetic")
    files = sorted(p.name for p in sample_dir.glob("*.png"))[:12]
    return {"samples": files, "data": "Synthetic demo data"}


@app.post("/api/samples/{name}")
def upload_sample(name: str) -> JSONResponse:
    path = Path("data/synthetic") / Path(name).name
    if not path.exists():
        raise HTTPException(404, "sample not found")
    conn = connect()
    result = process_document(conn, path.read_bytes(), path.name, "image/png",
                              "فرستندهٔ نمونه")
    result["request_id"] = str(uuid.uuid4())
    return JSONResponse(result)


def _doc_row(conn, doc_id: str):
    return conn.execute("SELECT * FROM documents WHERE id=?", (doc_id,)).fetchone()


def _latest_extraction(conn, doc_id: str) -> dict | None:
    row = conn.execute(
        "SELECT * FROM extractions WHERE document_id=? ORDER BY created_at DESC",
        (doc_id,)).fetchone()
    if not row:
        return None
    return {"fields": json.loads(row["fields"]),
            "field_confidence": json.loads(row["field_confidence"]),
            "overall_confidence": row["overall_confidence"],
            "validation_errors": json.loads(row["validation_errors"]),
            "provider": row["provider"], "latency_ms": row["latency_ms"]}


@app.get("/api/documents")
def list_documents(status: str | None = None, limit: int = 50,
                   offset: int = 0) -> dict:
    conn = connect()
    query = "SELECT * FROM documents"
    params: list = []
    if status:
        query += " WHERE status=?"
        params.append(status)
    query += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
    rows = conn.execute(query, (*params, limit, offset)).fetchall()
    return {"documents": [
        {"document_id": r["id"], "doc_type": r["doc_type"], "status": r["status"],
         "sender_label": r["sender_label"], "created_at": r["created_at"],
         "extraction": _latest_extraction(conn, r["id"])} for r in rows]}


@app.get("/api/documents/{doc_id}")
def document_detail(doc_id: str) -> dict:
    conn = connect()
    row = _doc_row(conn, doc_id)
    if not row:
        raise HTTPException(404, "document not found")
    audit_rows = conn.execute(
        "SELECT * FROM audit_log WHERE document_id=? ORDER BY created_at",
        (doc_id,)).fetchall()
    return {"document_id": row["id"], "doc_type": row["doc_type"],
            "status": row["status"], "sender_label": row["sender_label"],
            "file_url": f"/api/documents/{doc_id}/file",
            "extraction": _latest_extraction(conn, doc_id),
            "audit_trail": [
                {"actor": a["actor"], "action": a["action"],
                 "before": json.loads(a["before"]) if a["before"] else None,
                 "after": json.loads(a["after"]) if a["after"] else None,
                 "created_at": a["created_at"]} for a in audit_rows]}


@app.get("/api/documents/{doc_id}/file")
def document_file(doc_id: str) -> FileResponse:
    conn = connect()
    row = _doc_row(conn, doc_id)
    if not row:
        raise HTTPException(404, "document not found")
    return FileResponse(UPLOAD_DIR / row["file_path"], media_type=row["mime_type"])


@app.get("/api/review/queue")
def review_queue() -> dict:
    conn = connect()
    rows = conn.execute(
        "SELECT t.*, d.doc_type FROM review_tasks t JOIN documents d "
        "ON d.id=t.document_id WHERE t.status='pending' ORDER BY t.created_at"
    ).fetchall()
    return {"queue": [
        {"task_id": r["id"], "document_id": r["document_id"],
         "doc_type": r["doc_type"], "reason": r["reason"],
         "created_at": r["created_at"],
         "extraction": _latest_extraction(conn, r["document_id"])}
        for r in rows]}


@app.post("/api/review/{task_id}/approve")
async def approve(task_id: str, request: Request) -> dict:
    body = await request.json()
    conn = connect()
    task = conn.execute("SELECT * FROM review_tasks WHERE id=?", (task_id,)).fetchone()
    if not task or task["status"] != "pending":
        raise HTTPException(404, "pending review task not found")
    doc_id = task["document_id"]
    corrected = body.get("corrected_fields")
    reviewer = body.get("reviewer_label", "بازبین نمونه")
    if corrected:
        before = (_latest_extraction(conn, doc_id) or {}).get("fields", {})
        diff = {k: {"before": before.get(k), "after": v}
                for k, v in corrected.items() if before.get(k) != v}
        if diff:
            audit(conn, doc_id, "reviewer", "field_corrected", after=diff)
    conn.execute("UPDATE review_tasks SET status='approved', reviewer_label=?, "
                 "corrected_fields=?, resolved_at=? WHERE id=?",
                 (reviewer, json.dumps(corrected, ensure_ascii=False)
                  if corrected else None, now(), task_id))
    conn.execute("UPDATE documents SET status='approved', updated_at=? WHERE id=?",
                 (now(), doc_id))
    audit(conn, doc_id, "reviewer", "approved", after={"reviewer": reviewer})
    conn.commit()
    return {"document_id": doc_id, "status": "approved"}


@app.post("/api/review/{task_id}/reject")
async def reject(task_id: str, request: Request) -> dict:
    body = await request.json()
    conn = connect()
    task = conn.execute("SELECT * FROM review_tasks WHERE id=?", (task_id,)).fetchone()
    if not task or task["status"] != "pending":
        raise HTTPException(404, "pending review task not found")
    doc_id = task["document_id"]
    reviewer = body.get("reviewer_label", "بازبین نمونه")
    conn.execute("UPDATE review_tasks SET status='rejected', reviewer_label=?, "
                 "resolved_at=? WHERE id=?", (reviewer, now(), task_id))
    conn.execute("UPDATE documents SET status='rejected', updated_at=? WHERE id=?",
                 (now(), doc_id))
    audit(conn, doc_id, "reviewer", "rejected",
          after={"reviewer": reviewer, "reason": body.get("reason")})
    conn.commit()
    return {"document_id": doc_id, "status": "rejected"}


@app.get("/api/exports/approved.xlsx")
def export_approved() -> StreamingResponse:
    conn = connect()
    rows = conn.execute(
        "SELECT * FROM documents WHERE status IN ('auto_approved','approved') "
        "ORDER BY created_at").fetchall()
    wb = Workbook()
    ws = wb.active
    ws.title = "Approved documents"
    columns = ["document_id", "doc_type", "status", "amount_toman", "total_toman",
               "date_jalali", "issue_date_jalali", "tracking_number",
               "invoice_number", "destination_name", "seller_name", "bank_name"]
    ws.append(columns + ["data_label"])
    for row in rows:
        fields = (_latest_extraction(conn, row["id"]) or {}).get("fields", {})
        task = conn.execute(
            "SELECT corrected_fields FROM review_tasks WHERE document_id=? "
            "AND corrected_fields IS NOT NULL", (row["id"],)).fetchone()
        if task:
            fields = {**fields, **json.loads(task["corrected_fields"])}
        ws.append([row["id"], row["doc_type"], row["status"]]
                  + [fields.get(c) for c in columns[3:]]
                  + ["Synthetic demo data"])
    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return StreamingResponse(
        buffer,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=approved.xlsx"})


@app.get("/api/reports/accuracy")
def accuracy_report() -> dict:
    path = Path("reports/eval-report.json")
    if not path.exists():
        raise HTTPException(404, "run scripts/run_eval.py first")
    return json.loads(path.read_text(encoding="utf-8"))

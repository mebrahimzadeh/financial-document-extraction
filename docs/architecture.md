# Architecture

```
WhatsApp simulator / upload
        │  POST /api/documents
        ▼
FastAPI ──► ExtractionProvider ──► Pydantic schema validation
  │            (mock | vision LLM)        │
  │                                       ▼
  │                              Deterministic validators
  │                              (amount/words, Jalali date,
  │                               tracking, invoice totals, masking)
  │                                       │
  │                              Confidence routing
  │                          ┌────────────┴────────────┐
  │                     auto-approved            review queue
  │                                                    │ correct/approve/reject
  ▼                                                    ▼
SQLite / PostgreSQL: documents, extractions, review_tasks, audit_log
Excel export · accuracy report
```

## Shared extraction core

`app/extraction/` is deliberately document-type agnostic:

- `schemas.py` — `DocTypeSpec` registry: schema, required fields,
  validators, report fields per document type.
- `normalize.py` — Persian/Arabic digit normalization, Jalali dates, card
  masking, amount-in-words generation/parsing.
- `parser.py` — label-anchored deterministic field parser over OCR text.
- `mock.py` / `vision_llm.py` — interchangeable providers behind
  `base.ExtractionProvider`.
- `validators.py` — financial validators + registration of
  `bank_receipt` and `invoice`.
- `routing.py` — auto-approve gates (overall ≥ 0.90, required fields
  ≥ 0.85, no validation errors, known type).
- `pipeline.py` — provider → schema → validators → routing → persistence
  and audit. New document types (demo 10: engineering/contract documents)
  register a spec and reuse this pipeline, the review queue and the audit
  trail without changes.

## Decisions and reductions

- Synchronous pipeline for the MVP; the provider/pipeline interface allows
  adding a task queue later without API changes.
- SQLite for local runs, PostgreSQL 16 in Docker Compose with the same
  tables. Compose was not executed in the build environment (no Docker).
- Light RTL frontend served by FastAPI instead of a separate Next.js app;
  the three spec screens (chat simulator, review, reports) are tabs.
- Synthetic images carry a simulated OCR text layer (PNG text chunk) so
  the mock provider is deterministic offline. Uploads without that layer
  return `unknown` and route to review rather than inventing values.
- Files are stored under UUID names in `data/uploads/`; production would
  use S3/MinIO. Raw OCR text is stored for audit but never logged.

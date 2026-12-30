# Financial Document Extraction with Human Review

A WhatsApp-style financial-document pipeline: a bank receipt or invoice
arrives in chat, structured fields are extracted with per-field confidence,
deterministic validators check amount/date/tracking rules, confident
documents are auto-approved, and everything else goes to a human review
queue with a full audit trail. Approved documents export to Excel; an
accuracy report is measured on a held-out labeled set.

> **Synthetic demo data.** All 60 documents (40 bank receipts, 20 invoices),
> names, accounts and tracking numbers are fabricated (seed 42) and labeled
> as synthetic in the UI, the images and the exports. There is no real
> WhatsApp connection and no real financial data.

## What I built

- **Model** — replaceable `ExtractionProvider`: a deterministic mock
  (simulated OCR text layer + real label-anchored parser) for offline runs,
  and a `VisionLLMProvider` for any OpenAI-compatible vision API
  (env-configured, versioned prompt, one schema-repair round).
- **Data** — 60 synthetic Persian documents with ground truth: clean, noisy,
  mixed Persian/Latin digits, amount-in-words inconsistent, low quality;
  20 held out for evaluation.
- **Backend** — FastAPI pipeline: upload validation, Pydantic schemas,
  deterministic validators (amount vs amount-in-words, Jalali dates,
  tracking-number format, invoice line/subtotal/tax/total arithmetic, card
  masking), confidence routing (auto-approve only at overall ≥ 0.90, every
  required field ≥ 0.85, zero validation errors), review queue, audit log,
  Excel export, accuracy report, rate limiting.
- **Interface** — RTL Persian web UI served by FastAPI: WhatsApp simulator
  chat, review queue with low-confidence highlighting and field correction,
  reports dashboard.

The extraction core (`app/extraction/`) is document-type agnostic: a
registry maps each document type to its schema, required fields and
validators, so a new type (for example engineering/contract documents)
reuses the pipeline, routing, review queue and audit trail unchanged.

## Measured results (synthetic held-out set, mock provider)

20 held-out documents, `scripts/run_eval.py`:

| Metric | Result |
|---|---|
| Field accuracy (amount, date, tracking, total, names…) | 100% on every reported field |
| Review rate | 40% (target ≤ 35% — missed, see below) |
| Auto-approve precision | 100% (12/12 auto-approved documents fully correct) |
| Latency p50 / p95 | ~10 ms / ~50 ms (mock, local) |
| Cost per document | $0.00 (mock) |

**Honest caveats.** Perfect field accuracy is expected here and proves
contract correctness, not real-world OCR quality: the mock reads a
simulated OCR text layer embedded in the synthetic images, and the parser
is deterministic. The review rate missed its 35% target because the
held-out split deliberately contains 6 noisy and 2 inconsistent documents
out of 20 (40%); those correctly route to review. Real Persian OCR on
photographed receipts will be worse, which is exactly why low-confidence
and invalid extractions never auto-approve. The vision-LLM provider is
implemented but was not exercised with a real API key in this environment.

## Run it

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python scripts/generate_synthetic.py
.venv/bin/python scripts/run_eval.py
.venv/bin/uvicorn app.main:app --port 8000   # open http://localhost:8000
.venv/bin/python -m pytest tests -q          # 13 tests
```

Or with Docker Compose (backend + PostgreSQL 16):

```bash
docker compose up --build
```

Local runs use SQLite with the same tables; Compose provides PostgreSQL.
To use a real vision model, set `EXTRACTION_PROVIDER=vision_llm`,
`LLM_API_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL_NAME` (see `.env.example`).

## Design decisions

- Money, dates and totals are validated by deterministic code, never by
  the model. Amount-in-words is parsed back to a number and compared.
- Card/account numbers are masked (`6037-****-****-4412`) before storage
  and display; a full 16-digit number in OCR text is masked and flagged.
- Every status change and field correction is audit-logged with
  before/after values, actor and timestamp.
- Uploads without a readable OCR layer return `unknown` and route to
  review; the system never invents field values.

## Limits

- No real WhatsApp Business API, accounting-system integration, fraud
  detection or production authentication (single demo reviewer).
- Frontend is a light RTL page served by FastAPI, not Next.js.
- Compose/PostgreSQL path is defined but was not executed in the build
  environment (no Docker there); the SQLite path is fully tested.
- Demo video is prepared separately from this repository.

---
Built by Mohammad Ebrahimzadeh. AI/ML and software engineer.
I build the model, and everything it needs to reach people.

# Case study — Financial document extraction with human review

> Synthetic demo data throughout. No real WhatsApp connection, no real
> financial documents, no customer results.

## Problem

Bank receipts and invoices arrive over WhatsApp and finance teams retype
them into spreadsheets or accounting systems. A single wrong digit in the
amount, date or tracking number becomes a reconciliation error.

## What was built

A document-extraction system: model, API and review screen. A chat
simulator accepts a receipt/invoice image; an extraction provider returns
schema-validated JSON with per-field confidence; deterministic validators
check the amount against the amount in words, Jalali date validity,
tracking-number format and invoice arithmetic; confident documents are
auto-approved, the rest enter a human review queue where low-confidence
fields are highlighted, corrected and audit-logged. Approved documents
export to Excel and accuracy is reported on a held-out labeled set.

## Tools

FastAPI, Pydantic, SQLite locally / PostgreSQL 16 in Docker Compose,
openpyxl, Pillow, pytest; replaceable extraction provider (deterministic
mock offline, OpenAI-compatible vision LLM via env).

## My role

Designed and implemented the full pipeline: document-type registry,
schemas, validators, confidence routing, review UI, audit trail, synthetic
data generation and evaluation. The extraction core is document-type
agnostic so new document types reuse it unchanged.

## Result (measured, synthetic)

On 20 held-out synthetic documents with the mock provider: 100% accuracy
on every reported field, 100% auto-approve precision (12/12), 40% review
rate (above the 35% target because the split intentionally contains 30%
noisy and 10% inconsistent documents, which correctly route to review),
p95 latency ~50 ms locally, $0.00 cost per document (mock). These numbers
prove contract and guardrail behavior on synthetic data, not real-world
OCR accuracy.

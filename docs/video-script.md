# Video script (75 seconds, English captions, no voiceover)

Design system: Graphite palette, green accent for extraction work,
Newsreader/Archivo (demo design system). Seven scenes, synthetic-data
label visible in every scene; no audio, no music.

- **0:00–0:09 — Intro.** Receipts in chat, structured data out: bank
  receipts and invoices arrive as images, fields are extracted with
  per-field confidence, confident documents are approved and the rest
  reviewed. Caption notes synthetic demo data.
- **0:09–0:20 — Problem.** Paper numbers typed by hand: mistyped
  amounts/dates/tracking numbers, amount-in-words disagreeing with
  digits, no audit trail when a value changes.
- **0:20–0:31 — System.** Model · Data · Backend · Interface:
  replaceable extraction provider (mock offline), 60 synthetic Persian
  documents with ground truth, deterministic validators with confidence
  routing, RTL review queue and reports dashboard.
- **0:31–0:43 — Flow.** Extract → validate → route: receipt fields with
  confidence, validators check amount / Jalali date / tracking format,
  overall ≥ 0.90 with zero errors auto-approves to Excel.
- **0:43–0:55 — Guardrails.** Low-confidence or invalid documents go to
  human review; card numbers masked before storage and display; every
  correction audit-logged with before/after values. Unreadable means
  review — the system never invents a value.
- **0:55–1:06 — Results.** 20 held-out synthetic documents, mock
  provider: 100% field accuracy, 100% auto-approve precision (12/12),
  review rate 40% against a ≤35% target — missed, and reported as
  missed. Contract correctness, not real-world OCR quality.
- **1:06–1:15 — Outro.** Extraction with a paper trail; approved
  documents export to Excel with sources; repository link and
  synthetic-data caveat.

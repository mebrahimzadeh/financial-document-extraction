"""Run extraction over the held-out synthetic eval set and report
per-field accuracy, review rate, auto-approve precision, latency, cost.

Synthetic demo data with the mock provider: numbers prove contract and
guardrail behavior, not real-world OCR accuracy.
"""
from __future__ import annotations

import json
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.extraction import validators as _v  # noqa: F401,E402
from app.extraction.mock import MockProvider  # noqa: E402
from app.extraction.routing import route  # noqa: E402
from app.extraction.schemas import get_spec  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def run_eval(eval_dir: Path | None = None) -> dict:
    eval_dir = eval_dir or ROOT / "data" / "eval"
    provider = MockProvider()
    field_total: dict[str, int] = {}
    field_correct: dict[str, int] = {}
    review = auto = auto_correct = 0
    latencies = []
    docs = sorted(eval_dir.glob("*.json"))
    for truth_path in docs:
        truth = json.loads(truth_path.read_text(encoding="utf-8"))
        expected = truth["fields"]
        started = time.perf_counter()
        result = provider.extract((eval_dir / truth["file"]).read_bytes(),
                                  "image/png", truth["file"])
        latencies.append((time.perf_counter() - started) * 1000)
        spec = get_spec(result.doc_type)
        errors: list[str] = []
        if spec:
            for validator in spec.validators:
                errors += validator(result.fields)
        status, _reason = route(result.doc_type, result.field_confidence,
                                result.overall_confidence, errors)
        report_fields = spec.report_fields if spec else []
        doc_exact = True
        for name in report_fields:
            field_total[name] = field_total.get(name, 0) + 1
            ok = result.fields.get(name) == expected.get(name)
            field_correct[name] = field_correct.get(name, 0) + int(ok)
            doc_exact = doc_exact and ok
        if status == "needs_review":
            review += 1
        else:
            auto += 1
            auto_correct += int(doc_exact and not errors)
    n = len(docs)
    latencies.sort()
    report = {
        "documents": n,
        "provider": "mock (simulated OCR text layer + deterministic parser)",
        "data": "Synthetic demo data, held-out split, seed 42",
        "field_accuracy": {
            name: round(field_correct[name] / field_total[name], 4)
            for name in sorted(field_total)},
        "review_rate": round(review / n, 4) if n else 0,
        "auto_approved": auto,
        "auto_approve_precision": round(auto_correct / auto, 4) if auto else None,
        "latency_ms_p50": round(statistics.median(latencies), 2) if latencies else 0,
        "latency_ms_p95": round(latencies[int(len(latencies) * 0.95) - 1], 2)
        if latencies else 0,
        "cost_usd_per_document": 0.0,
    }
    return report


def main() -> None:
    report = run_eval()
    out = ROOT / "reports"
    out.mkdir(exist_ok=True)
    (out / "eval-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = ["# Evaluation report (synthetic held-out set)", "",
             f"Documents: {report['documents']} · Provider: {report['provider']}",
             "", "| Field | Accuracy |", "|---|---|"]
    lines += [f"| {k} | {v:.1%} |" for k, v in report["field_accuracy"].items()]
    lines += ["", f"Review rate: {report['review_rate']:.1%}",
              f"Auto-approve precision: {report['auto_approve_precision']}",
              f"Latency p50/p95: {report['latency_ms_p50']} / "
              f"{report['latency_ms_p95']} ms",
              "Cost per document: $0.00 (mock)"]
    (out / "eval-report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

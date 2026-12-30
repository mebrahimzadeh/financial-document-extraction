"""Extraction provider interface. Demo 10 reuses the same interface with
its own document-type registry entries."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ExtractionResult:
    doc_type: str
    fields: dict
    field_confidence: dict[str, float]
    overall_confidence: float
    raw_ocr_text: str
    provider: str
    model_name: str
    latency_ms: int = 0
    cost_usd: float | None = None
    notes: list[str] = field(default_factory=list)


class ExtractionProvider:
    name = "base"
    model_name = "base"

    def extract(self, file_bytes: bytes, mime_type: str,
                file_name: str) -> ExtractionResult:
        raise NotImplementedError

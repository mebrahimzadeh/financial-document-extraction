"""Mock provider for offline demo/tests.

Synthetic document images carry their simulated OCR text in a PNG text
chunk (written by scripts/generate_synthetic.py). The mock reads that
chunk the way an OCR engine would return text, then the real deterministic
parser extracts fields. Uploads without an OCR layer come back as
unknown/low-confidence and route to human review — the mock never invents
values for a document it cannot read.
"""
from __future__ import annotations

import io
import time

from .base import ExtractionProvider, ExtractionResult
from .parser import parse_ocr_text

OCR_CHUNK_KEY = "ocr_text"
QUALITY_CHUNK_KEY = "ocr_quality"


def read_png_text(file_bytes: bytes) -> dict[str, str]:
    try:
        from PIL import Image
        with Image.open(io.BytesIO(file_bytes)) as img:
            return dict(img.text) if hasattr(img, "text") else {}
    except Exception:
        return {}


class MockProvider(ExtractionProvider):
    name = "mock"
    model_name = "mock-ocr+parser"

    def extract(self, file_bytes: bytes, mime_type: str,
                file_name: str) -> ExtractionResult:
        started = time.perf_counter()
        chunks = read_png_text(file_bytes)
        raw_text = chunks.get(OCR_CHUNK_KEY, "")
        try:
            quality = float(chunks.get(QUALITY_CHUNK_KEY, "1.0"))
        except ValueError:
            quality = 1.0
        if raw_text:
            doc_type, fields, confidence = parse_ocr_text(raw_text, quality)
        else:
            doc_type, fields, confidence = "unknown", {"doc_type": "unknown"}, {}
        required = [v for v in confidence.values() if v > 0]
        overall = round(sum(required) / len(required), 3) if required else 0.0
        return ExtractionResult(
            doc_type=doc_type,
            fields=fields,
            field_confidence=confidence,
            overall_confidence=overall,
            raw_ocr_text=raw_text,
            provider=self.name,
            model_name=self.model_name,
            latency_ms=int((time.perf_counter() - started) * 1000),
            cost_usd=0.0,
            notes=["mock provider: simulated OCR text layer + deterministic parser"],
        )

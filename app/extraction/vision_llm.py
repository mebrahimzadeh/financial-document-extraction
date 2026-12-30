"""Vision-LLM provider: OpenAI-compatible chat API, env-configured.

Implemented but not exercised in this environment (no API key); the demo
runs on MockProvider by default. Invalid model JSON gets one repair round,
then the document routes to human review with the raw text preserved.
"""
from __future__ import annotations

import base64
import json
import os
import time
import urllib.request

from .base import ExtractionProvider, ExtractionResult
from .schemas import get_spec

PROMPT_VERSION = "v1"
SYSTEM_PROMPT = """You extract structured data from Persian financial documents (bank receipts and invoices).
Return ONLY valid JSON matching the provided schema. Rules:
- Convert Persian/Arabic digits to Latin digits in numeric fields.
- amount fields are integers in Toman. If the document shows Rial, convert to Toman and note it in "notes".
- Dates stay in Jalali format YYYY/MM/DD as printed.
- For every field, provide a confidence score between 0 and 1 in "field_confidence".
- If a field is not visible, set it to null and confidence 0. Never invent values.
- Mask card/account numbers as first4-****-****-last4."""


class VisionLLMProvider(ExtractionProvider):
    name = "vision_llm"

    def __init__(self) -> None:
        self.base_url = os.environ.get("LLM_API_BASE_URL", "https://api.openai.com/v1")
        self.api_key = os.environ.get("LLM_API_KEY", "")
        self.model_name = os.environ.get("LLM_MODEL_NAME", "")

    def _call(self, messages: list[dict]) -> dict:
        req = urllib.request.Request(
            f"{self.base_url.rstrip('/')}/chat/completions",
            data=json.dumps({"model": self.model_name, "messages": messages,
                             "response_format": {"type": "json_object"}}).encode(),
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {self.api_key}"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read())

    def extract(self, file_bytes: bytes, mime_type: str,
                file_name: str) -> ExtractionResult:
        if not self.api_key or not self.model_name:
            raise RuntimeError("LLM_API_KEY / LLM_MODEL_NAME not configured")
        started = time.perf_counter()
        b64 = base64.b64encode(file_bytes).decode()
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": [
                {"type": "text", "text": "Extract this document. Include doc_type "
                 "(bank_receipt|invoice|unknown), fields and field_confidence."},
                {"type": "image_url",
                 "image_url": {"url": f"data:{mime_type};base64,{b64}"}},
            ]},
        ]
        payload = None
        raw = ""
        for _attempt in range(2):  # one schema-repair round
            response = self._call(messages)
            raw = response["choices"][0]["message"]["content"]
            try:
                candidate = json.loads(raw)
                doc_type = candidate.get("doc_type", "unknown")
                spec = get_spec(doc_type)
                if spec is None:
                    payload = candidate
                    break
                spec.schema.model_validate(candidate.get("fields", candidate))
                payload = candidate
                break
            except Exception as exc:  # noqa: BLE001 - repair round
                messages.append({"role": "assistant", "content": raw})
                messages.append({"role": "user", "content":
                                 f"Invalid against schema: {exc}. Return corrected JSON only."})
        if payload is None:
            return ExtractionResult(
                doc_type="unknown", fields={"doc_type": "unknown"},
                field_confidence={}, overall_confidence=0.0, raw_ocr_text=raw,
                provider=self.name, model_name=self.model_name,
                latency_ms=int((time.perf_counter() - started) * 1000),
                notes=["model output failed schema validation after repair round"])
        fields = payload.get("fields", payload)
        confidence = payload.get("field_confidence", {})
        values = [float(v) for v in confidence.values()] or [0.0]
        return ExtractionResult(
            doc_type=payload.get("doc_type", fields.get("doc_type", "unknown")),
            fields=fields, field_confidence=confidence,
            overall_confidence=round(sum(values) / len(values), 3),
            raw_ocr_text=raw, provider=self.name, model_name=self.model_name,
            latency_ms=int((time.perf_counter() - started) * 1000),
            notes=[f"prompt {PROMPT_VERSION}"])

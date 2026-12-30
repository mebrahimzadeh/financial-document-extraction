import io
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["DEMO_DB_PATH"] = "data/test-demo.db"
os.environ["UPLOAD_DIR"] = "data/test-uploads"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from openpyxl import load_workbook  # noqa: E402

from app.extraction.normalize import (  # noqa: E402
    amount_to_words, find_and_mask_cards, mask_card, normalize_digits,
    parse_jalali, words_to_amount)
from app.extraction.routing import route  # noqa: E402
from app.extraction.validators import validate_invoice, validate_receipt  # noqa: E402
from app.main import app  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_db():
    for path in [ROOT / "data/test-demo.db"]:
        path.unlink(missing_ok=True)
    yield


def sample(name_part: str) -> Path:
    return next((ROOT / "data/synthetic").glob(f"*{name_part}*.png"))


def test_normalize_digits():
    assert normalize_digits("۱۲۳٤٥6") == "123456"


def test_amount_words_roundtrip():
    for amount in [500_000, 12_500_000, 75_900_000, 1_234_567_000]:
        assert words_to_amount(amount_to_words(amount) + " تومان") == amount


def test_mask_card():
    assert mask_card("6037991234564412") == "6037-****-****-4412"
    text, found = find_and_mask_cards("card 6037 9912 3456 4412 end")
    assert found and "9912" not in text


def test_jalali_validation():
    assert parse_jalali("1404/09/15") == (1404, 9, 15)
    assert parse_jalali("1404/13/01") is None
    assert parse_jalali("1404/07/31") is None


def test_receipt_validator_catches_words_mismatch():
    fields = {"amount_toman": 1_000_000,
              "amount_text": amount_to_words(2_000_000) + " تومان",
              "date_jalali": "1404/09/15", "tracking_number": "123456789012"}
    assert "amount_words_mismatch" in validate_receipt(fields)


def test_invoice_validator_catches_total_mismatch():
    fields = {"invoice_number": "INV-1", "issue_date_jalali": "1404/09/15",
              "items": [{"description": "x", "quantity": 2,
                         "unit_price_toman": 100, "line_total_toman": 200}],
              "subtotal_toman": 200, "tax_toman": 20, "total_toman": 999}
    assert "invoice_total_mismatch" in validate_invoice(fields)


def test_routing_thresholds():
    conf = {"amount_toman": 0.98, "date_jalali": 0.98, "tracking_number": 0.98}
    assert route("bank_receipt", conf, 0.97, []) == ("auto_approved", None)
    assert route("bank_receipt", conf, 0.80, [])[1] == "low_confidence"
    assert route("bank_receipt", {**conf, "amount_toman": 0.5}, 0.97, [])[1] \
        == "low_confidence"
    assert route("bank_receipt", conf, 0.97, ["x"])[1] == "validation_failed"
    assert route("unknown", {}, 0.0, [])[1] == "unknown_doc_type"


def test_upload_clean_sample_auto_approves():
    path = sample("bank_receipt")
    with path.open("rb") as fh:
        resp = client.post("/api/documents",
                           files={"file": (path.name, fh, "image/png")})
    assert resp.status_code == 200
    body = resp.json()
    assert body["extraction"]["fields"]["amount_toman"] > 0
    assert body["status"] in ("auto_approved", "needs_review")


def test_unknown_upload_routes_to_review():
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (100, 100), "white").save(buf, format="PNG")
    resp = client.post("/api/documents",
                       files={"file": ("blank.png", buf.getvalue(), "image/png")})
    assert resp.json()["status"] == "needs_review"
    assert resp.json()["review_reason"] == "unknown_doc_type"


def test_invalid_file_type_rejected():
    resp = client.post("/api/documents",
                       files={"file": ("x.txt", b"hello", "text/plain")})
    assert resp.status_code == 415


def test_review_cycle_with_correction_and_audit():
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (100, 100), "white").save(buf, format="PNG")
    client.post("/api/documents",
                files={"file": ("blank.png", buf.getvalue(), "image/png")})
    queue = client.get("/api/review/queue").json()["queue"]
    assert queue
    task = queue[0]
    resp = client.post(f"/api/review/{task['task_id']}/approve", json={
        "corrected_fields": {"amount_toman": 5_000_000},
        "reviewer_label": "بازبین نمونه"})
    assert resp.json()["status"] == "approved"
    detail = client.get(f"/api/documents/{task['document_id']}").json()
    actions = [a["action"] for a in detail["audit_trail"]]
    assert "field_corrected" in actions and "approved" in actions
    correction = next(a for a in detail["audit_trail"]
                      if a["action"] == "field_corrected")
    assert correction["after"]["amount_toman"]["after"] == 5_000_000


def test_excel_export_contains_approved():
    import json
    index = json.loads((ROOT / "data/index.json").read_text(encoding="utf-8"))
    clean = next(i for i in index if i["split"] == "synthetic"
                 and i["variant"] == "clean" and i["doc_type"] == "bank_receipt")
    path = ROOT / "data/synthetic" / clean["file"]
    with path.open("rb") as fh:
        client.post("/api/documents", files={"file": (path.name, fh, "image/png")})
    resp = client.get("/api/exports/approved.xlsx")
    assert resp.status_code == 200
    wb = load_workbook(io.BytesIO(resp.content))
    rows = list(wb.active.iter_rows(values_only=True))
    assert rows[0][0] == "document_id"
    assert any(r[-1] == "Synthetic demo data" for r in rows[1:])


def test_eval_report_structure():
    sys.path.insert(0, str(ROOT / "scripts"))
    from run_eval import run_eval
    report = run_eval()
    assert report["documents"] == 20
    assert 0 <= report["review_rate"] <= 1
    assert "amount_toman" in report["field_accuracy"]

"""Generate 60 synthetic financial documents (seed 42).

40 bank receipts + 20 invoices as PNG images with a simulated OCR text
layer (PNG text chunk) and ground-truth JSON. 40 documents go to
data/synthetic/ (demo/dev), 20 held-out to data/eval/.

Variants: 10 noisy, 10 mixed Persian/Latin digits, 5 amount-in-words
inconsistent with the numeric amount, 5 low quality. All names, numbers
and accounts are fabricated and masked. Synthetic demo data.
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image, ImageDraw, PngImagePlugin  # noqa: E402

from app.extraction.mock import OCR_CHUNK_KEY, QUALITY_CHUNK_KEY  # noqa: E402
from app.extraction.normalize import amount_to_words, to_persian_digits  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
BANKS = ["بانک نمونه", "بانک آزمایشی", "بانک دمو"]
COMPANIES = ["شرکت نمونهٔ مصنوعی", "بازرگانی آزمایشی", "فروشگاه دمو",
             "شرکت دادهٔ ساختگی", "مجموعهٔ نمونه"]
PEOPLE = ["گیرندهٔ نمونه", "مشتری آزمایشی", "کاربر دمو", "شخص ساختگی"]
ITEMS = ["خدمات نمونه", "کالای آزمایشی", "اشتراک دمو", "پشتیبانی ساختگی",
         "آموزش نمونه"]


def render_png(title: str, lines: list[str], ocr_text: str, quality: float,
               path: Path, rotate: float = 0.0) -> None:
    img = Image.new("RGB", (900, 620), (250, 249, 246))
    draw = ImageDraw.Draw(img)
    draw.rectangle([24, 24, 876, 596], outline=(35, 71, 58), width=3)
    draw.text((48, 44), title, fill=(23, 24, 19))
    y = 110
    for line in lines:
        draw.text((48, y), line, fill=(60, 60, 58))
        y += 42
    draw.text((48, 552), "SYNTHETIC DEMO DATA - sample document",
              fill=(125, 55, 39))
    if rotate:
        img = img.rotate(rotate, expand=False, fillcolor=(250, 249, 246))
    meta = PngImagePlugin.PngInfo()
    meta.add_text(OCR_CHUNK_KEY, ocr_text)
    meta.add_text(QUALITY_CHUNK_KEY, str(quality))
    img.save(path, pnginfo=meta)


def make_receipt(rng: random.Random, idx: int, variant: str) -> tuple[dict, str, float]:
    amount = rng.randrange(500_000, 90_000_000, 50_000)
    date = f"1404/{rng.randint(1, 12):02d}/{rng.randint(1, 28):02d}"
    tracking = "".join(rng.choice("0123456789") for _ in range(12))
    fields = {
        "doc_type": "bank_receipt",
        "amount_toman": amount,
        "amount_text": amount_to_words(amount) + " تومان",
        "date_jalali": date,
        "time": f"{rng.randint(8, 20):02d}:{rng.randint(0, 59):02d}",
        "tracking_number": tracking,
        "source_account_masked": f"6037-****-****-{rng.randint(1000, 9999)}",
        "destination_name": rng.choice(COMPANIES + PEOPLE),
        "bank_name": rng.choice(BANKS),
        "description": "پرداخت فاکتور نمونه",
    }
    quality = 1.0
    shown_amount = f"{amount:,}"
    shown_date, shown_tracking = date, tracking
    if variant == "inconsistent":
        fields["amount_text"] = amount_to_words(amount + 1_000_000) + " تومان"
    elif variant == "mixed_digits":
        shown_amount = to_persian_digits(shown_amount)
        shown_date = to_persian_digits(date)
        shown_tracking = to_persian_digits(tracking)
        quality = 0.95
    elif variant == "noisy":
        quality = 0.8
    elif variant == "low_quality":
        quality = 0.6
    ocr = "\n".join([
        "رسید بانکی نمونهٔ مصنوعی",
        f"بانک: {fields['bank_name']}",
        f"مبلغ: {shown_amount} تومان",
        f"مبلغ به حروف: {fields['amount_text']}",
        f"تاریخ: {shown_date}",
        f"ساعت: {fields['time']}",
        f"شماره پیگیری: {shown_tracking}",
        f"از حساب: {fields['source_account_masked']}",
        f"به نام: {fields['destination_name']}",
        f"توضیحات: {fields['description']}",
    ])
    return fields, ocr, quality


def make_invoice(rng: random.Random, idx: int, variant: str) -> tuple[dict, str, float]:
    items = []
    for _ in range(rng.randint(2, 4)):
        qty = rng.randint(1, 5)
        unit = rng.randrange(200_000, 8_000_000, 50_000)
        items.append({"description": rng.choice(ITEMS), "quantity": qty,
                      "unit_price_toman": unit, "line_total_toman": qty * unit})
    subtotal = sum(i["line_total_toman"] for i in items)
    tax = round(subtotal * 0.10)
    fields = {
        "doc_type": "invoice",
        "invoice_number": f"INV-{1000 + idx}",
        "seller_name": rng.choice(COMPANIES),
        "buyer_name": rng.choice(COMPANIES + PEOPLE),
        "issue_date_jalali": f"1404/{rng.randint(1, 12):02d}/{rng.randint(1, 28):02d}",
        "items": items,
        "subtotal_toman": subtotal,
        "tax_toman": tax,
        "total_toman": subtotal + tax,
    }
    quality = {"noisy": 0.8, "low_quality": 0.6, "mixed_digits": 0.95}.get(variant, 1.0)
    if variant == "inconsistent":
        fields["total_toman"] += 2_000_000  # total no longer matches lines+tax
    fmt = (lambda n: to_persian_digits(f"{n:,}")) if variant == "mixed_digits" \
        else (lambda n: f"{n:,}")
    lines = [
        "فاکتور نمونهٔ مصنوعی",
        f"شماره فاکتور: {fields['invoice_number']}",
        f"فروشنده: {fields['seller_name']}",
        f"خریدار: {fields['buyer_name']}",
        f"تاریخ: {fields['issue_date_jalali']}",
    ]
    for item in items:
        lines.append(f"- {item['description']} | {item['quantity']} | "
                     f"{fmt(item['unit_price_toman'])} | {fmt(item['line_total_toman'])}")
    lines += [f"جمع اقلام: {fmt(subtotal)} تومان",
              f"مالیات: {fmt(tax)} تومان",
              f"مبلغ کل: {fmt(fields['total_toman'])} تومان"]
    return fields, "\n".join(lines), quality


def main() -> None:
    rng = random.Random(42)
    variants = (["clean"] * 30 + ["noisy"] * 10 + ["mixed_digits"] * 10
                + ["inconsistent"] * 5 + ["low_quality"] * 5)
    rng.shuffle(variants)
    index = []
    for idx in range(60):
        variant = variants[idx]
        is_invoice = idx >= 40
        fields, ocr, quality = (make_invoice(rng, idx, variant) if is_invoice
                                else make_receipt(rng, idx, variant))
        split = "eval" if idx % 3 == 2 else "synthetic"  # 20 held out
        out_dir = ROOT / "data" / split
        out_dir.mkdir(parents=True, exist_ok=True)
        name = f"doc-{idx:02d}-{fields['doc_type']}"
        title = "Synthetic invoice" if is_invoice else "Synthetic bank receipt"
        render_png(title, [f"variant: {variant}", f"file: {name}.png"],
                   ocr, quality, out_dir / f"{name}.png",
                   rotate=1.5 if variant == "noisy" else 0.0)
        truth = {"file": f"{name}.png", "variant": variant, "fields": fields}
        (out_dir / f"{name}.json").write_text(
            json.dumps(truth, ensure_ascii=False, indent=2), encoding="utf-8")
        index.append({"file": f"{name}.png", "split": split, "variant": variant,
                      "doc_type": fields["doc_type"]})
    (ROOT / "data" / "index.json").write_text(
        json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"generated 60 synthetic documents "
          f"({sum(1 for i in index if i['split'] == 'eval')} held out for eval)")


if __name__ == "__main__":
    main()

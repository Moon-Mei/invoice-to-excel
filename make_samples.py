"""Generate synthetic dev invoices (digital PDF + fake scan) with known answers in data/<set>/truth.json."""
import io
import json
import random
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pypdfium2 as pdfium
from PIL import Image, ImageFilter
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

W, H = A4
VENDORS = ["Northwind Traders", "Blue Harbor Supplies", "Cedar & Pine Studio", "Orbit Logistics Ltd", "Maple Office Goods",
           "Riverstone Catering", "Summit Print Works", "Lumen Electric Co", "Quartz Data Services", "Fernway Garden Center"]
CLIENTS = ["Acme Retail", "Globex Partners", "Initech Group", "Hooli Foods"]
ITEMS = ["Consulting", "Paper A4", "Delivery", "Maintenance", "Design work", "Cables", "Coffee beans", "Printing"]


def money(value, style):
    text = f"{value:,.2f}"
    if style == "eu":
        text = text.translate(str.maketrans(",.", ".,"))
    return {"usd": f"${text}", "eu": f"{text} EUR", "plain": text}[style]


def invoice(rng):
    cents = [rng.randint(500, 90000) for _ in range(rng.randint(2, 7))]
    subtotal = sum(cents) / 100
    tax = round(subtotal * rng.choice([0.05, 0.08, 0.1, 0.2]), 2)
    total = round(subtotal + tax, 2)
    wrong = rng.random() < 0.1
    if wrong:
        total = round(total + rng.choice([1, 10, -5, 100]), 2)
    return {"invoice_number": f"{rng.choice(['INV', 'A', 'SI'])}-{rng.randint(1000, 999999)}",
            "date": date(2025, 1, 1) + timedelta(rng.randint(0, 700)),
            "vendor": rng.choice(VENDORS), "subtotal": subtotal, "tax": tax, "total": total,
            "lines": [(rng.choice(ITEMS), c / 100) for c in cents], "client": rng.choice(CLIENTS), "should_flag": wrong}


# (number label, date label, subtotal, tax, total, date format, money style, font, value placement)
LAYOUTS = [
    ("Invoice Number:", "Invoice Date:", "Subtotal", "Tax (10%)", "Total", "%Y-%m-%d", "usd", "Helvetica", "right"),
    ("Invoice No.", "Date of Issue", "Sub Total", "VAT", "Amount Due", "%d %B %Y", "eu", "Times-Roman", "right"),
    ("Invoice #", "Date", "Net Amount", "Sales Tax", "Grand Total", "%B %d, %Y", "plain", "Courier", "right"),
    ("INVOICE NO", "ISSUE DATE", "SUBTOTAL", "GST", "TOTAL DUE", "%d-%b-%Y", "usd", "Helvetica", "below"),
    ("Bill No:", "Bill Date:", "Net Total", "Tax Amount", "Total Payable", "%d/%m/%Y", "plain", "Helvetica", "inline"),
    ("Reference No", "Issued on", "Amount before tax", "VAT Amount", "Balance Due", "%Y/%m/%d", "eu", "Times-Roman", "inline"),
]


def draw(inv, layout_index):
    number_l, date_l, sub_l, tax_l, total_l, date_fmt, style, font, place = LAYOUTS[layout_index]
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)

    def text(x, y, s, size=11, right=False):
        c.setFont(font, size)
        (c.drawRightString if right else c.drawString)(x, H - y, s)

    text(50, 60, inv["vendor"], 20)
    text(50, 80, "14 Market Street, Springfield")
    text(W - 50, 60, "INVOICE", 16, right=True)
    header = [(number_l, inv["invoice_number"]), (date_l, inv["date"].strftime(date_fmt))]
    for i, (label, value) in enumerate(header):
        if place == "below":
            text(330 + i * 130, 110, label, 9)
            text(330 + i * 130, 125, value)
        elif place == "inline":
            text(330, 110 + i * 18, f"{label} {value}")
        else:
            text(300, 110 + i * 18, label)
            text(W - 50, 110 + i * 18, value, right=True)
    text(50, 180, "Bill To:")
    text(50, 196, inv["client"])
    text(50, 212, "Due Date: " + (inv["date"] + timedelta(30)).strftime(date_fmt))
    y = 250
    text(50, y, "Description")
    text(W - 50, y, "Amount", right=True)
    for name, amount in inv["lines"]:
        y += 18
        text(50, y, name)
        text(W - 50, y, money(amount, style), right=True)
    if layout_index == 2:  # totals on a second page
        c.showPage()
        y = 40
    y += 40
    for label, key in ((sub_l, "subtotal"), (tax_l, "tax"), (total_l, "total")):
        value = money(inv[key], style)
        if place == "inline":
            text(330, y, f"{label}: {value}")
        else:
            text(330, y, label)
            text(W - 50, y, value, right=True)
        y += 20
    text(50, y + 50, "Thank you for your business.")
    c.save()
    return buf.getvalue()


def scan(pdf_bytes, rng):
    """All pages stacked into one tilted, blurred, noisy JPEG-like PDF."""
    pages = [p.render(scale=150 / 72).to_pil().convert("L") for p in pdfium.PdfDocument(pdf_bytes)]
    noise = np.random.default_rng(rng.randint(0, 2**31))
    out = []
    for img in pages:
        img = img.rotate(rng.uniform(-0.7, 0.7), fillcolor=255, resample=Image.BICUBIC).filter(ImageFilter.GaussianBlur(0.6))
        arr = np.clip(np.asarray(img, float) + noise.normal(0, 6, img.size[::-1]), 0, 255).astype(np.uint8)
        jpg = io.BytesIO()
        Image.fromarray(arr).save(jpg, "JPEG", quality=70)
        out.append(Image.open(jpg))
    pdf = io.BytesIO()
    out[0].save(pdf, "PDF", save_all=True, append_images=out[1:], resolution=150)
    return pdf.getvalue()


def build(name, draw_fn, layouts, per_layout, seed):
    rng = random.Random(seed)
    folder = Path(__file__).parent / "data" / name
    folder.mkdir(parents=True, exist_ok=True)
    truth = {}
    for layout in range(layouts):
        for i in range(per_layout):
            inv = invoice(rng)
            pdf = draw_fn(inv, layout)
            answer = {k: inv[k] for k in ("invoice_number", "vendor", "should_flag")}
            answer["date"] = inv["date"].isoformat()
            answer.update({k: f"{inv[k]:.2f}" for k in ("subtotal", "tax", "total")})
            for kind, content in (("digital", pdf), ("scan", scan(pdf, rng))):
                filename = f"l{layout}_{i:02}_{kind}.pdf"
                (folder / filename).write_bytes(content)
                truth[filename] = answer
    (folder / "truth.json").write_text(json.dumps(truth, indent=1), encoding="utf-8")
    print(f"{len(truth)} files in data/{name}")


if __name__ == "__main__":
    build("dev", draw, len(LAYOUTS), 10, seed=1)

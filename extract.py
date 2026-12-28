"""Read invoice PDFs/images into six fields and export them to Excel."""
import io
import re
import unicodedata
from datetime import date
from decimal import Decimal
from functools import lru_cache

import numpy as np
import pdfplumber
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from PIL import Image

FIELDS = ["invoice_number", "date", "vendor", "subtotal", "tax", "total"]
MONEY = ("subtotal", "tax", "total")

# Earlier in a list = preferred.
LABELS = {
    "invoice_number": ["invoice number", "invoice no", "invoice #", "invoice num", "inv no", "bill no", "bill number", "invoice id", "invoice ref", "reference no", "reference number", "document number", "document no"],
    "date": ["invoice date", "date of issue", "issue date", "issued on", "bill date", "billing date", "date"],
    "subtotal": ["subtotal", "sub total", "net amount", "net total", "amount before tax", "total before tax", "total excl vat", "total excl tax", "total excluding vat", "total excluding tax", "sum of items"],
    "tax": ["sales tax", "tax amount", "vat amount", "vat", "gst", "tax"],
    "total": ["total amount due", "amount due", "grand total", "balance due", "total due", "total payable", "amount payable", "total incl vat", "total incl tax", "total including vat", "total including tax", "invoice total", "total"],
}
# Text that contains a label word but is something else.
NOT_LABELS = ["due date", "date due", "tax id", "vat no", "vat number", "vat id", "vat reg", "tax number", "gst no", "tax invoice"]


@lru_cache(maxsize=1)
def _ocr():
    from rapidocr_onnxruntime import RapidOCR
    return RapidOCR()


def _ocr_segments(img):
    # A numpy array, never a path: OpenCV cannot open non-ASCII paths on Windows.
    pixels = np.array(img.convert("RGB"))[:, :, ::-1]
    result, _ = _ocr()(pixels, return_word_box=True)
    segs = []
    for box, text, _score, *extra in result or []:
        xs, ys = [p[0] for p in box], [p[1] for p in box]
        x0, top, x1, bottom = int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys))
        if len(extra) >= 2:
            text = _respace(pixels[max(top, 0):bottom, max(x0, 0):x1, 1], max(x0, 0), extra[0], extra[1])
        segs.append((text.strip(), x0, top, x1, bottom))
    return segs


def _respace(line, left, char_boxes, chars):
    # The model drops spaces in Latin text, so find them as blank columns in the line image.
    ink = (line < (int(line.min()) + int(line.max())) / 2).any(axis=0)
    cols = np.flatnonzero(ink)
    wide = np.flatnonzero(np.diff(cols) > line.shape[0] * 0.28)
    gaps = [left + (cols[i] + cols[i + 1]) / 2 for i in wide]
    centres = [(b[0][0] + b[1][0]) / 2 for b in char_boxes]
    breaks = {next((i for i, c in enumerate(centres) if c > g), 0) for g in gaps}
    numeric = "0123456789.,-/$"  # narrow digits leave wide gaps; never split a number
    return "".join((" " if i and i in breaks and not (ch in numeric and chars[i - 1] in numeric) else "") + ch
                   for i, ch in enumerate(chars))


def _pdf_segments(page):
    words = sorted(page.extract_words(), key=lambda w: (round(w["top"] / 3), w["x0"]))
    segs = []
    for w in words:
        if segs:
            text, x0, top, x1, bottom = segs[-1]
            if abs(w["top"] - top) < 3 and 0 <= w["x0"] - x1 < (bottom - top) * 0.8:
                segs[-1] = (f"{text} {w['text']}", x0, top, w["x1"], max(bottom, w["bottom"]))
                continue
        segs.append((w["text"], w["x0"], w["top"], w["x1"], w["bottom"]))
    return segs


def pages(data, filename):
    """Return one list of (text, x0, top, x1, bottom) per page."""
    if not filename.lower().endswith(".pdf"):
        return [_ocr_segments(Image.open(io.BytesIO(data)))]
    out = []
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        for page in pdf.pages:
            if len(page.chars) < 20:
                out.append(_ocr_segments(page.to_image(resolution=200).original))
            else:
                out.append(_pdf_segments(page))
    return out


def parse_amount(text):
    text = re.sub(r"\d+([.,]\d+)?\s*%", " ", text)
    # Formats outside these (1,234.5) give None rather than a wrong number.
    found = list(re.finditer(r"(?<![\d.,])(?:\d{1,3}(?:[,. ]\d{3})+|\d+)(?:[.,]\d{2})?(?![.,]?\d)", text))
    if not found:
        return None
    before = text[:found[-1].start()]
    negative = re.search(r"(-|\()\s*(?:[$€£]|USD|EUR|GBP)?\s*$", before)  # credit notes
    raw = found[-1][0].replace(" ", "")
    cents = re.search(r"[.,](\d{2})$", raw)
    whole = re.sub(r"[.,]", "", raw[:-3] if cents else raw)
    value = Decimal(f"{whole}.{cents.group(1) if cents else '00'}")
    return -value if negative else value


MONTHS = {m: i for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}


def parse_date(text):
    """Return (date, ambiguous) or None."""
    t = text.lower()
    ambiguous = False
    if m := re.search(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", t):
        y, mo, d = map(int, m.groups())
    elif m := re.search(r"(?<!\d)(\d{1,2})[\s-]*([a-z]{3})[a-z]*\.?[\s,-]*(\d{4})", t):
        d, mo, y = int(m[1]), MONTHS.get(m[2]), int(m[3])
    elif m := re.search(r"([a-z]{3})[a-z]*\.?\s*(\d{1,2})(?:st|nd|rd|th)?[\s,.]*(\d{4})", t):
        mo, d, y = MONTHS.get(m[1]), int(m[2]), int(m[3])
    elif m := re.search(r"(?<!\d)(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})", t):
        a, b, y = map(int, m.groups())
        mo, d = (b, a) if a > 12 else (a, b)
        ambiguous = a <= 12 and b <= 12 and a != b
    else:
        return None
    try:
        return date(y, mo, d), ambiguous
    except (TypeError, ValueError):
        return None


def parse_number(text):
    if re.search(r"\$|€|£|\d[.,]\d{2}(?!\d)", text):
        return None  # money next to the label is not its number
    for token in re.findall(r"[A-Za-z0-9][A-Za-z0-9\-/_.]*", text):
        if len(token) >= 3 and any(c.isdigit() for c in token):
            return token.rstrip(".")
    return None


PARSERS = {"invoice_number": parse_number, "date": parse_date,
           "subtotal": parse_amount, "tax": parse_amount, "total": parse_amount}


def _squash(text):
    return re.sub(r"[\s.:]+", "", text.lower())


def _find_label(text):
    """Return (field, label, rest_of_text) for the label that starts this segment."""
    text = re.sub(r"^[^/:\d]{0,20}/\s*(?=(invoice|bill)\b)", "", text, flags=re.IGNORECASE)  # "Our ref / Invoice #"
    squashed = _squash(text)  # OCR often drops the spaces inside labels
    if any(squashed.startswith(_squash(n)) for n in NOT_LABELS):
        return None
    for label, field in sorted(((l, f) for f, ls in LABELS.items() for l in ls), key=lambda p: -len(p[0])):
        pattern = r"\W*" + r"[\s.]*".join(re.escape(c) for c in _squash(label))
        if not (m := re.match(pattern, text, re.IGNORECASE)):
            continue
        rest = text[m.end():]
        if rest[:1].isalpha() and not re.match(r"(usd|eur|gbp)\b", rest, re.IGNORECASE):
            return None  # "Totally", "Dated"
        rest = re.sub(r"^\s*\([^)]*\)", "", rest).lstrip(" :#.-")
        # "Total items: 3" is not the total.
        if field in MONEY and re.match(r"(?!usd|eur|gbp)[A-Za-z]{4,}", rest, re.IGNORECASE):
            return None
        return field, label, rest
    return None


def _value_near(seg, segs, parse):
    _, x0, top, x1, bottom = seg
    h = bottom - top
    right = sorted((s for s in segs if s[1] >= x1 - 2 and min(s[4], bottom) - max(s[2], top) > h * 0.4),
                   key=lambda s: s[1])
    below = sorted((s for s in segs if -h * 0.3 <= s[2] - bottom < h * 2.5 and min(s[3], x1) - max(s[1], x0) > 0),
                   key=lambda s: s[2])
    for s in right[:2] + below[:1]:
        if not _find_label(s[0]) and (value := parse(s[0])) is not None:
            return value
    return None


def _vendor(segs):
    for seg in segs:
        if m := re.match(r"\s*(from|seller|vendor|supplier|sold by)\b\s*:?\s*(.*)", seg[0], re.IGNORECASE):
            if m[2]:
                return m[2].strip()
            _, x0, top, x1, _bottom = seg
            below = sorted((s for s in segs if s[2] > top and min(s[3], x1 + 80) - max(s[1], x0) > 0), key=lambda s: s[2])
            if below:
                return below[0][0]
    bill_to = [s for s in segs if re.match(r"\s*(bill(ed)?\s*to|ship\s*to|customer|client|buyer)\b", s[0], re.IGNORECASE)]
    page_bottom = max((s[4] for s in segs), default=0)

    def usable(s):
        text, x0, top = s[0], s[1], s[2]
        return (top < page_bottom / 2 and len(re.findall(r"[A-Za-z]", text)) >= 3
                and not _find_label(text) and parse_date(text) is None
                and not re.match(r"\s*(tax\s*)?invoice\b|\s*receipt\b|\s*statement|\s*(bill(ed)?|ship)\s*to|\s*page\b", text, re.IGNORECASE)
                and not any(0 <= top - b[2] < (b[4] - b[2]) * 6 and abs(x0 - b[1]) < 60 for b in bill_to))

    candidates = [s for s in segs if usable(s)]
    if not candidates:
        return None
    # Tallest text wins; OCR heights jitter, so compare in coarse buckets.
    tallest = max(s[4] - s[2] for s in candidates)
    return min((s for s in candidates if s[4] - s[2] > tallest * 0.8), key=lambda s: s[2])[0]


def fields_from_pages(page_list):
    found = {f: [] for f in LABELS}  # (label rank, page, top, value)
    for p, segs in enumerate(page_list):
        for seg in segs:
            if not (hit := _find_label(seg[0])):
                continue
            field, label, rest = hit
            parse = PARSERS[field]
            value = parse(rest) if rest else None
            if value is None:
                value = _value_near(seg, segs, parse)
            if value is not None:
                found[field].append((LABELS[field].index(label), p, seg[2], value))
    row = dict.fromkeys(FIELDS)
    reasons = []
    for field, hits in found.items():
        if hits:
            # Money: the last occurrence of the best label. Header fields: the first.
            sign = -1 if field in MONEY else 1
            row[field] = min(hits, key=lambda h: (h[0], sign * h[1], sign * h[2]))[3]
    if row["date"]:
        row["date"], ambiguous = row["date"]
        if ambiguous:
            reasons.append("ambiguous date (read as month/day)")
    row["vendor"] = _vendor(page_list[0]) if page_list else None
    return row, reasons


def check(row, reasons):
    missing = [f for f in FIELDS if row[f] is None]
    if missing:
        reasons.append("missing: " + ", ".join(missing))
    subtotal, tax, total = (row[f] for f in MONEY)
    if None not in (subtotal, tax, total) and abs(subtotal + tax - total) > Decimal("0.01"):
        reasons.append(f"subtotal + tax = {subtotal + tax}, but total = {total}")
    return "; ".join(reasons)


def extract(data, filename):
    try:
        row, reasons = fields_from_pages(pages(data, filename))
        reason = check(row, reasons)
    except Exception as e:  # one bad upload must not stop the batch
        row, reason = dict.fromkeys(FIELDS), f"could not read file ({type(e).__name__})"
    return {"file": unicodedata.normalize("NFC", filename), **row, "status": "CHECK" if reason else "OK", "reason": reason}


def to_excel(rows):
    wb = Workbook()
    ws = wb.active
    ws.title = "invoices"
    columns = ["file", *FIELDS, "status", "reason"]
    ws.append(columns)
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for row in rows:
        ws.append([float(row[c]) if isinstance(row[c], Decimal) else row[c] for c in columns])
        for cell in ws[ws.max_row]:
            if isinstance(cell.value, str):
                cell.data_type = "s"  # text from a document must never run as a formula
            elif isinstance(cell.value, float):
                cell.number_format = "#,##0.00"
            elif isinstance(cell.value, date):
                cell.number_format = "yyyy-mm-dd"
            if row["status"] == "CHECK":
                cell.fill = PatternFill("solid", fgColor="FFE699")
    for letter, width in zip("ABCDEFGHI", [30, 18, 12, 28, 12, 10, 12, 8, 60]):
        ws.column_dimensions[letter].width = width
    ws.freeze_panes = "A2"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()

"""Blind holdout set: four invoice layouts the extractor was not tuned on."""
from io import BytesIO

from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen import canvas

from make_samples import build

W, H = A4


def text(c, x, y, s, size=10, bold=False, align="l", width=None):
    font = "Helvetica-Bold" if bold else "Helvetica"
    s = str(s)
    if width:  # shrink rather than overlap the next column
        while size > 5 and c.stringWidth(s, font, size) > width:
            size -= 0.5
    c.setFont(font, size)
    {"l": c.drawString, "r": c.drawRightString, "c": c.drawCentredString}[align](x, y, s)


def rows(c, lines, y, x_name, x_amt, fmt, step=17):
    for name, amount in lines:
        parts = simpleSplit(name, "Helvetica", 10, x_amt - x_name - 100)
        for i, part in enumerate(parts):
            text(c, x_name, y - 12 * i, part)
        text(c, x_amt, y, fmt(amount), align="r")
        y -= step + 12 * (len(parts) - 1)
    return y


def boxed_summary(c, inv):
    """Centred letterhead, meta strip, boxed summary table bottom right."""
    money = lambda v: f"${v:,.2f}"
    d = inv["date"]
    text(c, W / 2, H - 60, inv["vendor"], 20, True, "c", W - 80)
    text(c, W / 2, H - 80, "TAX INVOICE", 11, align="c")
    c.line(40, H - 94, W - 40, H - 94)
    for x, label, value in ((40, "Invoice No.", inv["invoice_number"]),
                            (230, "Invoice Date", f"{d.day} {d:%B %Y}"),
                            (400, "Bill To", inv["client"])):
        text(c, x, H - 116, label, 9, True)
        text(c, x, H - 132, value, width=150)
    text(c, 40, H - 175, "Description", bold=True)
    text(c, W - 40, H - 175, "Amount", bold=True, align="r")
    c.line(40, H - 182, W - 40, H - 182)
    y = rows(c, inv["lines"], H - 200, 40, W - 40, money) - 20
    for i, (label, key) in enumerate((("Subtotal", "subtotal"), ("Sales Tax", "tax"), ("Total Due", "total"))):
        top = y - 24 * i
        c.rect(315, top - 24, 115, 24)
        c.rect(430, top - 24, 125, 24)
        text(c, 323, top - 16, label, bold=key == "total")
        text(c, 547, top - 16, money(inv[key]), bold=key == "total", align="r")


def left_header(c, inv):
    """Vendor top left, meta block top right, totals on the left."""
    money = lambda v: f"GBP {v:,.2f}"
    d = inv["date"]
    text(c, 45, H - 60, inv["vendor"], 16, True, width=270)
    text(c, 45, H - 78, "Accounts Department", 9)
    text(c, W - 45, H - 58, "INVOICE", 24, True, "r")
    for i, (label, value) in enumerate((("Our Ref / Invoice #:", inv["invoice_number"]),
                                        ("Date of Issue:", f"{d:%d-%b-%Y}"))):
        text(c, 340, H - 90 - 18 * i, label)
        text(c, W - 45, H - 90 - 18 * i, value, align="r", width=W - 385 - 80)
    text(c, 45, H - 135, "Customer:", bold=True)
    text(c, 45, H - 150, inv["client"])
    c.setFillGray(0.9)
    c.rect(45, H - 195, W - 90, 20, stroke=0, fill=1)
    c.setFillGray(0)
    text(c, 52, H - 189, "Item", bold=True)
    text(c, W - 52, H - 189, "Line Total", bold=True, align="r")
    y = rows(c, inv["lines"], H - 213, 52, W - 52, money) - 8
    c.line(45, y, W - 45, y)
    for label, key, size in (("Net Amount", "subtotal", 10), ("VAT", "tax", 10), ("Amount Payable", "total", 13)):
        y -= 22
        text(c, 45, y, label, size, key == "total")
        text(c, 270, y, money(inv[key]), size, key == "total", "r")
    text(c, 45, y - 50, "Payment terms: 30 days from date of issue.", 9)


def meta_first(c, inv):
    """Meta block above the vendor, ruled table, totals as table footer."""
    money = lambda v: f"{v:,.2f}"
    d = inv["date"]
    c.rect(40, H - 100, W - 80, 60)
    for i, (label, value) in enumerate((("Document Number", inv["invoice_number"]),
                                        ("Billing Date", f"{d:%Y/%m/%d}"),
                                        ("Currency", "EUR"))):
        x = 55 + 180 * i
        text(c, x, H - 62, label, 8)
        text(c, x, H - 82, value, 12, True, width=160)
    text(c, 40, H - 140, "From", 8)
    text(c, 40, H - 158, inv["vendor"], 15, True, width=300)
    text(c, 370, H - 140, "Sold to", 8)
    text(c, 370, H - 158, inv["client"], 11, width=185)
    top = H - 200
    text(c, 48, top, "Service provided", bold=True)
    text(c, W - 48, top, "Charge (EUR)", bold=True, align="r")
    c.line(40, top - 8, W - 40, top - 8)
    y = rows(c, inv["lines"], top - 26, 48, W - 48, money, 19)
    c.line(40, y + 6, W - 40, y + 6)
    for label, key in (("Total excl. VAT", "subtotal"), ("VAT amount", "tax"), ("Total incl. VAT", "total")):
        y -= 14
        text(c, 425, y, label, bold=key == "total", align="r")
        text(c, W - 48, y, money(inv[key]), bold=key == "total", align="r")
        y -= 8
        c.line(300, y, W - 40, y)
    c.rect(40, y, W - 80, top + 16 - y)


def sidebar(c, inv):
    """Grey left sidebar with vendor and meta; headline amount at top of body."""
    money = lambda v: f"US$ {v:,.2f}"
    d = inv["date"]
    c.setFillGray(0.92)
    c.rect(0, 0, 180, H, stroke=0, fill=1)
    c.setFillGray(0)
    y = H - 60
    for part in simpleSplit(inv["vendor"], "Helvetica-Bold", 14, 150):
        text(c, 20, y, part, 14, True, width=150)
        y -= 18
    y -= 30
    for label, value in (("BILL NUMBER", inv["invoice_number"]),
                         ("ISSUED ON", f"{d:%b} {d.day}, {d.year}"),
                         ("PREPARED FOR", inv["client"])):
        text(c, 20, y, label, 8, True)
        text(c, 20, y - 15, value, 10, width=150)
        y -= 46
    text(c, 205, H - 60, "Statement of charges", 18, True)
    text(c, 205, H - 100, "Balance Due", 9)
    text(c, 205, H - 124, money(inv["total"]), 22, True)
    text(c, 205, H - 165, "Details", bold=True)
    c.line(205, H - 172, W - 35, H - 172)
    y = rows(c, inv["lines"], H - 190, 205, W - 35, money)
    c.line(205, y + 4, W - 35, y + 4)
    for label, key in (("Sum of items", "subtotal"), ("GST", "tax"), ("Grand Total", "total")):
        y -= 20
        text(c, 350, y, label, bold=key == "total")
        text(c, W - 35, y, money(inv[key]), bold=key == "total", align="r")


LAYOUTS = (boxed_summary, left_header, meta_first, sidebar)


def draw(inv, layout_index) -> bytes:
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    LAYOUTS[layout_index % len(LAYOUTS)](c, inv)
    c.save()
    return buf.getvalue()


if __name__ == "__main__":
    build("holdout", draw, 4, 15, seed=2)  # was held-out run 1, now tuning data

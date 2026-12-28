"""Blind holdout layouts for the invoice reader."""
import io

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from make_samples import build

W, H = A4


def money(x, sym="$"):
    return f"{sym}{x:,.2f}"


def put(c, x, y, s, size=10, bold=False, right=False, font="Helvetica"):
    if bold:
        font = {"Helvetica": "Helvetica-Bold", "Times-Roman": "Times-Bold", "Courier": "Courier-Bold"}[font]
    c.setFont(font, size)
    (c.drawRightString if right else c.drawString)(x, y, str(s))


def freelancer(c, inv):
    f = "Times-Roman"
    put(c, 60, H - 80, inv["vendor"], 22, True, font=f)
    put(c, 60, H - 98, "Independent design & consulting", 10, font=f)
    c.line(60, H - 112, W - 60, H - 112)
    put(c, 60, H - 140, "INVOICE", 16, True, font=f)
    put(c, 60, H - 160, f"Invoice No: {inv['invoice_number']}", 11, font=f)
    put(c, 60, H - 176, f"Date: {inv['date'].day} {inv['date']:%B %Y}", 11, font=f)
    put(c, 340, H - 140, "Billed to", 11, True, font=f)
    put(c, 340, H - 158, inv["client"], 11, font=f)
    y = H - 230
    put(c, 60, y, "Work performed", 11, True, font=f)
    put(c, W - 60, y, "Fee", 11, True, True, f)
    c.line(60, y - 6, W - 60, y - 6)
    for name, amt in inv["lines"]:
        y -= 22
        put(c, 60, y, name, 11, font=f)
        put(c, W - 60, y, money(amt), 11, right=True, font=f)
    y -= 14
    c.line(320, y, W - 60, y)
    for label, key in (("Subtotal", "subtotal"), ("Sales tax", "tax"), ("Total due", "total")):
        y -= 20
        put(c, 330, y, label, 12, key == "total", font=f)
        put(c, W - 60, y, money(inv[key]), 12, key == "total", True, f)
    put(c, 60, 80, "Thank you - it was a pleasure working with you. Payment within 14 days, please.", 10, font=f)


def utility(c, inv):
    c.setFillGray(0.2)
    c.rect(0, H - 90, W, 90, fill=1, stroke=0)
    c.setFillGray(1)
    put(c, 40, H - 50, inv["vendor"], 20, True)
    put(c, 40, H - 70, "Your utility bill")
    c.setFillGray(0)
    put(c, 40, H - 125, "Customer", 9)
    put(c, 40, H - 140, inv["client"], 11, True)
    # summary box, top right
    c.rect(330, H - 230, 225, 120)
    put(c, 342, H - 130, "Amount you owe", 10)
    put(c, 342, H - 160, money(inv["total"]), 24, True)
    put(c, 342, H - 190, "Bill reference:", 9)
    put(c, 543, H - 190, inv["invoice_number"], 9, True, True)
    put(c, 342, H - 208, "Bill issued on:", 9)
    put(c, 543, H - 208, f"{inv['date']:%d %b %Y}", 9, True, True)
    y = H - 270
    put(c, 40, y, "Charges this period", 13, True)
    for name, amt in inv["lines"]:
        y -= 22
        put(c, 40, y, name)
        put(c, 555, y, money(amt), right=True)
        c.setStrokeGray(0.8)
        c.line(40, y - 7, 555, y - 7)
        c.setStrokeGray(0)
    for label, key in (("Charges before tax", "subtotal"), ("VAT", "tax"), ("Total amount of this bill", "total")):
        y -= 24
        put(c, 40, y, label, 11, key == "total")
        put(c, 555, y, money(inv[key]), 11, key == "total", True)
    c.setDash(4, 3)
    c.line(30, 150, W - 30, 150)
    c.setDash()
    put(c, 40, 125, "Payment slip - please return with your payment", 10, True)
    put(c, 40, 105, f"Reference: {inv['invoice_number']}")
    put(c, 555, 105, f"Amount you owe: {money(inv['total'])}", right=True)


def wholesaler(c, inv):
    f = "Courier"
    put(c, 30, H - 45, inv["vendor"].upper(), 14, True, font=f)
    put(c, 30, H - 60, "WHOLESALE & DISTRIBUTION", 9, font=f)
    put(c, 565, H - 45, "TAX INVOICE", 16, True, True, f)
    # header grid
    top = H - 80
    c.rect(30, top - 45, 535, 45)
    for x, label, val in ((36, "DOCUMENT #", inv["invoice_number"]),
                          (216, "INVOICE DATE", inv["date"].isoformat()),
                          (396, "TERMS", "NET 30")):
        put(c, x, top - 16, label, 8, font=f)
        put(c, x, top - 34, val, 11, True, font=f)
    c.line(210, top, 210, top - 45)
    c.line(390, top, 390, top - 45)
    put(c, 30, top - 70, "SOLD TO:", 9, True, font=f)
    put(c, 100, top - 70, inv["client"], 10, font=f)
    y = top - 105
    put(c, 30, y, "ITEM", 9, True, font=f)
    put(c, 70, y, "DESCRIPTION", 9, True, font=f)
    put(c, 565, y, "EXTENDED", 9, True, True, f)
    c.line(30, y - 5, 565, y - 5)
    for i, (name, amt) in enumerate(inv["lines"], 1):
        y -= 18
        put(c, 30, y, f"{i:03d}", 9, font=f)
        put(c, 70, y, name, 9, font=f)
        put(c, 565, y, f"{amt:,.2f}", 9, right=True, font=f)
    y -= 10
    c.line(30, y, 565, y)
    for label, key in (("MERCHANDISE TOTAL", "subtotal"), ("GST", "tax"), ("INVOICE TOTAL (USD)", "total")):
        y -= 18
        put(c, 440, y, label, 10, key == "total", True, f)
        put(c, 565, y, f"{inv[key]:,.2f}", 10, key == "total", True, f)
    put(c, 30, 60, "Goods remain our property until paid in full. Received by: ______________", 8, font=f)


def hosting(c, inv):
    put(c, 40, H - 55, inv["vendor"], 18, True)
    put(c, 555, H - 55, f"Invoice #{inv['invoice_number']}", 14, True, True)
    put(c, 555, H - 74, f"Invoice Date: {inv['date']:%B} {inv['date'].day}, {inv['date'].year}", right=True)
    put(c, 555, H - 90, "Status: UNPAID", right=True)
    put(c, 40, H - 120, "Invoiced To", 10, True)
    put(c, 40, H - 136, inv["client"])
    y = H - 180

    def row(label, value, bold=False, fill=None):
        nonlocal y
        c.setFillGray(fill if fill else 1)
        c.rect(40, y - 7, 515, 22, fill=1)
        c.line(440, y - 7, 440, y + 15)
        c.setFillGray(0)
        put(c, 48, y, label, 10, bold)
        put(c, 547, y, value, 10, bold, True)
        y -= 22

    row("Description", "Amount", True, 0.85)
    for name, amt in inv["lines"]:
        row(name, money(amt) + " USD")
    row("Sub Total", money(inv["subtotal"]) + " USD", True, 0.95)
    row("Tax", money(inv["tax"]) + " USD", True, 0.95)
    row("Total", money(inv["total"]) + " USD", True, 0.85)
    put(c, 40, y - 25, "Services are suspended if payment is not received within 7 days of the invoice date.", 9)


def draw(inv, layout_index) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    (freelancer, utility, wholesaler, hosting)[layout_index](c, inv)
    c.save()
    return buf.getvalue()


if __name__ == "__main__":
    build("holdout", draw, 4, 15, seed=3)

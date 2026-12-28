import io
import random
from datetime import date
from decimal import Decimal as D

from openpyxl import load_workbook

import make_samples
from extract import _find_label, check, extract, parse_amount, parse_date, to_excel


def test_amounts():
    assert parse_amount("$1,234.56") == D("1234.56")
    assert parse_amount("1.234,56 EUR") == D("1234.56")
    assert parse_amount("10% 12.00") == D("12.00")
    assert parse_amount("n/a") is None
    assert parse_amount("-$100.00") == parse_amount("(100.00)") == D("-100.00")
    assert parse_amount("1,234.5") is None


def test_dates():
    assert parse_date("5 March 2026") == (date(2026, 3, 5), False)
    assert parse_date("Mar 5, 2026") == (date(2026, 3, 5), False)
    assert parse_date("25/03/2026") == (date(2026, 3, 25), False)
    assert parse_date("03/04/2026") == (date(2026, 3, 4), True)
    assert parse_date("31/02/2026") is None


def test_labels():
    assert _find_label("Subtotal 10.00")[0] == "subtotal"
    assert _find_label("Total: 10.00")[0] == "total"
    assert _find_label("Tax ID: 123") is None
    assert _find_label("Due Date: 2026-01-01") is None
    assert _find_label("Date due: 2026-01-01") is None
    assert _find_label("Total items: 3") is None


def test_arithmetic():
    row = dict(invoice_number="1", date=date(2026, 1, 1), vendor="V", subtotal=D("10"), tax=D("1"), total=D("11"))
    assert check(row, []) == ""
    assert check(row | {"total": D("11.01")}, []) == ""
    assert "but total" in check(row | {"total": D("11.02")}, [])
    assert "missing: tax" in check(row | {"tax": None}, [])


def test_end_to_end_digital_and_scan():
    rng = random.Random(7)
    inv = make_samples.invoice(rng)
    pdf = make_samples.draw(inv, 0)
    for data in (pdf, make_samples.scan(pdf, rng)):
        row = extract(data, "a.pdf")
        assert row["total"] == D(f"{inv['total']:.2f}")
        assert row["date"] == inv["date"]


def test_corrupt_file_is_flagged_not_fatal():
    row = extract(b"not a pdf", "bad.pdf")
    assert row["status"] == "CHECK" and "could not read" in row["reason"]


def test_excel_types_and_no_formula():
    row = dict(file="a.pdf", invoice_number="7", date=date(2026, 1, 2), vendor="=1+1",
               subtotal=D("10.50"), tax=D("1"), total=D("11.50"), status="CHECK", reason="x")
    ws = load_workbook(io.BytesIO(to_excel([row]))).active
    assert ws["D2"].value == "=1+1" and ws["D2"].data_type == "s"
    assert ws["G2"].value == 11.5 and ws["C2"].is_date
    assert ws["H2"].value == "CHECK"

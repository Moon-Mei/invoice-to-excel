# Invoice to Excel

Drop invoice PDFs or scans, get an Excel sheet with invoice number, date, vendor, subtotal, tax and total. Rows that look wrong are highlighted and marked `CHECK` with the reason. Runs on your own computer: no API keys, no uploads to a third party.

This is a personal demo project, tested on generated invoices, not on a client's documents.

![The app after processing four files](demo/screenshot.png)

## Run it

Python 3.11. On Windows:

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Try the files in `demo/`.

## How it works

1. Digital PDFs are read with `pdfplumber`. Pages without text, and images, go through OCR (RapidOCR).
2. Each field is found by its label ("Invoice No.", "Amount Due", ...), with the value next to or below it.
3. A row is flagged when a field is missing, when subtotal + tax differs from total, or when a date like 03/04/2026 could be read two ways. Missing amounts are never calculated or guessed.

## How well it works

It is a rule-based extractor. It does well on layouts whose wording it has been set up for, and poorly on new ones until their labels are added.

**Layouts it was tuned on** (6 layouts, 60 digital PDFs and the same 60 as simulated scans):

| | all six fields right | wrong but not flagged |
|---|---|---|
| Digital | 91.7% | 0 of 60 |
| Scan | 88.3% | 2 of 60 |

The five digital misses are day/month dates read as month/day. All five were flagged.

**Layouts it had never seen** (4 layouts × 15 invoices, written after the code was frozen, by a separate AI agent that had not read the extractor):

| | all six fields right | wrong but not flagged |
|---|---|---|
| Digital | 25% | 0 of 60 |
| Scan | 25% | 0 of 60 |

Three of the four layouts were flagged on every file because the invoice number was not found, so "0 wrong but not flagged" is weak evidence here.

So on a new supplier, expect to add label wording before relying on it. Most failures were blank fields marked CHECK, but scans sometimes gave wrong values, and 2 of 60 tuned scans were wrong without a flag.

After these runs, two bugs were fixed (negative amounts lost their sign; "Date due" was read as the invoice date). The tuned numbers were re-run; the unseen numbers are from before the fix. An earlier unseen set gave a similar result (`results_holdout_run1.txt`); its wording was then added.

Full per-field numbers and every error are in the `results_*.txt` files. To reproduce:

```
python make_samples.py
python evaluate.py dev
python holdout_layouts.py
python evaluate.py holdout
pytest
```

## Limits

- One invoice per file. No line items, handwriting or currency column.
- Labels are English only.
- Invoices with discounts or shipping get flagged, because subtotal + tax will not equal total.
- The vendor name is found by position and size, so it is the field most likely to be wrong without a flag.
- The scans are simulated (tilt, blur, noise). Real phone photos will likely do worse.
- Unseen layouts were only four, so the 60 files are not 60 independent cases.

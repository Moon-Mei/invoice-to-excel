"""python evaluate.py dev|holdout  -> accuracy table, saved to results_<set>.txt"""
import json
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

from extract import FIELDS, extract


def same(field, got, want):
    if got is None:
        return False
    if field in ("subtotal", "tax", "total"):
        return got == Decimal(want)
    if field == "date":
        return got == date.fromisoformat(want)
    if field == "vendor":
        return " ".join(got.split()).lower() == want.lower()
    return got == want


def main(name):
    root = Path(__file__).parent
    folder = root / "data" / name
    truth = json.loads((folder / "truth.json").read_text(encoding="utf-8"))
    lines, errors = [], []
    for kind in ("digital", "scan"):
        files = sorted(f for f in truth if f.endswith(f"_{kind}.pdf"))
        ok = dict.fromkeys(FIELDS, 0)
        all_ok = silent = caught = wrong_total = false_flag = 0
        for f in files:
            row, want = extract((folder / f).read_bytes(), f), truth[f]
            bad = [k for k in FIELDS if not same(k, row[k], want[k])]
            for k in FIELDS:
                ok[k] += k not in bad
            all_ok += not bad
            flagged = row["status"] == "CHECK"
            silent += bool(bad) and not flagged
            wrong_total += want["should_flag"]
            caught += want["should_flag"] and flagged
            false_flag += flagged and not bad and not want["should_flag"]
            if bad:
                errors.append(f"{f} {'flagged' if flagged else 'SILENT'}: " + ", ".join(f"{k}={row[k]!r} want {want[k]!r}" for k in bad))
        n = len(files)
        lines.append(f"[{kind}] {n} files")
        lines += [f"  {k:15} {ok[k]}/{n} = {ok[k] / n:.1%}" for k in FIELDS]
        lines.append(f"  all six right   {all_ok}/{n} = {all_ok / n:.1%}")
        lines.append(f"  silent errors   {silent}")
        lines.append(f"  wrong totals flagged {caught}/{wrong_total}")
        lines.append(f"  correct invoices flagged anyway {false_flag}")
    report = "\n".join(lines) + "\n\nErrors:\n" + "\n".join(errors) + "\n"
    (root / f"results_{name}.txt").write_text(report, encoding="utf-8")
    print("\n".join(lines))
    print("\n".join(errors[:25]))


if __name__ == "__main__":
    main(sys.argv[1])

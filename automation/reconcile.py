"""Step 3: match invoices to bank payments.

Matching order for each bank line:
  1. invoice number appears in the bank description          -> strong match
  2. same amount and vendor name looks similar (fuzzy match) -> probable match
Anything left over is reported as unpaid invoices or unexplained payments.
"""
import csv
import re
from difflib import SequenceMatcher
from pathlib import Path

TOLERANCE = 0.005


def load_bank(path: Path):
    with open(path, newline="") as fh:
        rows = list(csv.DictReader(fh))
    for r in rows:
        r["amount"] = round(float(r["amount"]), 3)
    return rows


def _clean(s: str) -> str:
    s = re.sub(r"[^a-z0-9 ]", " ", s.lower())
    stop = {"wll", "w", "l", "bsc", "co", "trf", "to", "payment", "ref", "inv", "services", "svcs"}
    return " ".join(w for w in s.split() if w not in stop)


def _similar(a: str, b: str) -> float:
    a, b = _clean(a), _clean(b)
    if a and a in b:
        return 1.0
    return SequenceMatcher(None, a, b).ratio()


def reconcile(invoices, bank_rows):
    payable = [i for i in invoices if not i.duplicate_of]
    used_bank = set()
    results = []

    for inv in payable:
        match, how = None, ""
        norm_no = re.sub(r"[^a-z0-9]", "", inv.invoice_no.lower())
        for idx, row in enumerate(bank_rows):
            if idx in used_bank:
                continue
            if norm_no and norm_no in re.sub(r"[^a-z0-9]", "", row["description"].lower()):
                match, how = idx, "Invoice no. in bank text"
                break
        if match is None:
            best = (0.0, None)
            for idx, row in enumerate(bank_rows):
                if idx in used_bank or abs(row["amount"] - inv.total) > TOLERANCE:
                    continue
                score = _similar(inv.vendor, row["description"])
                if score > best[0]:
                    best = (score, idx)
            if best[1] is not None and best[0] >= 0.5:
                match, how = best[1], f"Amount + vendor name ({best[0]:.0%} similar)"

        if match is None:
            results.append({"invoice_no": inv.invoice_no, "vendor": inv.vendor, "invoice_total": inv.total,
                            "bank_date": "", "bank_ref": "", "paid": 0.0, "difference": -inv.total,
                            "status": "UNPAID", "matched_by": ""})
            continue

        used_bank.add(match)
        row = bank_rows[match]
        diff = round(row["amount"] - inv.total, 3)
        status = "MATCHED" if abs(diff) <= TOLERANCE else ("UNDERPAID" if diff < 0 else "OVERPAID")
        results.append({"invoice_no": inv.invoice_no, "vendor": inv.vendor, "invoice_total": inv.total,
                        "bank_date": row["date"], "bank_ref": row["reference"], "paid": row["amount"],
                        "difference": diff, "status": status, "matched_by": how})

    unexplained = [dict(r, status="NO INVOICE FOUND") for i, r in enumerate(bank_rows) if i not in used_bank]
    return results, unexplained

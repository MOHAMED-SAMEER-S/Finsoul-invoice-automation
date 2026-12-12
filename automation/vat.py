"""VAT return helper: how much input VAT the business can claim this period.

Rule of thumb used here (Bahrain standard rate 10%):
  * Claimable  - valid tax invoice, VAT correctly charged, not a duplicate
  * On hold    - invoice has a VAT / total / VAT-number problem; claim only after the
                 vendor sends a corrected invoice or credit note
  * Excluded   - duplicate copies (never claim VAT twice)
This is a working summary for the accountant, not tax advice.
"""
from collections import defaultdict
from datetime import datetime

VAT_RATE = 0.10
HOLD_ISSUES = {"VAT calculation error", "Total mismatch", "Invalid VAT number", "Missing data"}


def _month(d):
    try:
        return datetime.strptime(d, "%Y-%m-%d").strftime("%b %Y")
    except (TypeError, ValueError):
        return "Unknown date"


def vat_summary(invoices, issues):
    held = defaultdict(list)
    for x in issues:
        if x["issue"] in HOLD_ISSUES:
            held[x["file"]].append(x["issue"])

    rows, months = [], defaultdict(lambda: {"net": 0.0, "vat": 0.0})
    tot = {"claimable_net": 0.0, "claimable_vat": 0.0, "held_vat": 0.0, "held_count": 0,
           "excluded_vat": 0.0, "excluded_count": 0}
    for inv in invoices:
        if inv.duplicate_of:
            status, note = "Excluded", f"Duplicate of {inv.duplicate_of}"
            tot["excluded_vat"] += inv.vat
            tot["excluded_count"] += 1
        elif inv.file in held:
            status, note = "On hold", " / ".join(held[inv.file])
            tot["held_vat"] += inv.vat
            tot["held_count"] += 1
        else:
            status, note = "Claimable", "Valid tax invoice"
            tot["claimable_net"] += inv.subtotal
            tot["claimable_vat"] += inv.vat
            m = months[_month(inv.invoice_date)]
            m["net"] += inv.subtotal
            m["vat"] += inv.vat
        rows.append({"vendor": inv.vendor, "invoice_no": inv.invoice_no, "date": inv.invoice_date,
                     "vat_number": inv.vat_number, "net": inv.subtotal, "vat": inv.vat,
                     "status": status, "note": note})

    tot = {k: round(v, 3) if isinstance(v, float) else v for k, v in tot.items()}
    periods = sorted({_month(i.invoice_date) for i in invoices if i.invoice_date},
                     key=lambda s: datetime.strptime(s, "%b %Y") if s != "Unknown date" else datetime.max)
    return {
        **tot,
        "rate": VAT_RATE,
        "period": periods[0] if len(periods) == 1 else (f"{periods[0]} to {periods[-1]}" if periods else "-"),
        "by_month": [{"month": k, "net": round(v["net"], 3), "vat": round(v["vat"], 3)} for k, v in months.items()],
        "rows": rows,
    }

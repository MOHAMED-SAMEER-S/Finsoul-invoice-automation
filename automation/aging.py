"""Accounts-payable aging: what is still owed, grouped by how late it is."""
from datetime import date, datetime, timedelta

PAYMENT_TERMS_DAYS = 30
BUCKETS = ["Not due yet", "1-30 days", "31-60 days", "61-90 days", "90+ days"]


def _bucket(days_late):
    if days_late <= 0:
        return BUCKETS[0]
    if days_late <= 30:
        return BUCKETS[1]
    if days_late <= 60:
        return BUCKETS[2]
    if days_late <= 90:
        return BUCKETS[3]
    return BUCKETS[4]


def payables_aging(invoices, recon, today=None, terms=PAYMENT_TERMS_DAYS):
    today = today or date.today()
    dates = {i.invoice_no: i.invoice_date for i in invoices if not i.duplicate_of}
    items = []
    for r in recon:
        if r["status"] == "UNPAID":
            balance = r["invoice_total"]
        elif r["status"] == "UNDERPAID":
            balance = -r["difference"]
        else:
            continue
        try:
            due = datetime.strptime(dates.get(r["invoice_no"], ""), "%Y-%m-%d").date() + timedelta(days=terms)
            late = (today - due).days
            due_s = due.isoformat()
        except ValueError:
            late, due_s = 0, ""
        items.append({"vendor": r["vendor"], "invoice_no": r["invoice_no"], "due": due_s,
                      "days_late": max(late, 0), "balance": round(balance, 3), "bucket": _bucket(late),
                      "status": r["status"]})

    items.sort(key=lambda x: -x["days_late"])
    buckets = [{"bucket": b, "count": sum(1 for i in items if i["bucket"] == b),
                "amount": round(sum(i["balance"] for i in items if i["bucket"] == b), 3)} for b in BUCKETS]
    return {"as_of": today.isoformat(), "terms": terms, "total": round(sum(i["balance"] for i in items), 3),
            "buckets": buckets, "items": items}

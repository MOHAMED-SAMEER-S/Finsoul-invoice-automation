"""Step 5: turn findings into a ranked list of "best next actions" for the finance team.

Each action says what to do, how much money is at stake, and (where a vendor
is involved) includes a ready-to-send email draft.
"""
from datetime import date, datetime, timedelta

PAYMENT_TERMS_DAYS = 30
PRIORITY_ORDER = {"High": 0, "Medium": 1, "Low": 2}


def _email(vendor, subject, body):
    return (f"Subject: {subject}\n\nDear {vendor} team,\n\n{body}\n\n"
            "Kind regards,\nAccounts Payable")


def build_actions(invoices, issues, recon, unexplained, today=None):
    today = today or date.today()
    by_no = {r["invoice_no"]: r for r in recon}
    inv_by_file = {i.file: i for i in invoices}
    actions = []

    def add(priority, kind, title, detail, amount, vendor="", invoice_no="", email=""):
        actions.append({"priority": priority, "kind": kind, "title": title, "detail": detail,
                        "amount": round(amount, 3), "vendor": vendor, "invoice_no": invoice_no,
                        "email": email})

    for x in issues:
        inv = inv_by_file[x["file"]]
        if x["issue"] == "Duplicate invoice":
            orig = by_no.get(inv.invoice_no, {})
            paid = f" It was already paid on {orig['bank_date']} (ref {orig['bank_ref']})." if orig.get("bank_date") else ""
            add("High", "duplicate", f"Block duplicate {inv.invoice_no}",
                f"{inv.vendor} sent this invoice twice ({inv.file} copies {inv.duplicate_of}).{paid} "
                "Mark the copy as void so it is never paid again.", inv.total, inv.vendor, inv.invoice_no)
        elif x["issue"] == "VAT calculation error":
            over = round(inv.vat - round(inv.subtotal * 0.10, 3), 3)
            rec = by_no.get(inv.invoice_no, {})
            if rec.get("paid"):
                title = f"Recover {abs(over):,.3f} BHD VAT from {inv.vendor}"
                detail = (f"VAT should be {inv.subtotal * 0.10:,.3f} on {inv.subtotal:,.3f}, but {inv.vat:,.3f} was "
                          f"charged and already paid. Ask for a credit note.")
                body = (f"On invoice {inv.invoice_no} dated {inv.invoice_date}, VAT is shown as BHD {inv.vat:,.3f}. "
                        f"At the 10% Bahrain VAT rate on a subtotal of BHD {inv.subtotal:,.3f}, VAT should be "
                        f"BHD {inv.subtotal * 0.10:,.3f}.\n\nAs this invoice has already been paid, please issue a "
                        f"credit note for BHD {abs(over):,.3f}.")
                subj = f"Credit note request - invoice {inv.invoice_no}"
            else:
                title = f"Hold {inv.invoice_no} until VAT is corrected"
                detail = f"VAT is wrong by {over:+,.3f} BHD. Ask {inv.vendor} for a corrected tax invoice before paying."
                body = (f"Invoice {inv.invoice_no} shows VAT of BHD {inv.vat:,.3f}; at 10% it should be "
                        f"BHD {inv.subtotal * 0.10:,.3f}. Please send a corrected tax invoice.")
                subj = f"Corrected tax invoice needed - {inv.invoice_no}"
            add("High", "vat", title, detail, abs(over), inv.vendor, inv.invoice_no, _email(inv.vendor, subj, body))
        elif x["issue"] in ("Missing data", "Invalid VAT number", "Total mismatch"):
            add("Medium", "review", f"Review {inv.file} manually", x["detail"], inv.total, inv.vendor, inv.invoice_no)

    for r in recon:
        inv = next((i for i in invoices if i.invoice_no == r["invoice_no"] and not i.duplicate_of), None)
        if r["status"] == "UNPAID":
            due_txt, prio = "", "Medium"
            try:
                due = datetime.strptime(inv.invoice_date, "%Y-%m-%d").date() + timedelta(days=PAYMENT_TERMS_DAYS)
                days = (today - due).days
                due_txt = f" Due {due:%d %b %Y}" + (f", {days} days overdue." if days > 0 else ".")
                prio = "High" if days > 0 else "Medium"
            except (ValueError, AttributeError):
                pass
            add(prio, "unpaid", f"Pay {r['vendor']} {r['invoice_total']:,.3f} BHD",
                f"Invoice {r['invoice_no']} has no matching bank payment.{due_txt}",
                r["invoice_total"], r["vendor"], r["invoice_no"])
        elif r["status"] == "UNDERPAID":
            short = -r["difference"]
            add("Medium", "underpaid", f"Settle {short:,.3f} BHD balance with {r['vendor']}",
                f"Invoice {r['invoice_no']} is {r['invoice_total']:,.3f} but {r['paid']:,.3f} was paid on "
                f"{r['bank_date']}. Pay the balance, or record the discount if one was agreed.",
                short, r["vendor"], r["invoice_no"],
                _email(r["vendor"], f"Balance on invoice {r['invoice_no']}",
                       f"Our payment of BHD {r['paid']:,.3f} on {r['bank_date']} against invoice {r['invoice_no']} "
                       f"(BHD {r['invoice_total']:,.3f}) left a balance of BHD {short:,.3f}. We will settle it in "
                       "our next payment run - please confirm your records match."))
        elif r["status"] == "OVERPAID":
            add("High", "overpaid", f"Recover {r['difference']:,.3f} BHD overpaid to {r['vendor']}",
                f"Paid {r['paid']:,.3f} against invoice {r['invoice_no']} of {r['invoice_total']:,.3f}.",
                r["difference"], r["vendor"], r["invoice_no"],
                _email(r["vendor"], f"Overpayment on invoice {r['invoice_no']}",
                       f"We paid BHD {r['paid']:,.3f} against invoice {r['invoice_no']} (BHD {r['invoice_total']:,.3f}). "
                       f"Please refund or credit the BHD {r['difference']:,.3f} difference."))

    for u in unexplained:
        add("High", "unknown", f"Find the invoice for {u['amount']:,.3f} BHD payment",
            f"Bank paid \"{u['description']}\" on {u['date']} (ref {u['reference']}) but no invoice was received. "
            "Get the invoice or receipt for the VAT records, or investigate the payment.", u["amount"])

    actions.sort(key=lambda a: (PRIORITY_ORDER[a["priority"]], -a["amount"]))
    return actions

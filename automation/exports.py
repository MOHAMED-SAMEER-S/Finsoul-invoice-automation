"""Exports for accounting software.

zoho_books_csv(): bills that passed every check, one row per line item, in a layout
that Zoho Books' "Import Bills" screen can map (Bill Date, Bill Number, Vendor Name,
Item, Quantity, Rate, Tax). Invoices with problems are left out on purpose, so nothing
wrong gets posted to the books.
"""
import csv
from datetime import datetime, timedelta

HEADERS = ["Bill Date", "Bill Number", "Vendor Name", "Due Date", "Currency Code", "Item Name",
           "Quantity", "Rate", "Tax Name", "Tax Percentage", "Notes"]


def postable(invoices, vat):
    ok = {(r["vendor"], r["invoice_no"]) for r in vat["rows"] if r["status"] == "Claimable"}
    return [i for i in invoices if (i.vendor, i.invoice_no) in ok]


def zoho_books_csv(path, invoices, vat, terms=30):
    rows = []
    for inv in postable(invoices, vat):
        try:
            due = (datetime.strptime(inv.invoice_date, "%Y-%m-%d") + timedelta(days=terms)).strftime("%Y-%m-%d")
        except ValueError:
            due = ""
        lines = inv.lines or [{"item": "Invoice total", "qty": 1, "rate": inv.subtotal}]
        for ln in lines:
            rows.append([inv.invoice_date, inv.invoice_no, inv.vendor, due, "BHD", ln["item"],
                         f"{ln['qty']:g}", f"{ln['rate']:.3f}", "VAT 10%", "10",
                         f"Checked by invoice bot ({inv.file})"])
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(HEADERS)
        w.writerows(rows)
    return {"file": path.name, "bills": len({r[1] for r in rows}), "lines": len(rows)}

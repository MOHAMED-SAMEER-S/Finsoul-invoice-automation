"""Step 4: write everything to a formatted Excel workbook."""
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.drawing.image import Image as XLImage
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

LOGO = Path(__file__).resolve().parent.parent / "web" / "static" / "logo.png"
HEAD_FILL = PatternFill("solid", fgColor="302F7F")
HEAD_FONT = Font(bold=True, color="FFFFFF")
THIN = Side(style="thin", color="D0D7DE")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
STATUS_FILL = {
    "Claimable": "D9F2E3", "On hold": "FDE2C4", "Excluded": "F9D0D0",
    "MATCHED": "D9F2E3", "UNDERPAID": "FDE2C4", "OVERPAID": "FDE2C4",
    "UNPAID": "F9D0D0", "NO INVOICE FOUND": "F9D0D0",
    "High": "F9D0D0", "Medium": "FDE2C4",
}
MONEY = "#,##0.000"


def _sheet(wb, title, headers, rows, money_cols=(), status_col=None, first=False):
    ws = wb.active if first else wb.create_sheet()
    ws.title = title
    ws.append(headers)
    for c in ws[1]:
        c.fill, c.font, c.border = HEAD_FILL, HEAD_FONT, BORDER
        c.alignment = Alignment(horizontal="center", vertical="center")
    for r in rows:
        ws.append(r)
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.border = BORDER
            if headers[c.column - 1] in money_cols:
                c.number_format = MONEY
        if status_col:
            val = row[headers.index(status_col)].value
            if val in STATUS_FILL:
                for c in row:
                    c.fill = PatternFill("solid", fgColor=STATUS_FILL[val])
    for i, h in enumerate(headers, 1):
        width = max([len(str(h))] + [len(str(ws.cell(r, i).value or "")) for r in range(2, ws.max_row + 1)])
        ws.column_dimensions[get_column_letter(i)].width = min(width + 3, 60)
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    return ws


def write_report(path, invoices, issues, recon, unexplained, actions=(), vat=None, aging=None):
    wb = Workbook()

    # Summary
    ws = wb.active
    ws.title = "Summary"
    ws["A1"] = "Invoice Processing & Bank Reconciliation Report"
    ws["A1"].font = Font(bold=True, size=14, color="302F7F")
    ws["A2"] = f"Generated {datetime.now():%Y-%m-%d %H:%M}"
    ws["A2"].font = Font(italic=True, color="666666")
    if LOGO.exists():
        try:
            img = XLImage(str(LOGO))
            img.width = img.height = 110
            ws.add_image(img, "D1")
        except Exception:
            pass  # logo is optional

    count = lambda s: sum(1 for r in recon if r["status"] == s)
    total_invoiced = sum(r["invoice_total"] for r in recon)
    total_paid = sum(r["paid"] for r in recon)
    stats = [
        ("Invoices processed", len(invoices), None),
        ("Duplicates blocked", sum(1 for i in invoices if i.duplicate_of), None),
        ("Validation issues found", len(issues), None),
        ("Fully matched to bank", count("MATCHED"), None),
        ("Paid with wrong amount", count("UNDERPAID") + count("OVERPAID"), None),
        ("Unpaid invoices", count("UNPAID"), None),
        ("Bank payments with no invoice", len(unexplained), None),
        ("Total invoiced (BHD)", total_invoiced, MONEY),
        ("Total paid against invoices (BHD)", total_paid, MONEY),
        ("Outstanding (BHD)", total_invoiced - total_paid, MONEY),
    ]
    for i, (label, val, fmt) in enumerate(stats, start=4):
        ws.cell(i, 1, label).border = BORDER
        c = ws.cell(i, 2, round(val, 3) if isinstance(val, float) else val)
        c.border = BORDER
        c.font = Font(bold=True)
        if fmt:
            c.number_format = fmt
    ws.column_dimensions["A"].width = 38
    ws.column_dimensions["B"].width = 18

    _sheet(wb, "Best Actions", ["Priority", "Action", "Detail", "Amount (BHD)", "Vendor", "Invoice No"],
           [[a["priority"], a["title"], a["detail"], a["amount"], a["vendor"], a["invoice_no"]] for a in actions],
           money_cols=("Amount (BHD)",), status_col="Priority")

    _sheet(wb, "Invoices",
           ["File", "Vendor", "VAT No", "Invoice No", "Date", "Subtotal", "VAT", "Total",
            "Extracted by", "Duplicate of", "Missing fields"],
           [[i.file, i.vendor, i.vat_number, i.invoice_no, i.invoice_date, i.subtotal, i.vat, i.total,
             i.method, i.duplicate_of, ", ".join(i.missing)] for i in invoices],
           money_cols=("Subtotal", "VAT", "Total"))

    _sheet(wb, "Issues", ["Severity", "Issue", "Vendor", "Invoice No", "File", "Detail"],
           [[x["severity"], x["issue"], x["vendor"], x["invoice_no"], x["file"], x["detail"]] for x in issues],
           status_col="Severity")

    _sheet(wb, "Reconciliation",
           ["Status", "Vendor", "Invoice No", "Invoice Total", "Paid", "Difference", "Bank Date", "Bank Ref",
            "Matched by"],
           [[r["status"], r["vendor"], r["invoice_no"], r["invoice_total"], r["paid"], r["difference"],
             r["bank_date"], r["bank_ref"], r["matched_by"]] for r in recon],
           money_cols=("Invoice Total", "Paid", "Difference"), status_col="Status")

    _sheet(wb, "Unmatched Bank", ["Status", "Date", "Description", "Amount", "Reference"],
           [[u["status"], u["date"], u["description"], u["amount"], u["reference"]] for u in unexplained],
           money_cols=("Amount",), status_col="Status")

    if vat:
        ws = _sheet(wb, "VAT Summary", ["Status", "Vendor", "Invoice No", "Date", "VAT No", "Net", "VAT", "Note"],
                    [[r["status"], r["vendor"], r["invoice_no"], r["date"], r["vat_number"], r["net"], r["vat"], r["note"]]
                     for r in vat["rows"]], money_cols=("Net", "VAT"), status_col="Status")
        start = ws.max_row + 2
        for i, (label, val) in enumerate([("Period", vat["period"]),
                                          ("Claimable purchases, net (BHD)", vat["claimable_net"]),
                                          ("Claimable input VAT (BHD)", vat["claimable_vat"]),
                                          (f"VAT on hold ({vat['held_count']} invoices)", vat["held_vat"]),
                                          (f"VAT excluded - duplicates ({vat['excluded_count']})", vat["excluded_vat"])]):
            ws.cell(start + i, 2, label).font = Font(bold=True)
            c = ws.cell(start + i, 6, val)
            c.font = Font(bold=True)
            if isinstance(val, float):
                c.number_format = MONEY

    if aging:
        ws = _sheet(wb, "Payables Aging", ["Bucket", "Vendor", "Invoice No", "Due Date", "Days Late", "Balance (BHD)"],
                    [[i["bucket"], i["vendor"], i["invoice_no"], i["due"], i["days_late"], i["balance"]]
                     for i in aging["items"]], money_cols=("Balance (BHD)",))
        start = ws.max_row + 2
        ws.cell(start, 1, f"As of {aging['as_of']}, {aging['terms']}-day terms").font = Font(italic=True)
        for i, b in enumerate(aging["buckets"], start=1):
            ws.cell(start + i, 1, b["bucket"]).font = Font(bold=True)
            ws.cell(start + i, 5, b["count"])
            c = ws.cell(start + i, 6, b["amount"])
            c.number_format = MONEY
            c.font = Font(bold=True)

    wb.save(path)
    return stats

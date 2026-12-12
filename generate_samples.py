"""Create sample supplier invoices (PDF) and a bank statement (CSV) for the demo.

The data deliberately includes problems the automation should catch:
  - a VAT calculation error
  - a duplicate invoice
  - an invoice paid with the wrong amount
  - an unpaid invoice
  - a bank payment with no matching invoice
"""
import csv
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

BASE = Path(__file__).parent / "sample_data"
INV_DIR = BASE / "invoices"

# (file, vendor, vendor VAT no, invoice no, date, line items [(desc, qty, unit price)], vat_override)
INVOICES = [
    ("inv_01.pdf", "Gulf Office Supplies W.L.L", "220011223300002", "GOS-2026-1041", "2026-10-03",
     [("A4 Paper (box)", 20, 4.500), ("Printer Toner HP 85A", 4, 18.750)], None),
    ("inv_02.pdf", "Seef IT Solutions", "220044556600002", "SIT-88213", "2026-10-07",
     [("Laptop Dell Latitude 5450", 2, 385.000), ("Annual Antivirus Licence", 2, 22.500)], None),
    ("inv_03.pdf", "Al Manama Cleaning Services", "220077889900002", "AMC/10/552", "2026-10-10",
     [("Office cleaning - October", 1, 240.000)], None),
    # VAT error: 10% of 1,150.000 is 115.000 but invoice says 125.000
    ("inv_04.pdf", "Bahrain Logistics Co", "220099001100002", "BLC-7731", "2026-10-14",
     [("Freight - Sitra to Seef", 5, 150.000), ("Warehouse storage", 1, 400.000)], 125.000),
    ("inv_05.pdf", "Muharraq Catering", "220033445500002", "MC-3390", "2026-10-18",
     [("Staff lunch - 25 pax", 1, 112.500)], None),
    # Duplicate of inv_01 (same vendor + invoice no) received again
    ("inv_06.pdf", "Gulf Office Supplies W.L.L", "220011223300002", "GOS-2026-1041", "2026-10-03",
     [("A4 Paper (box)", 20, 4.500), ("Printer Toner HP 85A", 4, 18.750)], None),
    ("inv_07.pdf", "Zain Bahrain B.S.C", "220055667700002", "ZB-55120098", "2026-10-25",
     [("Corporate mobile plan - 10 lines", 10, 12.000), ("Business internet 500Mbps", 1, 65.000)], None),
    ("inv_08.pdf", "Diyar Print House", "220066778800002", "DPH-0921", "2026-10-28",
     [("Business cards (500)", 6, 9.000), ("Company brochures (1000)", 1, 180.000)], None),
]

# date, description, debit amount (BHD), reference
BANK_ROWS = [
    ("2026-10-08", "TRF TO GULF OFFICE SUPPLIES WLL REF GOS-2026-1041", 181.500, "FT2610080012"),
    ("2026-10-12", "PAYMENT SEEF IT SOLUTIONS INV SIT-88213", 896.500, "FT2610120044"),
    ("2026-10-15", "AL MANAMA CLEANING SVCS OCT", 264.000, "FT2610150101"),
    # paid the VAT-wrong total of BLC-7731
    ("2026-10-20", "BAHRAIN LOGISTICS CO BLC-7731", 1275.000, "FT2610200077"),
    # Muharraq Catering paid short (123.750 due)
    ("2026-10-22", "MUHARRAQ CATERING MC-3390", 120.000, "FT2610220019"),
    ("2026-10-29", "ZAIN BAHRAIN BILL ZB-55120098", 203.500, "DD2610290003"),
    # No invoice for this payment
    ("2026-10-30", "TRF TO AL KHALEEJ TRAVEL", 342.000, "FT2610300090"),
    # inv_08 Diyar Print House is unpaid -> no row
]

VAT_RATE = 0.10


def fmt(x: float) -> str:
    return f"{x:,.3f}"


def make_invoice(path, vendor, vat_no, inv_no, date, items, vat_override):
    c = canvas.Canvas(str(path), pagesize=A4)
    w, h = A4
    y = h - 25 * mm
    c.setFont("Helvetica-Bold", 16)
    c.drawString(20 * mm, y, vendor)
    c.setFont("Helvetica", 9)
    c.drawString(20 * mm, y - 6 * mm, "Kingdom of Bahrain")
    c.drawString(20 * mm, y - 11 * mm, f"VAT Registration No: {vat_no}")

    c.setFont("Helvetica-Bold", 20)
    c.drawRightString(w - 20 * mm, y, "TAX INVOICE")
    c.setFont("Helvetica", 10)
    c.drawRightString(w - 20 * mm, y - 8 * mm, f"Invoice No: {inv_no}")
    c.drawRightString(w - 20 * mm, y - 14 * mm, f"Invoice Date: {date}")

    y -= 32 * mm
    c.setFont("Helvetica-Bold", 10)
    c.drawString(20 * mm, y, "Bill To:")
    c.setFont("Helvetica", 10)
    c.drawString(20 * mm, y - 5 * mm, "Demo Client B.S.C (c), Seef, Manama")

    y -= 18 * mm
    c.setFont("Helvetica-Bold", 10)
    c.drawString(20 * mm, y, "Description")
    c.drawRightString(130 * mm, y, "Qty")
    c.drawRightString(160 * mm, y, "Unit Price")
    c.drawRightString(w - 20 * mm, y, "Amount (BHD)")
    c.line(20 * mm, y - 2 * mm, w - 20 * mm, y - 2 * mm)

    c.setFont("Helvetica", 10)
    subtotal = 0.0
    for desc, qty, price in items:
        y -= 7 * mm
        amt = round(qty * price, 3)
        subtotal += amt
        c.drawString(20 * mm, y, desc)
        c.drawRightString(130 * mm, y, str(qty))
        c.drawRightString(160 * mm, y, fmt(price))
        c.drawRightString(w - 20 * mm, y, fmt(amt))

    subtotal = round(subtotal, 3)
    vat = vat_override if vat_override is not None else round(subtotal * VAT_RATE, 3)
    total = round(subtotal + vat, 3)

    y -= 5 * mm
    c.line(110 * mm, y, w - 20 * mm, y)
    for label, val, bold in [("Subtotal", subtotal, False), ("VAT 10%", vat, False), ("Total Due", total, True)]:
        y -= 7 * mm
        c.setFont("Helvetica-Bold" if bold else "Helvetica", 10)
        c.drawString(110 * mm, y, f"{label}:")
        c.drawRightString(w - 20 * mm, y, f"BHD {fmt(val)}")

    c.setFont("Helvetica-Oblique", 8)
    c.drawString(20 * mm, 20 * mm, "Payment terms: 30 days. Thank you for your business.")
    c.save()


def main():
    INV_DIR.mkdir(parents=True, exist_ok=True)
    for f, *rest in INVOICES:
        make_invoice(INV_DIR / f, *rest)
    with open(BASE / "bank_statement.csv", "w", newline="") as fh:
        wr = csv.writer(fh)
        wr.writerow(["date", "description", "amount", "reference"])
        for r in BANK_ROWS:
            wr.writerow([r[0], r[1], f"{r[2]:.3f}", r[3]])
    print(f"Created {len(INVOICES)} invoices in {INV_DIR} and bank_statement.csv")


if __name__ == "__main__":
    main()

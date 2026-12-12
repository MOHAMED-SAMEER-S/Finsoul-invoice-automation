"""Step 2: check each invoice for Bahrain VAT and data-quality problems."""
from collections import defaultdict

VAT_RATE = 0.10   # Bahrain standard VAT rate since 1 Jan 2022
TOLERANCE = 0.005  # BHD has 3 decimals (fils)


def validate(invoices):
    """Return a list of issue dicts and mark duplicates on the invoices."""
    issues = []

    def add(inv, kind, detail, severity="High"):
        issues.append({"file": inv.file, "vendor": inv.vendor, "invoice_no": inv.invoice_no,
                       "issue": kind, "detail": detail, "severity": severity})

    seen = defaultdict(list)
    for inv in invoices:
        if inv.missing:
            add(inv, "Missing data", "Could not read: " + ", ".join(inv.missing), "Medium")

        if inv.vat_number and (len(inv.vat_number) != 15 or not inv.vat_number.isdigit()):
            add(inv, "Invalid VAT number", f"{inv.vat_number} is not a 15-digit Bahrain VAT no.")

        if inv.subtotal:
            expected_vat = round(inv.subtotal * VAT_RATE, 3)
            if abs(expected_vat - inv.vat) > TOLERANCE:
                add(inv, "VAT calculation error",
                    f"10% of {inv.subtotal:,.3f} = {expected_vat:,.3f}, invoice shows {inv.vat:,.3f} "
                    f"(overcharged {inv.vat - expected_vat:+,.3f} BHD)")
            if abs(inv.subtotal + inv.vat - inv.total) > TOLERANCE:
                add(inv, "Total mismatch",
                    f"Subtotal + VAT = {inv.subtotal + inv.vat:,.3f}, total shows {inv.total:,.3f}")

        key = (inv.vendor.lower(), inv.invoice_no.lower())
        seen[key].append(inv)

    for group in seen.values():
        for dup in group[1:]:
            dup.duplicate_of = group[0].file
            add(dup, "Duplicate invoice",
                f"Same vendor and invoice no. as {group[0].file} - do not pay twice")
    for inv in invoices:
        if not hasattr(inv, "duplicate_of"):
            inv.duplicate_of = ""
    return issues

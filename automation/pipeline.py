"""Runs the whole bot and returns one JSON-friendly result (used by CLI, watch mode and web app)."""
import time
from datetime import datetime
from pathlib import Path

from . import history
from .actions import build_actions
from .aging import payables_aging
from .exports import zoho_books_csv
from .extract import extract_folder
from .reconcile import load_bank, reconcile
from .report import write_report
from .validate import validate
from .vat import vat_summary


def run(invoice_dir: Path, bank_csv: Path, out_xlsx: Path, use_ai: bool = False, log=print,
        history_db: Path = None, source: str = "cli", provider: str = None):
    t0 = time.time()
    out_xlsx = Path(out_xlsx)
    log("1/6 Reading invoices ...")
    invoices = extract_folder(Path(invoice_dir), use_ai=use_ai, provider=provider)
    log("2/6 Validating VAT and duplicates ...")
    issues = validate(invoices)
    log("3/6 Matching with bank statement ...")
    recon, unexplained = reconcile(invoices, load_bank(Path(bank_csv)))
    log("4/6 Ranking best actions ...")
    actions = build_actions(invoices, issues, recon, unexplained)
    for a in actions:
        a["key"] = f"{a['kind']}:{a['invoice_no']}:{a['amount']}"
    log("5/6 VAT summary, aging and Zoho Books export ...")
    vat = vat_summary(invoices, issues)
    aging = payables_aging(invoices, recon)
    out_xlsx.parent.mkdir(parents=True, exist_ok=True)
    zoho = zoho_books_csv(out_xlsx.parent / "zoho_books_bills.csv", invoices, vat)
    log("6/6 Writing Excel report ...")
    write_report(out_xlsx, invoices, issues, recon, unexplained, actions, vat=vat, aging=aging)
    secs = time.time() - t0

    count = lambda s: sum(1 for r in recon if r["status"] == s)
    invoiced = round(sum(r["invoice_total"] for r in recon), 3)
    paid = round(sum(r["paid"] for r in recon), 3)
    data = {
        "generated": datetime.now().strftime("%d %b %Y, %H:%M"),
        "seconds": round(secs, 2),
        "mode": next((f"AI ({m.title()})" for m in ("gemini", "claude") if any(i.method == m for i in invoices)), "Rules"),
        "kpis": {
            "invoices": len(invoices),
            "duplicates": sum(1 for i in invoices if i.duplicate_of),
            "issues": len(issues),
            "matched": count("MATCHED"),
            "payable": len(recon),
            "wrong_amount": count("UNDERPAID") + count("OVERPAID"),
            "unpaid": count("UNPAID"),
            "no_invoice": len(unexplained),
            "invoiced": invoiced,
            "paid": paid,
            "outstanding": round(invoiced - paid, 3),
            "at_stake": round(sum(a["amount"] for a in actions), 3),
        },
        "invoices": [i.to_dict() for i in invoices],
        "issues": issues,
        "recon": recon,
        "unexplained": unexplained,
        "actions": actions,
        "vat": vat,
        "aging": aging,
        "zoho": zoho,
        "history": [], "audit": [], "done_keys": [],
    }
    if history_db:
        data["run_id"] = history.save_run(history_db, data, source)
        data["history"] = history.recent_runs(history_db)
        data["audit"] = history.audit_log(history_db)
        data["done_keys"] = history.done_keys(history_db)
    return data

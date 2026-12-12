"""Invoice processing + bank reconciliation bot (command line).

Usage:
    python main.py                       # run once on the sample data
    python main.py --ai                  # read invoices with AI: Gemini or Claude key from .env
    python main.py --ai --provider gemini
    python main.py --invoices DIR --bank FILE
    python main.py --watch inbox --bank statement.csv
                                         # keep running; re-run whenever a PDF is added to inbox/

Writes to output/: Excel report, Zoho Books CSV, dashboard.html, and history.db.
For the interactive web app with uploads, run:  python web/app.py
"""
import argparse
import base64
import time
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

from automation.env import load_env
from automation.pipeline import run

load_env()

HERE = Path(__file__).parent


def render_dashboard(data, host="file"):
    """Dashboard HTML with the data baked in. host: "file" (stand-alone) or "streamlit"."""
    # Jinja's built-in |tojson escapes < > & ' so data from PDFs can't break out of the <script>
    env = Environment(loader=FileSystemLoader(HERE / "web" / "templates"), autoescape=True)
    logo = "data:image/png;base64," + base64.b64encode((HERE / "web" / "static" / "logo.png").read_bytes()).decode()
    return env.get_template("dashboard.html").render(data=data, live=False, logo=logo, host=host)


def export_dashboard(data, path: Path):
    path.write_text(render_dashboard(data), encoding="utf-8")


def run_once(args, source="cli", quiet=False):
    data = run(args.invoices, args.bank, args.out, use_ai=args.ai, provider=args.provider, log=(lambda *_: None) if quiet else print,
               history_db=args.out.parent / "history.db", source=source)
    k, v, ag = data["kpis"], data["vat"], data["aging"]
    print(f"\n{k['invoices']} invoices | {k['matched']}/{k['payable']} matched | "
          f"{len(data['actions'])} actions | BHD {k['at_stake']:,.3f} at stake")
    for a in data["actions"]:
        print(f"  [{a['priority']:<6}] {a['title']}  (BHD {a['amount']:,.3f})")
    print(f"\nVAT {v['period']}: claimable BHD {v['claimable_vat']:,.3f} | on hold BHD {v['held_vat']:,.3f} "
          f"| excluded BHD {v['excluded_vat']:,.3f}")
    print(f"Payables owed: BHD {ag['total']:,.3f} - " +
          ", ".join(f"{b['bucket']}: {b['amount']:,.3f}" for b in ag["buckets"] if b["count"]))
    dash = args.out.parent / "dashboard.html"
    export_dashboard(data, dash)
    print(f"\nDone in {data['seconds']}s\n  Excel:     {args.out}\n  Zoho CSV:  {args.out.parent / data['zoho']['file']}"
          f" ({data['zoho']['bills']} bills)\n  Dashboard: {dash}")
    return data


def watch(args):
    """Poll a folder; whenever its set of PDFs changes, run the whole batch again."""
    folder = Path(args.watch)
    folder.mkdir(parents=True, exist_ok=True)
    args.invoices = folder
    seen = None
    print(f"Watching {folder.resolve()} every {args.interval}s. Drop invoice PDFs in. Ctrl+C to stop.")
    try:
        while True:
            current = {p.name: p.stat().st_mtime for p in folder.glob("*.pdf")}
            if current and current != seen:
                new = sorted(set(current) - set(seen or {}))
                print(f"\n=== {time.strftime('%H:%M:%S')} New or changed: {', '.join(new) or 'files updated'} ===")
                time.sleep(1)  # let the copy finish
                try:
                    run_once(args, source="watch", quiet=True)
                except Exception as e:
                    print(f"  ! Run failed: {e}")
                seen = current
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("\nStopped watching.")


def main():
    ap = argparse.ArgumentParser(description="Invoice processing & bank reconciliation bot")
    ap.add_argument("--invoices", default=HERE / "sample_data" / "invoices", type=Path)
    ap.add_argument("--bank", default=HERE / "sample_data" / "bank_statement.csv", type=Path)
    ap.add_argument("--out", default=HERE / "output" / "reconciliation_report.xlsx", type=Path)
    ap.add_argument("--ai", action="store_true", help="read invoices with AI (Gemini or Claude)")
    ap.add_argument("--provider", choices=["gemini", "claude"], help="which AI to use with --ai")
    ap.add_argument("--watch", metavar="FOLDER", help="keep running and process new PDFs dropped in FOLDER")
    ap.add_argument("--interval", type=int, default=5, help="seconds between folder checks in --watch mode")
    args = ap.parse_args()
    watch(args) if args.watch else run_once(args)


if __name__ == "__main__":
    main()

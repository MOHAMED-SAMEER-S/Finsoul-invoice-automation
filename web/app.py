"""Web dashboard for the invoice bot.

    python web/app.py      ->  open http://localhost:5000
"""
import base64
import shutil
import sys
import tempfile
from pathlib import Path

from flask import Flask, jsonify, render_template, request, send_file

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from automation import history  # noqa: E402
from automation.env import load_env  # noqa: E402
from automation.extract import available_providers  # noqa: E402
from automation.pipeline import run  # noqa: E402

OUT_DIR = ROOT / "output"
OUT = OUT_DIR / "reconciliation_report.xlsx"
ZOHO = OUT_DIR / "zoho_books_bills.csv"
DB = OUT_DIR / "history.db"
SAMPLES = ROOT / "sample_data"
load_env()
LOGO = "data:image/png;base64," + base64.b64encode((Path(__file__).parent / "static" / "logo.png").read_bytes()).decode()

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024
state = {}


def demo():
    if "data" not in state:
        OUT_DIR.mkdir(exist_ok=True)
        state["data"] = run(SAMPLES / "invoices", SAMPLES / "bank_statement.csv", OUT, log=lambda *_: None,
                            history_db=DB, source="demo")
    return state["data"]


def fresh(data):
    """Latest history, audit log and done-state for the page."""
    data["history"] = history.recent_runs(DB)
    data["audit"] = history.audit_log(DB)
    data["done_keys"] = history.done_keys(DB)
    return data


@app.get("/")
def index():
    return render_template("dashboard.html", data=fresh(demo()), live=True, logo=LOGO, providers=available_providers())


@app.post("/api/run")
def api_run():
    pdfs = [f for f in request.files.getlist("invoices") if f.filename.lower().endswith(".pdf")]
    bank = request.files.get("bank")
    if not pdfs or not bank:
        return jsonify(error="Add at least one PDF invoice and one bank statement CSV."), 400
    tmp = Path(tempfile.mkdtemp())
    try:
        (tmp / "inv").mkdir()
        for i, f in enumerate(pdfs):
            f.save(tmp / "inv" / f"{i:03d}_{Path(f.filename).name}")
        bank.save(tmp / "bank.csv")
        provider = request.form.get("provider", "")
        state["data"] = run(tmp / "inv", tmp / "bank.csv", OUT, use_ai=bool(provider), provider=provider or None,
                            log=lambda *_: None, history_db=DB, source="upload")
        return jsonify(state["data"])
    except Exception as e:
        return jsonify(error=f"Could not process the files: {e}"), 400
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@app.post("/api/action")
def api_action():
    body = request.get_json(silent=True) or {}
    if not body.get("key"):
        return jsonify(error="key is required"), 400
    history.log_action(DB, str(body["key"])[:200], str(body.get("title", ""))[:300], bool(body.get("done")))
    return jsonify(audit=history.audit_log(DB), done_keys=history.done_keys(DB))


@app.get("/download")
def download():
    demo()
    return send_file(OUT, as_attachment=True, download_name="reconciliation_report.xlsx")


@app.get("/download/zoho")
def download_zoho():
    demo()
    return send_file(ZOHO, as_attachment=True, download_name="zoho_books_bills.csv", mimetype="text/csv")


if __name__ == "__main__":
    app.run(debug=False, port=5000)

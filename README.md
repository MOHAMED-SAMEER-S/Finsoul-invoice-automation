# Invoice Processing & Bank Reconciliation Bot

A small automation project for a Bahrain finance team. It reads supplier invoices (PDF), checks them for VAT and duplicate problems, matches them against the bank statement, and produces an Excel report. This is the kind of monthly work an accountant usually does by hand.

## What it does

| Step | What happens | Manual work it replaces |
|---|---|---|
| 1. Extract | Reads each PDF invoice and pulls out vendor, VAT no., invoice no., date, subtotal, VAT and total | Typing invoice data into Excel |
| 2. Validate | Checks VAT = 10% of subtotal (Bahrain rate), totals add up, VAT no. is 15 digits, and flags duplicate invoices | Checking each invoice by eye |
| 3. Reconcile | Matches each invoice to a bank payment, first by invoice number in the bank text, then by amount + fuzzy vendor name | Ticking the bank statement line by line |
| 4. Best actions | Ranks what to do next (recover VAT, block duplicate, chase missing invoice...) with email drafts | Deciding follow-ups and writing emails |
| 5. Report | Excel workbook (with logo) plus the web dashboard | Building the reconciliation sheet |

### AI mode (Gemini or Claude)
Rule-based reading only works for invoice layouts it knows. AI mode sends each invoice to **Gemini** or **Claude**, which returns the fields as JSON, so new vendor layouts, scanned PDFs and Arabic invoices work without new code. If the AI call fails, the bot falls back to rules so the batch keeps running.

1. `pip install -r requirements.txt`
2. Copy `.env.example` to `.env` and add your key, e.g. `GEMINI_API_KEY=...` (get one at Google AI Studio)
3. `python main.py --ai` or pick **Gemini AI** in the web app

Default models: `gemini-3.6-flash`, `claude-sonnet-5-5` (change with `GEMINI_MODEL` / `CLAUDE_MODEL` in `.env`). `.env` is in `.gitignore`, so the key never goes to GitHub.

## New in v3

| Feature | What it does |
|---|---|
| **VAT return summary** | Splits input VAT into claimable, on hold (invoice needs correcting) and excluded (duplicates), by period |
| **Payables aging** | Open balances by 0 / 1-30 / 31-60 / 61-90 / 90+ days late on 30-day terms |
| **Zoho Books export** | `output/zoho_books_bills.csv`, one row per line item, only for bills that passed every check |
| **Run history + audit log** | Every run and every "Mark done" / "Undo" saved in `output/history.db` (SQLite) |
| **Watch folder mode** | `python main.py --watch inbox --bank statement.csv` re-runs whenever a PDF lands in `inbox/` |

The VAT summary is a working aid for the accountant, not tax advice.

## Web dashboard

![Dashboard overview](docs/dashboard.png)

▶ **[Watch the 90-second demo](docs/finsoul_demo.mp4)**

`python web/app.py` then open http://localhost:5000

- FinSoul branding, finance-terminal background with a live-drawn market line and ticker
- Headline finding: how much money needs attention, with animated KPIs
- Pipeline view of the 5 bot steps
- **Best actions**: ranked by risk and money at stake, with ready-to-send vendor emails and a done tracker
- Reconciliation table with filters, plus the raw data the bot read
- Drag-and-drop your own PDFs + bank CSV, optional Claude AI mode, Excel download

`python main.py` also writes a stand-alone `output/dashboard.html` you can open without a server.

## Put it online (Streamlit Community Cloud)

1. Push this repo to GitHub
2. Go to share.streamlit.io, choose **Create app**, pick this repo, branch `main`, main file `streamlit_app.py`
3. Optional AI: in the app's **Settings > Secrets** add `GEMINI_API_KEY = "your-key"`
4. Deploy. You get a public link with the full dashboard, file upload in the sidebar, and Excel / Zoho downloads.

Run the same version locally with `streamlit run streamlit_app.py`.

## Run it

```bash
pip install -r requirements.txt
python generate_samples.py        # creates 8 sample invoices + bank statement
python main.py                    # rules mode (offline)

# optional: AI extraction
# put your key in .env instead (see .env.example)
python main.py --ai

# your own files
python main.py --invoices path/to/pdfs --bank statement.csv --out report.xlsx

# hands-free: process every PDF dropped into inbox/
python main.py --watch inbox --bank sample_data/bank_statement.csv
```

Bank statement CSV columns: `date, description, amount, reference`.

## What the demo data catches

| Problem planted in sample data | Result |
|---|---|
| Bahrain Logistics charged 125.000 VAT on 1,150.000 (should be 115.000) | **VAT calculation error**, overcharged 10.000 BHD |
| Gulf Office Supplies invoice GOS-2026-1041 received twice | **Duplicate blocked**, not paid twice |
| Muharraq Catering paid 120.000 instead of 123.750 | **UNDERPAID** by 3.750 |
| Al Manama Cleaning bank line has no invoice number | **Matched** by amount + vendor name |
| Diyar Print House invoice never paid | **UNPAID** |
| 342.000 paid to Al Khaleej Travel | **NO INVOICE FOUND** |

## Project structure

```
main.py                  run the full pipeline
generate_samples.py      create demo invoices and bank statement
automation/extract.py    PDF -> fields (rules or Claude)
automation/validate.py   VAT, totals, VAT no., duplicates
automation/reconcile.py  invoice <-> bank matching
automation/actions.py    ranked best actions + email drafts
automation/vat.py        VAT return summary
automation/aging.py      payables aging buckets
automation/exports.py    Zoho Books bill import CSV
automation/history.py    SQLite run history + audit log
automation/pipeline.py   runs all steps, returns JSON
automation/report.py     formatted Excel output
web/app.py               Flask dashboard with uploads
web/templates/           dashboard page
streamlit_app.py         online version for Streamlit Cloud
```

## Ideas to extend
- Read invoices straight from an email inbox and run every morning
- Push validated invoices into Zoho Books or Odoo through their APIs
- OCR for scanned or photographed invoices
- Email the vendor automatically when a VAT error is found

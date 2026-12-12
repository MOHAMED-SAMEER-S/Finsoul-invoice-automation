"""Streamlit front end for the invoice bot (for Streamlit Community Cloud).

    streamlit run streamlit_app.py

Upload invoice PDFs + a bank CSV in the sidebar (or use the sample data), and the
full dashboard is shown with Excel and Zoho Books downloads. For an AI key on
Streamlit Cloud, add GEMINI_API_KEY (or ANTHROPIC_API_KEY) under App settings > Secrets.
"""
import os
import shutil
import tempfile
from pathlib import Path

import streamlit as st

from automation.env import load_env
from automation.extract import available_providers
from automation.pipeline import run
from main import render_dashboard

HERE = Path(__file__).parent
st.set_page_config(page_title="FinSoul Invoice Bot", page_icon="📄", layout="wide", initial_sidebar_state="expanded")

# keys: local .env first, then Streamlit secrets
load_env()
try:
    for k in ("GEMINI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_MODEL", "CLAUDE_MODEL"):
        if k in st.secrets and not os.environ.get(k):
            os.environ[k] = str(st.secrets[k])
except Exception:  # no secrets file locally
    pass

st.markdown("""<style>
.block-container{padding:0 0 0 0!important;max-width:100%!important}
header[data-testid="stHeader"]{display:none}
[data-testid="stSidebar"]{background:#fff}
</style>""", unsafe_allow_html=True)


@st.cache_data(show_spinner=False)
def sample_run():
    out = Path(tempfile.mkdtemp()) / "report.xlsx"
    data = run(HERE / "sample_data" / "invoices", HERE / "sample_data" / "bank_statement.csv", out, log=lambda *_: None)
    return data, out.read_bytes(), (out.parent / "zoho_books_bills.csv").read_bytes()


def user_run(pdfs, bank, provider):
    tmp = Path(tempfile.mkdtemp())
    try:
        (tmp / "inv").mkdir()
        for i, f in enumerate(pdfs):
            (tmp / "inv" / f"{i:03d}_{Path(f.name).name}").write_bytes(f.getvalue())
        (tmp / "bank.csv").write_bytes(bank.getvalue())
        out = tmp / "out" / "report.xlsx"
        data = run(tmp / "inv", tmp / "bank.csv", out, use_ai=bool(provider), provider=provider or None, log=lambda *_: None)
        return data, out.read_bytes(), (out.parent / "zoho_books_bills.csv").read_bytes()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


with st.sidebar:
    st.image(str(HERE / "web" / "static" / "logo.png"), width=170)
    st.markdown("### Invoice Automation Bot")
    st.caption("Reads invoices, checks Bahrain VAT, matches the bank and ranks what to do next.")
    files = st.file_uploader("Invoice PDFs + bank statement CSV", type=["pdf", "csv"], accept_multiple_files=True,
                             help="CSV columns: date, description, amount, reference")
    has = available_providers()
    options = {"Rules (offline, free)": ""}
    if has["gemini"]:
        options["Gemini AI"] = "gemini"
    if has["claude"]:
        options["Claude AI"] = "claude"
    mode = st.selectbox("Read invoices with", list(options), index=1 if len(options) > 1 else 0)
    if len(options) == 1:
        st.caption("Add GEMINI_API_KEY in Secrets to enable AI reading.")
    go = st.button("Run the bot", type="primary", use_container_width=True)
    if st.button("Reset to sample data", use_container_width=True):
        st.session_state.pop("result", None)

if go:
    pdfs = [f for f in files or [] if f.name.lower().endswith(".pdf")]
    csvs = [f for f in files or [] if f.name.lower().endswith(".csv")]
    if not pdfs or len(csvs) != 1:
        st.sidebar.error("Add at least one PDF invoice and exactly one bank CSV.")
    else:
        with st.spinner("Reading invoices, checking VAT, matching the bank..."):
            try:
                st.session_state["result"] = user_run(pdfs, csvs[0], options[mode])
            except Exception as e:
                st.sidebar.error(f"Could not process the files: {e}")

data, xlsx, zoho = st.session_state.get("result") or sample_run()

with st.sidebar:
    st.divider()
    st.caption(f"Showing: {'your files' if 'result' in st.session_state else 'sample data'} · {data['kpis']['invoices']} invoices")
    st.download_button("Download Excel report", xlsx, "reconciliation_report.xlsx", use_container_width=True,
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    st.download_button("Download Zoho Books CSV", zoho, "zoho_books_bills.csv", mime="text/csv", use_container_width=True)

# The dashboard escapes every value read from PDFs/CSVs before it reaches the page.
html = render_dashboard(data, host="streamlit")
if hasattr(st, "iframe"):
    st.iframe(html, height=1900)
else:  # older Streamlit
    import streamlit.components.v1 as components
    components.html(html, height=1900, scrolling=True)

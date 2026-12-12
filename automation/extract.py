"""Step 1: read invoice PDFs and pull out the key fields.

Modes:
  * rules (default) - pdfplumber text + regular expressions, works offline
  * ai              - sends the invoice to an AI model and gets structured JSON back,
                      so it also works on new layouts and scanned PDFs.
                      Providers: Gemini (GEMINI_API_KEY) or Claude (ANTHROPIC_API_KEY).
"""
import base64
import json
import os
import re
from dataclasses import dataclass, asdict, field
from pathlib import Path

import pdfplumber

FIELDS = ["vendor", "vat_number", "invoice_no", "invoice_date", "subtotal", "vat", "total"]


@dataclass
class Invoice:
    file: str
    vendor: str = ""
    vat_number: str = ""
    invoice_no: str = ""
    invoice_date: str = ""
    subtotal: float = 0.0
    vat: float = 0.0
    total: float = 0.0
    method: str = "rules"
    missing: list = field(default_factory=list)
    lines: list = field(default_factory=list)  # [{"item", "qty", "rate", "amount"}]

    def to_dict(self):
        d = asdict(self)
        d["missing"] = ", ".join(self.missing)
        d["duplicate_of"] = getattr(self, "duplicate_of", "")
        return d


def pdf_text(path: Path) -> str:
    with pdfplumber.open(path) as pdf:
        return "\n".join((p.extract_text() or "") for p in pdf.pages)


def _num(s: str) -> float:
    return round(float(s.replace(",", "")), 3)


def _find(pattern, text, flags=re.I):
    m = re.search(pattern, text, flags)
    return m.group(1).strip() if m else ""


def extract_rules(path: Path, text: str) -> Invoice:
    inv = Invoice(file=path.name)
    # vendor = first line that isn't just a document heading like "TAX INVOICE"
    for line in text.splitlines():
        line = re.sub(r"\b(TAX\s+)?INVOICE\b", "", line, flags=re.I).strip()
        if line:
            inv.vendor = line
            break
    inv.vat_number = _find(r"VAT\s*Registration\s*No[:\s]*([0-9]{9,15})", text)
    inv.invoice_no = _find(r"Invoice\s*No[:\s]*([A-Z0-9/\-]+)", text)
    inv.invoice_date = _find(r"Invoice\s*Date[:\s]*(\d{4}-\d{2}-\d{2})", text)
    money = r"(?:BHD\s*)?([\d,]+\.\d{2,3})"
    for attr, label in [("subtotal", r"Subtotal"), ("vat", r"VAT\s*\d+%"), ("total", r"Total\s*Due")]:
        v = _find(label + r"[:\s]*" + money, text)
        if v:
            setattr(inv, attr, _num(v))
    # line items: "<description> <qty> <unit price> <amount>"
    for m in re.finditer(r"^(.+?)\s+(\d+(?:\.\d+)?)\s+([\d,]+\.\d{2,3})\s+([\d,]+\.\d{2,3})\s*$", text, re.M):
        if re.search(r"subtotal|total|vat", m.group(1), re.I):
            continue
        inv.lines.append({"item": m.group(1).strip(), "qty": float(m.group(2)),
                          "rate": _num(m.group(3)), "amount": _num(m.group(4))})
    return inv


PROMPT = (
    "Extract these fields from the invoice and reply with ONLY a JSON object, no other text. "
    "Keys: vendor, vat_number, invoice_no, invoice_date (YYYY-MM-DD), subtotal, vat, total "
    "(numbers, no currency), and lines: a list of {item, qty, rate, amount} for each line item. "
    "Use \"\" or 0 if a field is not present. The invoice may be in English or Arabic."
)
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.6-flash")
CLAUDE_MODEL = os.environ.get("CLAUDE_MODEL", "claude-sonnet-5-5")


def _gemini_key():
    return os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")


def available_providers():
    return {"gemini": bool(_gemini_key()), "claude": bool(os.environ.get("ANTHROPIC_API_KEY"))}


def pick_provider(requested=None):
    """Return 'gemini' or 'claude' (whichever has a key), or None."""
    has = available_providers()
    requested = (requested or os.environ.get("AI_PROVIDER") or "").lower()
    if requested in has:
        return requested if has[requested] else None
    return next((p for p in ("gemini", "claude") if has[p]), None)


def ask_gemini(path: Path, text: str) -> str:
    from google import genai  # pip install google-genai
    from google.genai import types

    client = genai.Client(api_key=_gemini_key())
    if text.strip():
        contents = f"{PROMPT}\n\n<invoice>\n{text}\n</invoice>"
    else:  # scanned PDF with no text layer: let Gemini read the PDF itself
        contents = [types.Part.from_bytes(data=path.read_bytes(), mime_type="application/pdf"), PROMPT]
    resp = client.models.generate_content(
        model=GEMINI_MODEL, contents=contents,
        config=types.GenerateContentConfig(response_mime_type="application/json"))
    return resp.text


def ask_claude(path: Path, text: str) -> str:
    import anthropic  # pip install anthropic

    client = anthropic.Anthropic()
    if text.strip():
        content = f"{PROMPT}\n\n<invoice>\n{text}\n</invoice>"
    else:  # scanned PDF: send the document itself
        content = [{"type": "document", "source": {"type": "base64", "media_type": "application/pdf",
                                                   "data": base64.b64encode(path.read_bytes()).decode()}},
                   {"type": "text", "text": PROMPT}]
    msg = client.messages.create(model=CLAUDE_MODEL, max_tokens=1500, messages=[{"role": "user", "content": content}])
    return msg.content[0].text


def parse_ai_json(path: Path, raw: str, provider: str) -> Invoice:
    raw = raw.strip()
    raw = raw[raw.find("{"): raw.rfind("}") + 1]
    data = json.loads(raw)
    inv = Invoice(file=path.name, method=provider)
    for k in FIELDS:
        if k in data and data[k] not in (None, ""):
            val = data[k]
            if k in ("subtotal", "vat", "total"):
                val = _num(str(val))
            setattr(inv, k, str(val).strip() if isinstance(val, str) else val)
    for ln in data.get("lines") or []:
        try:
            inv.lines.append({"item": str(ln.get("item", "")), "qty": float(ln.get("qty") or 1),
                              "rate": _num(str(ln.get("rate") or 0)), "amount": _num(str(ln.get("amount") or 0))})
        except (TypeError, ValueError, AttributeError):
            pass
    return inv


def extract_invoice(path: Path, provider: str = None) -> Invoice:
    """provider None = rules only; 'gemini' or 'claude' = AI first, rules as fallback."""
    text = pdf_text(path)
    inv = None
    if provider:
        try:
            raw = ask_gemini(path, text) if provider == "gemini" else ask_claude(path, text)
            inv = parse_ai_json(path, raw, provider)
        except Exception as e:  # fall back to rules so the batch never stops
            print(f"  ! {provider} extraction failed for {path.name} ({e}); using rules")
    if inv is None:
        inv = extract_rules(path, text)
    inv.missing = [f for f in FIELDS if not getattr(inv, f)]
    return inv


def extract_folder(folder: Path, use_ai: bool = False, provider: str = None) -> list[Invoice]:
    chosen = None
    if use_ai:
        chosen = pick_provider(provider)
        if not chosen:
            print("  ! No AI key found (set GEMINI_API_KEY or ANTHROPIC_API_KEY in .env) - running in rules mode")
        else:
            print(f"  Reading invoices with {chosen.title()} "
                  f"({GEMINI_MODEL if chosen == 'gemini' else CLAUDE_MODEL})")
    return [extract_invoice(p, chosen) for p in sorted(folder.glob("*.pdf"))]

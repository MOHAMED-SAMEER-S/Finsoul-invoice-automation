"""Tiny .env loader (no extra package needed).

Put your keys in a file called .env in the project folder, one per line:
    GEMINI_API_KEY=your-key-here
Values already set in the environment win. Never commit .env to GitHub.
"""
import os
from pathlib import Path


def load_env(path=Path(__file__).resolve().parent.parent / ".env"):
    path = Path(path)
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        os.environ.setdefault(key.strip(), val.strip().strip('"').strip("'"))

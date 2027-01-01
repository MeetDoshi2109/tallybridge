"""Print bank-detection signal breakdown for the real samples."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import re
from app.modules.document_parser.parser import DocumentParser
from app.modules.bank_detection.detector import BANK_PROFILES

_HEADER_CHARS = 6000


def _compile_keyword_re(keywords):
    ordered = sorted(keywords, key=len, reverse=True)
    return re.compile(r"(?<![a-z0-9])(?:" + "|".join(re.escape(k) for k in ordered) + r")(?![a-z0-9])")


def _compile_ifsc_re(prefixes):
    return re.compile(r"(?<![A-Z0-9])(?:" + "|".join(re.escape(p) for p in prefixes) + r")0[A-Z0-9]{6}(?![A-Z0-9])")


KRE = {c: _compile_keyword_re(p["keywords"]) for c, p in BANK_PROFILES.items()}
IRE = {c: _compile_ifsc_re(p["ifsc"]) for c, p in BANK_PROFILES.items()}

SAMPLES = [
    "../docs/samplestatment/akola janta statement till sept 26.xls",
    "../docs/samplestatment/indian bank arpil-sept 26.xlsx",
]

for rel in SAMPLES:
    path = Path(rel)
    ftype = "XLS" if path.suffix.lower() == ".xls" else "XLSX"
    text = DocumentParser().extract_text(path, ftype) or ""
    lower = text.lower()
    header, tail = lower[:_HEADER_CHARS], lower[_HEADER_CHARS:]
    print("=" * 70)
    print(path.name, "chars:", len(text))
    print("HEADER PREVIEW:", repr(text[:400]))
    for code, p in BANK_PROFILES.items():
        hkw = [m.group(0) for m in KRE[code].finditer(header)]
        tkw = [m.group(0) for m in KRE[code].finditer(tail)]
        ifsc = IRE[code].findall(text.upper())
        if hkw or tkw or ifsc:
            s = sum(len(m) * 3 for m in hkw) + sum(len(m) for m in tkw) + (40 if ifsc else 0)
            print(f"  {code:9s} score={s:4d} hdr_kw={hkw[:6]} tail_kw={len(tkw)} ifsc={sorted(set(ifsc))[:4]}")

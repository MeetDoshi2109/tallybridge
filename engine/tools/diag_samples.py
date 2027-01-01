"""Diagnostic: run detection + parsing over the real-world bank samples."""
import sys, traceback
from pathlib import Path

sys.path.insert(0, r"c:\Users\Asus\OneDrive\Desktop\trial21\engine")

from app.modules.document_parser.encryption import is_encrypted, PROTECTABLE_TYPES
from app.modules.document_parser.parser import DocumentParser, validate_source
from app.modules.bank_detection.detector import BankDetector
from app.modules.bank_detection.parsers import normalise_row
from app.modules.transaction_engine.normaliser import TransactionNormaliser

SAMPLES = Path(r"c:\Users\Asus\OneDrive\Desktop\trial21\docs\samplestatment")

EXT = {".pdf": "PDF", ".xlsx": "XLSX", ".xls": "XLS", ".csv": "CSV"}

for f in sorted(SAMPLES.iterdir()):
    ft = EXT.get(f.suffix.lower())
    if not ft:
        continue
    print("=" * 70)
    print(f"{f.name}  [{ft}]  {f.stat().st_size/1024:.0f} KB")
    try:
        validate_source(str(f), ft)
        print("  validate: OK")
    except Exception as e:
        print(f"  validate: {type(e).__name__}: {e}")
        continue
    try:
        enc = is_encrypted(f, ft) if ft in PROTECTABLE_TYPES else False
        print(f"  is_encrypted: {enc}")
    except Exception as e:
        print(f"  is_encrypted: {type(e).__name__}: {e}")
        continue
    if enc:
        print("  -> ENCRYPTED (skipping parse; needs password)")
        continue
    try:
        parser = DocumentParser()
        rows = parser.parse(str(f), ft)
        text = parser.extract_text(str(f), ft)
        bank = BankDetector().detect(text, filename=f.name)
        norm = [normalise_row(r, bank) for r in rows]
        normaliser = TransactionNormaliser()
        txs = [t for t in (normaliser.normalise(r, "f1", "BANK_STATEMENT") for r in norm) if t]
        print(f"  bank: {bank}  raw_rows: {len(rows)}  txs: {len(txs)}  text_chars: {len(text)}")
        if txs[:2]:
            for t in txs[:2]:
                print(f"    ex: {t['transaction_date']} dr={t['debit_paise']} cr={t['credit_paise']} {t['narration'][:50]!r}")
    except Exception as e:
        print(f"  PARSE ERROR: {type(e).__name__}: {e}")
        traceback.print_exc()

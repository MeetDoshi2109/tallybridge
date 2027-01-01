"""Deep-dive diagnostic for the .xls sample returning 0 transactions."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd

from app.modules.document_parser.excel_parser import ExcelParser
from app.modules.bank_detection.parsers import normalise_row, normalise_label
from app.modules.transaction_engine.normaliser import TransactionNormaliser

SAMPLE = Path("..") / "docs" / "samplestatment" / "akola janta statement till sept 26.xls"

print("=" * 70)
print("SHEETS:")
all_sheets = pd.read_excel(SAMPLE, sheet_name=None, header=None)
for name, df in all_sheets.items():
    print(f"  '{name}' shape={df.shape}")
    print(df.head(12).to_string())
    print("-" * 40)

print("=" * 70)
parser = ExcelParser()
rows = parser.parse(SAMPLE)
print("parser rows:", len(rows))
for r in rows[:5]:
    print("  ", {k: v for k, v in r.items()})
print("...")
for r in rows[-2:]:
    print("  ", {k: v for k, v in r.items()})

print("=" * 70)
norm = [normalise_row(r, "GENERIC") for r in rows]
print("normalised sample:", norm[:3])

print("=" * 70)
n = TransactionNormaliser()
txs = [t for t in (n.normalise(r, "f1", "BANK_STATEMENT") for r in norm) if t]
print("txs:", len(txs))
for t in txs[:3]:
    print("  ", t)

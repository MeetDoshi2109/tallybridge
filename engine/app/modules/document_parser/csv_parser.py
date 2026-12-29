"""
CSV parser — handles comma and semicolon delimiters, BOM encoding.
"""
import logging
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)


class CSVParser:

    def parse(self, path: Path) -> list[dict]:
        for sep in (",", ";", "\t"):
            try:
                df = pd.read_csv(str(path), sep=sep, encoding="utf-8-sig", low_memory=False)
                if df.shape[1] > 1:
                    df.columns = [str(c).strip().lower() for c in df.columns]
                    df = df.dropna(how="all")
                    return df.to_dict(orient="records")
            except Exception:
                continue
        logger.error("CSV parse failed for %s", path.name)
        return []

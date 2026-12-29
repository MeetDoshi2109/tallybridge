# AI Training

Training data and scripts for the narration classifier.

**Important:** Do not begin model training until:
1. The transaction extraction pipeline is stable and validated.
2. At least 500 approved ledger mappings are collected from real accounting data.

## Planned approach

- Export approved `transaction.narration → ledger_name` pairs from the DB.
- Fine-tune a lightweight text classification model (e.g. scikit-learn TF-IDF + LogisticRegression, or a small sentence-transformer).
- Evaluate on held-out accounting data before replacing the keyword classifier.
- The keyword classifier in `app/ai/classifier.py` remains the fallback at all times.

## Files (to be added)

- `export_training_data.py` — exports approved mappings from SQLite to CSV
- `train.py`               — trains and serialises the model
- `evaluate.py`            — computes precision/recall on test set
- `model/`                 — serialised model artefacts (not committed to git)

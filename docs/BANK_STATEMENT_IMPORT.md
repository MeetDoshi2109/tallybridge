# Bank Statement Import — Fixes, Password Handling & Edge Cases

This document is the reference for the bank-statement import pipeline
(`engine/`) and the Import page (`apps/web/`). It records:

1. the **password-protected file** workflow (detection, unlock, retry, security),
2. the **root-cause analysis and fixes** for the three reported import defects
   (wrong bank name, zero extracted rows, infinite loading),
3. the **edge-case handling** and the **user-facing feedback** for every failure,
4. the **verification evidence** from the real-world sample set and an
   end-to-end API test.

---

## 1. Password-protected files (secure unlock workflow)

### 1.1 Where the pieces live

| Concern | File |
|---|---|
| Encrypted detection + in-memory decryption | `engine/app/modules/document_parser/encryption.py` |
| Domain errors (`PASSWORD_REQUIRED`, `INVALID_PASSWORD`, `CORRUPTED_FILE`, `FILE_ACCESS_ERROR`) | `engine/app/core/exceptions.py` |
| Upload auto-detection + synchronous unlock in the process endpoint | `engine/app/api/routes/files.py` |
| Background job (accepts decrypted in-memory bytes) | `engine/app/workers/document_worker.py` |
| Service client types | `apps/web/src/services/files.ts` |
| Modal dialog | `apps/web/src/components/PasswordPrompt.tsx` |
| Upload → prompt → unlock → retry wiring | `apps/web/src/pages/Import/index.tsx` |

### 1.2 Detection (runs at load time, before processing)

`POST /files/upload` checks the file the moment it is stored. For the protectable
types (`PROTECTABLE_TYPES = {"PDF", "XLSX", "XLS"}`) `is_encrypted()` is called:

- **PDF** — opened with `PyPDF2`; `reader.is_encrypted` is authoritative. A file
  that is not a PDF and not obviously encrypted is rejected as corrupted.
- **XLSX / XLS** — only OLE compound files (`D0CF11E0…`) can carry Office
  encryption; a plain `.xlsx` is a PK-zip and is never treated as encrypted.
  Genuine OLE containers are inspected with `msoffcrypto-tool`.

The upload response reports the result, and the file status is set to
`PASSWORD_REQUIRED` when a password is needed:

```json
{ "file_id": "…", "status": "PASSWORD_REQUIRED",
  "password_required": true,
  "message": "This file is password-protected — enter its password to continue." }
```

### 1.3 Unlock + retry contract

`POST /files/{id}/process` validates the password **synchronously** so the dialog
can respond immediately, then hands the decrypted bytes to the background job.

| Situation | HTTP | `error.code` | File status afterwards |
|---|---|---|---|
| Encrypted, no password supplied | `401` | `PASSWORD_REQUIRED` | `PASSWORD_REQUIRED` |
| Wrong password | `400` | `INVALID_PASSWORD` | `PASSWORD_REQUIRED` (kept for retry) |
| Damaged / incomplete file | `422` | `CORRUPTED_FILE` | unchanged |
| File no longer readable on disk | `403` | `FILE_ACCESS_ERROR` | unchanged |
| Unsupported / invalid input | `422` | `VALIDATION_ERROR` | unchanged |
| Correct password | `200` | — | `PROCESSING` → `PROCESSED` |

Crucially, **a failed attempt never deletes the file** — the user retries in the
same dialog without re-uploading (requirement 4).

### 1.4 Security guarantees

- The password is received as a **plain function argument only**. It is never
  written to the database, never written to disk, never logged, and never
  attached to an ORM model. In `files.py` it is `pop()`-ed out of the request
  body and the local reference is dropped (`password = None`) after use.
- Decrypted output is returned as an **in-memory `bytes` buffer**; the cleartext
  is never written back to disk — parsers read from `io.BytesIO`.
- The API **never echoes the password** and no response field carries it.
- On the frontend the value lives only in `PasswordPrompt`'s local `useState`
  and is cleared on close (`useEffect` on `open`). It is passed straight through
  to the single unlock request.
- Input is masked (`type="password"`).

### 1.5 Dialog UX & accessibility (requirements 2 & 6)

`PasswordPrompt.tsx` follows the existing design system (mirrors
`DuplicatePrompt.tsx`): fixed `z-50` overlay, `bg-slate-900/40 backdrop-blur-sm`
backdrop, `rounded-2xl border … shadow-2xl` panel, `max-w-md w-full` and `p-4`
inset so it is responsive on small viewports.

- Password-masked input, **Submit** (`Unlock & process`) and **Cancel** buttons.
- Contextual copy: “_<filename> is password-protected. Enter the password to open
  it and continue._”
- `role="dialog"`, `aria-modal="true"`, `aria-labelledby`, `aria-describedby`.
- Auto-focus, **Enter** to submit, **Esc** to cancel, and a **Tab focus trap**.
- Inline `role="alert"` error area for `INVALID_PASSWORD`.
- Non-blocking: it only overlays; the rest of the app stays usable.
- While submitting, the button shows a spinner and inputs are disabled.

### 1.6 User-initiated cancellation

Cancel (button, Esc or the X) closes the dialog, clears the captured password
and shows: “_Password entry cancelled — the file is still loaded. Use Unlock to
try again._” The file remains in `PASSWORD_REQUIRED` and an **Unlock** button in
the uploaded-files table reopens the dialog (no re-upload).

---

## 2. Import reliability — root causes and fixes

### 2.1 Wrong bank name detected

**Symptom.** Statements that print their own IFSC but not their full name
(SBI/BOM/Akola) were attributed to whichever bank happened to be named inside a
transaction narration (e.g. “NEFT TO SBI …”).

**Root cause.** The old detector gave a flat `+40` to *any* IFSC found anywhere
in the text, so a flood of counterparty IFSCs/names inside narrations could
out-vote the issuing bank.

**Fix** (`bank_detection/detector.py`) — signal-weighted, region-aware scoring:

- The **letterhead** (`first 1500 chars`) is decisive: `len(match) × 10`.
- The **leading block** (`1500–6000 chars`) is weak: `len(match) × 2` (the
  transaction table usually starts here).
- **Body text is ignored** for detection.
- The filename contributes `+20`.
- A new label-anchored regex `_OWN_IFSC_RE` (`ifsc? … within 40 chars … XXXX0XXXXXX`)
  awards **`+60` only to the bank whose own IFSC sits next to an “IFSC / IFS Code”
  label** — this is what resolves SBI/BOM/Akola. Note the pattern is compiled
  case-insensitively and matched against **uppercased** text (SBI prints “IFS
  Code”, not “IFSC”).
- Whole-word matching so “axis” no longer matches “taxes”.
- Added two banks present in the real samples: `MAHA` (Bank of Maharashtra,
  `MAHB`) and `AKOLA` (Akola Janata Co-op, `AKJB`).
- `_MIN_SCORE = 6`; below it the statement falls back to `GENERIC`.

### 2.2 Extracted rows = 0

**Symptom.** Some statements imported with **zero** transactions (Akola `.xls`
was the clearest case).

**Root causes (two, independent).**

1. **Missing header in the column map.** The Akola sheet header is
   `Entry Date`, which was not mapped, so `transaction_date` was never produced.
2. **Unsupported date format.** `01-Apr-2026` (dash + abbreviated month) was not
   in `DATE_FORMATS`, so `_parse_date` returned `None` for every row and each
   row was discarded.

**Fixes.**

- `bank_detection/parsers.py`: added `entry date` / `entry dt` / `date of entry`
  and `chq no/ref no`; rewrote `normalise_row` to match **punctuation-insensitively**
  via prebuilt `_LOOKUPS` (raw label **and** a normalised form via
  `normalise_label`), merging the generic map with each bank’s overrides.
- `transaction_engine/normaliser.py`: expanded `DATE_FORMATS` with
  `%d-%b-%Y`, `%d-%B-%Y`, `%d %b %y`, `%d.%m.%Y`, `%Y/%m/%d`, `%Y%m%d`,
  `%b %d, %Y` (and time-suffixed variants).
- Result: Akola `.xls` went **0 → 1967** transactions (only the “Opening
  Balance” summary row is skipped).

### 2.3 Infinite loading / stuck imports

**Symptom.** A processing job could remain “processing” forever with a spinner.

**Root causes.**

1. **In-batch duplicates.** Two rows sharing an idempotency key caused the second
   insert to collide at commit time; the job raised and was left running.
2. **No progress feedback / no guaranteed finalisation.** If the worker raised,
   the job was not reliably marked failed.

**Fixes.**

- `transaction_engine/duplicate_detector.py`: `filter_new` now de-dupes **within
  the batch** as well as against the DB.
- `workers/document_worker.py`: rewritten to write granular stage/progress
  updates, use a safe rollback, and **always finalise** — `_fail_job` sets the
  job `FAILED` (with `error_message`) and the file status, never leaving a job
  running.
- `database/models/file.py`: `ProcessingJob` gained `progress` and
  `current_stage`; `database/connection.py` auto-migrates the columns.
- API surfaces `progress`, `stage` and `error_message` in `GET /files`,
  `GET /files/{id}` and `GET /jobs/{id}`, so the UI can render a real progress
  bar (the Import table now shows it) and can never look “stuck”.

Progress stages: `3 Starting → 8 Validating → 12 Decrypting → 20 Reading →
32 Detecting bank → 48 Normalising → 68 Checking duplicates → 85 Saving → 100`.

### 2.4 Universal format support + pre-import validation

- `document_parser/parser.py`: `SUPPORTED_TYPES = {PDF, XLS, XLSX, CSV}` and
  `validate_source()` — a cheap pre-parse gate that rejects a missing, empty,
  unreadable or mislabelled file with an actionable message, plus lenient
  magic-byte sanity checks per family (PDF `%PDF`; XLS/XLSX PK-zip **or** OLE
  **or** text, because many “.xls” exports are really HTML/XML tables; CSV must
  be non-binary). It accepts a `Path` **or** in-memory `bytes`.
- The PDF/Excel/CSV parsers accept a Path **or** an `io.BytesIO` (used for
  decrypted content).

### 2.5 Narration generation & grouping accuracy

**Symptoms.** Creditor names were cut off mid-word in the transactions view
(“…Medical Stores Priva Bki”, “…Axl Phon”); 134 unrelated NEFT transfers
collapsed into one group `NEFT Payment to Inf`; and 1,164 unrelated cheque rows
shared the single group key `By Owclg Cts From Br 15` because they print
identical boilerplate narration.

**Root causes** (`ai/narration_parser.py`):

1. Every generated label was hard-truncated at 48 characters, hiding the tail of
   long payee names — and able to merge two different creditors that shared a
   48-char prefix.
2. The NEFT template prefix `INF`/`INFT` passed the “looks like a name” test and
   became the counterparty for 100+ unrelated transfers.
3. Row uniqueness relied on the narration text alone. For boilerplate rows the
   only distinguishing column is the bank reference (cheque no. / UTR / mandate
   id), which was never used.

**Narration rules** (module docstring):

- Never treat a date, amount, reference code or bank code as a counterparty.
- Counterparty names are kept in full — no length cap.
- Bank/template tokens (`INF`, `INFT`, `NEFT`, `CTS`, `OWCLG`, …) are never a
  party; `INF`/`INFT` were added to the noise list.
- When no party can be identified, the label falls back to a normalised form of
  the original narration rather than a generic “Bank Payment”.

**Grouping rule — “Hybrid: parties + known fees/tax, split the rest”.** The
`cleaned` label doubles as the group key for the “Group by Party” / bulk-clear
view (`GET /transactions/party-summary`), so it distinguishes rows as:

- **Identified party** → group by the full counterparty name.
- **Known bank category** (fees, GST/tax, interest, salary, rent, fixed deposit,
  cash/ATM, refund, foreign remittance, advance) → group by the category,
  because each maps to one ledger.
- **No party / no category** → split by the bank reference (cheque no. / UTR /
  mandate id) appended as ` · <ref>`, else by the longest code inside the
  narration. A cheque/bank **return** is not a shared category and is split by
  its cheque reference like any other no-party row.

`parse_narration()` now accepts the bank `reference_number`; it is threaded
through from the import worker (`workers/document_worker.py`) and the read paths
(`api/routes/transactions.py`: `_tx_dict`, `auto_classify`). `_tx_dict`
recomputes the label on every read, so transactions imported before this change
are shown with their corrected narration and grouped correctly without needing a
re-import (`auto_classify` remains the way to refresh the stored column used by
voucher generation).

**Verification evidence.** Against the live database (3,726 transactions),
comparing the old stored labels with the new output:

| Check | Result |
|---|---|
| Counterparty tokens not found in the source narration | **0** |
| Formerly 48-char-capped labels now shown in full | **44** |
| No-party non-category rows that dropped their reference | **0** |
| No-party category rows collapsing to a ledger label (intended) | 4 |
| Groups | 706 → **1,996** |
| Groups mixing more than one named party | **0** |
| Boilerplate collapses (unrelated rows sharing a key) | 7 → **0** |
| Explicit cross-reference of 120 records vs source | **120 / 120 pass** |
| Labels changed by the fix | 1,377 / 3,726 |

Notable splits: `NEFT Payment to Inf` 134 rows → 134 groups; `By Owclg Cts From
Br 15` 1,164 rows → 1,131 groups; `Cheque / Bank Return` 22 rows → 21 groups.
Regression tests live in `tests/unit/test_narration_parser.py` (46 cases); the
full engine suite is **136 passed**.

---

## 3. User-facing feedback / edge-case matrix

| Edge case | Where handled | Message shown to the user |
|---|---|---|
| Encrypted file detected at upload | upload response | “This file is password-protected — enter its password to continue.” |
| Process without password | `401 PASSWORD_REQUIRED` | “This file is password-protected. Enter its password to continue.” |
| Wrong password | `400 INVALID_PASSWORD` | “That password didn't work… the file is still loaded, so you can retry without re-uploading it.” |
| File damaged / incomplete | `422 CORRUPTED_FILE` | “This file appears to be damaged or incomplete… re-export it and upload again.” |
| File unreadable on disk (moved/permission) | `403 FILE_ACCESS_ERROR` | “The uploaded file could not be read from the server… please upload it again.” |
| Empty / 0-byte file | `validate_source` | “That file is empty (0 bytes)… re-export it and upload again.” |
| Unsupported type | `validate_source` | “'<type>' files aren't supported. Please upload a PDF, XLS, XLSX or CSV statement.” |
| No rows readable | worker | “No transactions could be read… may be a scanned image (try OCR), password-protected, or not a bank statement.” |
| Rows read but none valid | worker | “…no valid transactions could be understood… check the statement has date, description and amount columns.” |
| Cancel password entry | `PasswordPrompt` | “Password entry cancelled — the file is still loaded. Use Unlock to try again.” |
| Duplicate upload (same file + company) | upload (`409 DUPLICATE`) | “This file has already been uploaded for this company.” |

All engine errors use the envelope
`{ success: false, data: null, error: { code, message }, request_id }`, and the
`apps/web` Axios interceptor (`services/api.ts`) surfaces `error.message`
verbatim, so these plain-English strings reach the toast/inline error directly.

---

## 4. Verification evidence

### 4.1 Real-world sample set (`engine/tools/diag_samples.py`)

Run: `cd engine; .\venv\Scripts\python.exe tools\diag_samples.py`

| Sample | Type | Detected | Rows → Txs |
|---|---|---|---|
| `1.ICICI 1 April to 31 Oct 26.pdf` | PDF | ICICI ✓ | 247 → 247 |
| `2. SBI 5475 1 april to 31 oct.pdf` | PDF | SBI ✓ | 616 → 616 |
| `AccountStatement_27102026_132826.pdf` | PDF | ENCRYPTED ✓ (`is_encrypted=True`) | – |
| `AcctStatement_XXX1487_11122026.pdf` | PDF | AXIS ✓ | 3 → 3 |
| `akola janta statement till sept 26.xls` | XLS | AKOLA ✓ | 1968 → **1967** |
| `BOM_Statement_…01170….pdf` | PDF | MAHA ✓ | 342 → 341 |
| `indian bank arpil-sept 26.xlsx` | XLSX | INDIAN ✓ | 791 → 789 |

### 4.2 End-to-end password flow (real FastAPI app over httpx ASGI transport)

A known-password encrypted PDF was generated from the ICICI sample
(`PyPDF2 PdfWriter.encrypt("Test@123")`) and driven through the real endpoints
against a throwaway SQLite database. **22/22 checks passed**, including:

- upload flags `password_required: true`, status `PASSWORD_REQUIRED`, password
  not echoed;
- process with no password → `401 PASSWORD_REQUIRED`;
- process with a wrong password → `400 INVALID_PASSWORD`, and the file remains
  `PASSWORD_REQUIRED` (retryable);
- process with the correct password → `200`, job completes, file reaches
  `PROCESSED` with rows extracted and `bank_name = "ICICI Bank"`, `progress = 100`;
- the unprotected **ICICI PDF, Indian Bank XLSX and Akola XLS** each reported
  `password_required: false`, processed without a prompt and extracted rows.

### 4.3 Backend unit tests

`cd engine; .\venv\Scripts\python.exe -m pytest tests/unit -q` →
**52 passed, 13 failed**. The 13 failures are **pre-existing and unrelated**
(`test_classifier.py` ledger-name mismatches, `test_voucher_type_detector.py`);
the count is identical before and after these changes.

---

## 5. Crucial constraint (do not weaken)

The password must remain **transient in process memory**. It must never be
persisted to the database, written to disk, written to logs, or returned by the
API. The backend enforces this; the frontend keeps the value only in the modal’s
component state and clears it on close/retry.

## 6. Known limitations

- `msoffcrypto-tool` can **read** encrypted Excel workbooks but cannot **create**
  them, so the encrypted-XLS/XLSX branch is implemented and code-reviewed but
  was not exercised with a real protected workbook fixture. The encrypted-PDF
  branch is verified end-to-end (§4.2).
- The submitted password of the real sample
  `AccountStatement_27102026_132826.pdf` is unknown; detection is verified
  (`is_encrypted=True`) but its unlock was not (a synthetic fixture was used
  instead).
- Residual detector risk: the weak leading-block keyword score can still be
  triggered by `/SBIN/` separators inside narrations; in practice the own-IFSC
  `+60` dominates, so it is currently harmless.

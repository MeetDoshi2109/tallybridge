# TallyBridge — Product Requirements

## Product definition

TallyBridge converts financial documents into accounting vouchers compatible with TallyPrime and Tally.ERP 9.

**Primary objective:** Convert bank statements and Excel accounting files into accurate, reviewable Tally vouchers with minimal manual intervention.

## Workflows

### Workflow A — Bank statement to Tally
Import PDF / Excel / CSV → extract transactions → suggest ledgers → review → generate vouchers → import to Tally.

### Workflow B — Excel accounting to Tally
Upload accounting Excel → map columns → validate entries → generate vouchers → import to Tally.

## Target users

Accountants and finance teams using TallyPrime or Tally.ERP 9 on Windows who currently import bank statements manually.

## Acceptance criteria for v1.0

- [ ] Windows installer works on Windows 10 and Windows 11
- [ ] Application starts without internet
- [ ] Python engine starts automatically
- [ ] PDF, Excel, CSV files upload and process correctly
- [ ] Scanned PDFs process via OCR
- [ ] Extracted transactions can be edited before voucher generation
- [ ] Ledger recommendations appear for each transaction
- [ ] Payment, Receipt, Contra, Journal vouchers generate correctly
- [ ] TallyPrime XML import works
- [ ] Tally.ERP 9 XML import works
- [ ] TallyPrime JSON adapter tested on Release 7.0+
- [ ] Imported voucher counts verified from Tally response (not HTTP status)
- [ ] Duplicate import prevention works
- [ ] Local backup can be restored
- [ ] Cloud services remain optional
- [ ] Audit history is maintained

## Out of scope for v1.0

- Enterprise multi-user concurrent access
- Mobile or web interface
- Direct Tally TDL customisation
- Automated AI model retraining

# National Data Verification & Quality Report

- **Audit Date:** 2026-12-11
- **Total Destinations Audited:** 3533
- **Verified / Live Destinations:** 2022
- **Pending Verification Destinations:** 1505
- **Verified Destinations with NULL GPS:** 0
- **Duplicate (State + District + Exact Name) Groups:** 0

## Verification Controls Enforced
1. Strict state bounding-box validation (`STATE_GEO_BOUNDS`) rejects out-of-state coordinates during import.
2. Records lacking verified GPS coordinates or official/encyclopedic source URLs are stored strictly as `PENDING`.
3. Duplicate detection checks both normalized titles and `< 80m` geographic proximity within each district.
4. Existing Kerala (`KL`) and Andhra Pradesh (`AP`) datasets were preserved without deletion or schema resets.

## Recent Import Batches

| Batch ID | State / UT | Format | Created | Reused | Updated | Bad Coords | Unknown Districts | Status |
|---:|---|---|---:|---:|---:|---:|---:|---|
| 36 | Puducherry | json | 20 | 3 | 0 | 0 | 0 | COMPLETED |
| 35 | Lakshadweep | json | 10 | 0 | 0 | 0 | 0 | COMPLETED |
| 34 | Ladakh | json | 32 | 0 | 0 | 0 | 0 | COMPLETED |
| 33 | Jammu and Kashmir | json | 73 | 0 | 0 | 0 | 0 | COMPLETED |
| 32 | Delhi | json | 45 | 0 | 0 | 0 | 0 | COMPLETED |
| 31 | Dadra and Nagar Haveli and Daman and Diu | json | 15 | 3 | 0 | 0 | 0 | COMPLETED |
| 30 | Chandigarh | json | 11 | 3 | 0 | 0 | 0 | COMPLETED |
| 29 | Andaman and Nicobar Islands | json | 0 | 22 | 16 | 0 | 0 | COMPLETED |
| 28 | Andaman and Nicobar Islands | json | 22 | 0 | 0 | 0 | 0 | COMPLETED |
| 27 | West Bengal | json | 88 | 1 | 1 | 0 | 0 | COMPLETED |
| 26 | Uttarakhand | json | 0 | 65 | 38 | 0 | 0 | COMPLETED |
| 25 | Uttarakhand | json | 65 | 0 | 0 | 0 | 0 | COMPLETED |
| 24 | Uttar Pradesh | json | 250 | 8 | 1 | 0 | 0 | COMPLETED |
| 23 | Tripura | json | 27 | 0 | 0 | 0 | 0 | COMPLETED |
| 22 | Telangana | json | 102 | 1 | 1 | 0 | 0 | COMPLETED |

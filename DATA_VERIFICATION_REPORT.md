# National Data Verification & Quality Report

- **Audit Date:** 2026-12-13
- **Total Destinations Audited:** 4231
- **Verified / Live Destinations:** 2324
- **Pending Verification Destinations:** 1901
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
| 70 | Puducherry | json | 4 | 23 | 0 | 0 | 0 | COMPLETED |
| 69 | Lakshadweep | json | 4 | 10 | 0 | 0 | 0 | COMPLETED |
| 68 | Ladakh | json | 8 | 32 | 0 | 0 | 0 | COMPLETED |
| 67 | Jammu and Kashmir | json | 13 | 73 | 0 | 0 | 0 | COMPLETED |
| 66 | Delhi | json | 15 | 45 | 0 | 0 | 0 | COMPLETED |
| 65 | Dadra and Nagar Haveli and Daman and Diu | json | 2 | 18 | 0 | 0 | 0 | COMPLETED |
| 64 | Chandigarh | json | 2 | 14 | 0 | 0 | 0 | COMPLETED |
| 63 | Andaman and Nicobar Islands | json | 5 | 22 | 0 | 0 | 0 | COMPLETED |
| 62 | West Bengal | json | 23 | 89 | 0 | 0 | 0 | COMPLETED |
| 61 | Uttarakhand | json | 20 | 65 | 0 | 0 | 0 | COMPLETED |
| 60 | Uttar Pradesh | json | 26 | 258 | 0 | 0 | 0 | COMPLETED |
| 59 | Tripura | json | 7 | 27 | 0 | 0 | 0 | COMPLETED |
| 58 | Telangana | json | 13 | 103 | 0 | 0 | 0 | COMPLETED |
| 57 | Tamil Nadu | json | 25 | 121 | 0 | 0 | 0 | COMPLETED |
| 56 | Sikkim | json | 15 | 30 | 0 | 0 | 0 | COMPLETED |

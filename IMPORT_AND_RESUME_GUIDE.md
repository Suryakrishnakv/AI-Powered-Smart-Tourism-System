# Import & Resume Guide — All-India Smart Tourism Platform

## 1. Resumable State-Wise Import Command
Every Indian State and Union Territory uses a unified, strictly idempotent importer backed by `ImportBatch` and `StateProgress` models in PostgreSQL.

```powershell
# Import or resume any State or UT using its default JSON dataset under destinations/data/states/<state-slug>.json
.\venv\Scripts\python.exe manage.py import_state_destinations arunachal-pradesh

# Or pass an explicit CSV/JSON path
.\venv\Scripts\python.exe manage.py import_state_destinations AR --csv path/to/file.csv

# Record the verified Git commit hash and push status on StateProgress
.\venv\Scripts\python.exe manage.py import_state_destinations arunachal-pradesh --record-commit <hash> --commit-msg "feat(tourism): add verified destinations for Arunachal Pradesh" --pushed
```

## 2. Idempotency & Data Safety Guarantees
- Existing Kerala (`14` districts, `627` destinations), Andhra Pradesh (`28` districts, `157` destinations), tourist accounts, trips, and superusers are **never deleted or overwritten**.
- Duplicate detection checks normalized ASCII name matching AND `<= 0.08 km` GPS proximity within the same district.
- Cross-state coordinates failing `STATE_GEO_BOUNDS` validation are skipped safely and logged on `ImportBatch.skipped_bad_coords`.
- Records lacking verified GPS coordinates or source references are saved strictly as `PENDING` (never forced to `VERIFIED`).
- Any district below `50` destinations retains `requires_additional_research = True` and keeps its parent `StateProgress` strictly at `COMPLETED_WITH_PENDING`.

## 3. Resuming After Interruption
1. Inspect `/analytics/national-progress/` or run:
   ```powershell
   .\venv\Scripts\python.exe manage.py shell -c "from destinations.services.state_importer import get_national_progress_report; r=get_national_progress_report(); print([(x['state'].name, x['status'], x['total_destinations'], x['git_commit_hash']) for x in r['state_rows']])"
   ```
2. Continue from the next `NOT_STARTED` or partially researched State/UT in official order (`Arunachal Pradesh -> Assam -> Bihar -> ... -> West Bengal -> Union Territories`).
3. Re-running `manage.py import_state_destinations <state>` after partial completion creates `0` duplicates.

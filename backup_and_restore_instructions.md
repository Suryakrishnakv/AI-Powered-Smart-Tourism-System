# PostgreSQL Database Backup and Restore Instructions

**Project:** AI-Powered Smart Tourism and Intelligent Travel Management System (Kerala)  
**Database Engine:** PostgreSQL 18.3 (`smart_tourism_db` on `localhost:5432`)  
**Django / Python:** Django 6.1.3 / Python 3.13.4  
**Pre-Edit Baseline Timestamp:** `2026-11-30T13:40:45+05:30`  

---

## 1. Pre-Edit Backup Inventory (`backups/2026-11-30/`)

All backup files below were generated **before** any Phase 1 data cleanup edits and are excluded from version control via `.gitignore` (`/backups/` and `*.dump`) so user records and environment data never reach GitHub.

| File Name | Format | Size (Bytes) | Timestamp | Verified Scope & Check |
|---|---|---:|---|---|
| `smart_tourism_db_20261130.dump` | PostgreSQL Custom (`pg_dump -Fc -b`) | `434,554` | `2026-11-30T13:40:44.940691` | **151 TOC entries** verified via `pg_restore.exe --list`; full test-restore passed (`returncode=0`). |
| `smart_tourism_db_20261130.sql` | Readable Plain SQL (`pg_dump -Fp`) | `1,309,449` | `2026-11-30T13:40:45.313799` | Contains `COPY public.destinations_destination` and `-- PostgreSQL database dump complete` EOF marker. |
| `smart_tourism_data_20261130.json` | Django JSON Fixture (`manage.py dumpdata`) | `2,026,458` | `2026-11-30T13:40:45.697393` | Parsed via `json.load`: `auth.user: 1`, `accounts.touristprofile: 1`, `destinations.district: 14`, `destinations.category: 8`, `destinations.destination: 627`, `destinations.destinationimage: 473`. |

---

## 2. Backup Verification & Non-Destructive Restore Test Result

To confirm the pre-edit backup is 100% restorable without disturbing the active `smart_tourism_db` database:

1. Created a temporary isolated database `smart_tourism_restore_verify`.
2. Restored `backups/2026-11-30/smart_tourism_db_20261130.dump` using `pg_restore.exe --no-owner -d smart_tourism_restore_verify` (`returncode=0`).
3. Verified key table row counts in the restored database:
   - `destinations_destination`: **627**
   - `destinations_destinationimage`: **473**
   - `auth_user`: **1**
4. Dropped `smart_tourism_restore_verify` immediately after verification.

---

## 3. PostgreSQL Binaries Path (Windows)

On this machine, PostgreSQL 18 CLI utilities are installed at:

```powershell
$PgBin = "C:\Program Files\PostgreSQL\18\bin"
```

Read your database password safely from `.env` in memory (never hardcode or print passwords in logs):

```powershell
# Load DB_PASSWORD into $env:PGPASSWORD from .env in the current PowerShell session
Get-Content .env | ForEach-Object {
    if ($_ -match '^DB_PASSWORD=(.+)$') { $env:PGPASSWORD = $Matches[1].Trim() }
}
```

---

## 4. Creating a Fresh Backup (Before Future Edits)

```powershell
$DateTag = Get-Date -Format "yyyy-MM-dd"
$CompactTag = Get-Date -Format "yyyyMMdd"
$BackupDir = "backups\$DateTag"
New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null

# 1. PostgreSQL custom binary archive
& "$PgBin\pg_dump.exe" -h localhost -p 5432 -U postgres -F c -b -f "$BackupDir\smart_tourism_db_$CompactTag.dump" smart_tourism_db

# 2. PostgreSQL plain SQL dump
& "$PgBin\pg_dump.exe" -h localhost -p 5432 -U postgres -F p -f "$BackupDir\smart_tourism_db_$CompactTag.sql" smart_tourism_db

# 3. Django JSON data export (preserves model foreign keys)
.\venv\Scripts\python.exe manage.py dumpdata destinations core accounts auth.user --indent 2 --output "$BackupDir\smart_tourism_data_$CompactTag.json"
```

---

## 5. Restore Commands

### Option A: Restore Custom `.dump` into a Clean Database (Recommended)

Use this to verify into a staging database or recover full schema + data cleanly:

```powershell
# 1. Verify archive table of contents first
& "$PgBin\pg_restore.exe" --list backups\2026-11-30\smart_tourism_db_20261130.dump

# 2. Restore into a fresh database (recommended test target first)
& "$PgBin\psql.exe" -h localhost -p 5432 -U postgres -d postgres -c "DROP DATABASE IF EXISTS smart_tourism_restore_verify;"
& "$PgBin\psql.exe" -h localhost -p 5432 -U postgres -d postgres -c "CREATE DATABASE smart_tourism_restore_verify;"
& "$PgBin\pg_restore.exe" -h localhost -p 5432 -U postgres -d smart_tourism_restore_verify --no-owner backups\2026-11-30\smart_tourism_db_20261130.dump

# To replace live smart_tourism_db only after stopping Django runserver:
# & "$PgBin\pg_restore.exe" -h localhost -p 5432 -U postgres -d smart_tourism_db --clean --if-exists --no-owner backups\2026-11-30\smart_tourism_db_20261130.dump
```

### Option B: Restore Plain `.sql` Backup

```powershell
# Restore into a freshly created empty database
& "$PgBin\psql.exe" -h localhost -p 5432 -U postgres -d postgres -c "CREATE DATABASE smart_tourism_sql_restore;"
& "$PgBin\psql.exe" -h localhost -p 5432 -U postgres -d smart_tourism_sql_restore -f backups\2026-11-30\smart_tourism_db_20261130.sql
```

### Option C: Restore Django JSON Fixture

Only use against an empty migrated schema (so primary keys do not collide):

```powershell
.\venv\Scripts\python.exe manage.py migrate
.\venv\Scripts\python.exe manage.py loaddata backups\2026-11-30\smart_tourism_data_20261130.json
```

When finished in PowerShell, clear `$env:PGPASSWORD`:

```powershell
Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
```

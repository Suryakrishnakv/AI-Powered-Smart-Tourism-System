# Phase 5 Environment & Runtime Configuration Guide

**Stack:** Python `3.13.4` &bull; Django `6.1.3` &bull; PostgreSQL `18` (`smart_tourism_db`)  
**Existing Environment File Reused:** [.env.example](file:///d:/Surya/SmartTourism/.env.example) & [config/settings.py](file:///d:/Surya/SmartTourism/config/settings.py)

---

## 1. Active Settings & Media Storage

| Configuration | Value / Behavior in Phase 5 |
| --- | --- |
| `INSTALLED_APPS` | Added `'accommodations'` alongside `'core'`, `'accounts'`, `'destinations'`, `'recommendations'`, `'transport'`. |
| `MEDIA_ROOT` / `MEDIA_URL` | Stores staff-uploaded validated accommodation photos (`accommodations/`, `accommodations/gallery/`) restricted to `.jpg`, `.jpeg`, `.png`, `.webp` (`<= 5 MB`). |
| `STATICFILES_DIRS` | Reuses licensed local category SVGs under `static/images/fallbacks/` as clearly labelled placeholders whenever verified photos are absent. |
| `OSRM_BASE_URL` | `https://router.project-osrm.org` for live road-network distance & duration metrics between stays and attractions. |
| Live Booking / OTA Keys | None configured; live room inventory claims disabled safely behind explicit `"unavailable"` notices and external official booking portals. |

---

## 2. Database Migration & Verification Commands

```powershell
# Apply Phase 5 schema migration (accommodations 0001_initial)
.\venv\Scripts\python.exe manage.py migrate

# Idempotently populate 14 categories, 12 facilities, 6 sources & 32 verified Kerala stays
.\venv\Scripts\python.exe manage.py seed_kerala_accommodations

# Verify clean state and run full regression suite
.\venv\Scripts\python.exe manage.py check
.\venv\Scripts\python.exe manage.py test --noinput
```

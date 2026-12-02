# Phase 6 Environment Configuration Report

**Reference Template:** `.env.example`  
**Settings Module:** `config/settings.py`  

## 1. Phase 6 Environment Variables Added
| Variable | Default Value | Description |
| :--- | :--- | :--- |
| `OPEN_METEO_BASE_URL` | `https://api.open-meteo.com/v1/forecast` | Base URL for Open-Meteo non-commercial forecast API |
| `WEATHER_CACHE_TTL_MINUTES` | `30` | PostgreSQL weather forecast cache freshness window (minutes) |

## 2. Database & Migration Commands Applied
- Registered `'safety'` in `INSTALLED_APPS` inside `config/settings.py`.
- Generated `safety/migrations/0001_initial.py` creating `11` tables in `smart_tourism_db` (PostgreSQL 18) without altering or resetting existing Phases 1–5 tables.
- Seed command: `.\venv\Scripts\python.exe manage.py seed_kerala_safety` (fully idempotent across repeated executions).

## 3. External Services & Optional Email Settings
- **Weather (`Open-Meteo`):** Works out of the box with no API key required.
- **Email Notifications (`TourismNotification`):** Uses Django's `EMAIL_BACKEND` (`django.core.mail.backends.smtp.EmailBackend`). When `EMAIL_HOST` is blank in local development, `dispatch_notification` safely creates in-app notifications without raising SMTP errors or sending outbound mail.
- **No Unsanctioned Keys Committed:** All `.env` secrets remain excluded from version control; `.env.example` documents safe non-secret defaults.

# Festival Data Verification Report

## 1. Anti-Fabrication & Truthfulness Rules
Per Kerala Smart Tourism verification standards:
- Many iconic Kerala festivals follow traditional Malayalam (`Kollavarsham` sidereal stars) or Hijri lunar calendars or await annual government/temple board announcements.
- Assigning static or guessed Gregorian dates to variable festivals misleads tourists planning bookings months ahead.
- Accordingly, `FestivalEvent` separates:
  - `dates_confirmed` (Boolean): `True` **only** when official organizers/Kerala Tourism publish confirmed Gregorian dates.
  - `malayalam_calendar_note`: Documents the authoritative traditional season/star when dates vary.
  - `verification_status`: Strictly `VERIFIED` for fixed/confirmed schedules (`3` records) and `PENDING` for unannounced future annual cycles (`10` records).

## 2. Search, Map & Chatbot Safeguards
- **Exact Date Filter (`date_str` in `search_festivals`)**: Only evaluates events with `dates_confirmed=True` and `start_date`/`end_date` set; pending calendar festivals never falsely match an exact date query.
- **Interactive Map (`kerala_map.html`)**: Passes `search_festivals(include_pending=False)` so only `VERIFIED` confirmed-date events plot on the public festival map layer.
- **Festivals Web UI (`/safety/festivals/`) & Chatbot (`TourismChatbotService`)**:
  - Defaults or clearly labels `PENDING` festivals with `"Seasonal (...) — Upcoming dates PENDING confirmation"`.
  - When a tourist queries December festivals (e.g. `"Which festivals happen in December in Kerala?"`), verified December events (`Cochin Carnival`, `Malabar Theyyam`, `Sabarimala`) are surfaced with source attribution.

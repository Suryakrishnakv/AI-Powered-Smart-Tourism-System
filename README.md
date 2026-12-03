# AI-Powered All India Smart Tourism and Intelligent Travel Management System

A full-stack Django and PostgreSQL web platform for intelligent travel planning, destination discovery, route optimization, weather-aware recommendations, and emergency travel support across all **28 States and 8 Union Territories of India**, with comprehensive **14-district coverage across Kerala**.

---

## Core Capabilities

- **National & State Destination Directory (`destinations`):** Structured hierarchy (`Country -> State / Union Territory -> District -> City -> Tourist Destination`) covering India's 28 States, 8 Union Territories, and Kerala's 14 districts with category filtering, search, reviews, favorites, and photo galleries.
- **Interactive Geospatial Mapping (`destinations`):** Leaflet-powered national and district maps using OpenStreetMap tiles, marker inspection, coordinate validation within India's geographical bounds, and OSRM route proxy calculation.
- **Smart Multi-Day Trip Planner & Export (`destinations`):** Automated day-wise itinerary generation, stop management, shareable read-only trip links, print layouts, and ReportLab PDF exports.
- **AI Travel Recommendations & Assistant (`recommendations`):** Preference-aware destination scoring, budget and duration-based trip suggestions, and an authenticated conversational travel assistant.
- **Weather, Safety Advisories & Emergency SOS (`safety`):** Open-Meteo forecast integration, weather-aware travel advisories, seasonal festival calendars, verified emergency directories (`112`, `1800-11-1363`, `1800-425-4747`), and SOS assistance workflows.
- **Transport & Accommodations (`transport`, `accommodations`):** Verified transport hubs, route connectivity options, nearby stay search, and facility filters.
- **Tourist Accounts & Digital Passport (`accounts`, `passport`):** Role-separated tourist authentication (`EmailOrUsernameBackend`), profile GPS picker, check-in stamps, badges, and leaderboard views.
- **Admin Analytics & Offline PWA (`analytics`, `core`):** Staff-only PostgreSQL analytics dashboard with Chart.js visualizations, admin portal content controls (announcements, hero slides, helpline configuration), web app manifest, service worker, and offline fallback library.
- **Accessible Portal Interface (`core`, `static`):** Responsive navigation, `A- / A / A+` font scaling, Light/Dark and High-Contrast modes, non-autoplaying hero carousel, and pauseable update ticker.

---

## Data Verification Policy

Models storing tourism entities inherit from `VerifiableDataModel` (`core/models.py`) to track source provenance and currency:

- **Source Provenance:** `source_name` and `source_url` fields record reference attribution.
- **Five-Tier Verification Status:** `LIVE`, `VERIFIED`, `ESTIMATED`, `PENDING`, and `EXPIRED`.
- **Validity Tracking:** `last_verified_date`, `valid_until`, and `verified_by` maintain auditability.
- **Transparency Flag:** Synthetic or test entries are explicitly isolated using `is_demo`.

---

## Technology Stack

- **Backend:** Python 3.13, Django 6.1.3
- **Database:** PostgreSQL 18 (`psycopg` v3)
- **Libraries:** Pillow, ReportLab, `python-dotenv`
- **Frontend:** HTML5, CSS3, JavaScript, Bootstrap 5, Bootstrap Icons, Merriweather & Source Sans 3
- **Maps & External Data:** Leaflet, OpenStreetMap, OSRM routing proxy, Open-Meteo Weather API
- **Data Visualization & Offline Support:** Chart.js, Web App Manifest, Service Worker, IndexedDB

---

## Project Architecture

```text
SmartTourism/
├── accounts/                  # Tourist registration, dual login, profile, and GPS coordinates
├── accommodations/            # Verified stays, categories, and facility search
├── analytics/                 # Staff analytics dashboard and Chart.js reporting
├── config/                    # Django project settings, URLs, WSGI/ASGI entrypoints
├── core/                      # Public portal UI, helpline, contact, policies, and PWA endpoints
├── destinations/              # National/Kerala hierarchy, interactive maps, search, and trip planner
├── passport/                  # Digital tourism passport, check-ins, and travel badges
├── recommendations/           # Preference scoring engine, AI suggestor, and assistant API
├── safety/                    # Open-Meteo weather integration, alerts, festivals, and SOS
├── static/                    # Custom stylesheets, scripts, fallbacks, and PWA icons
├── templates/                 # Base portal layout and app-level responsive templates
├── manage.py
└── requirements.txt
```

---

## Setup and Installation

### 1. Clone the repository
```bash
git clone https://github.com/Suryakrishnakv/AI-Powered-Smart-Tourism-System.git
cd AI-Powered-Smart-Tourism-System
```

### 2. Create and activate a virtual environment
```bash
# Windows (PowerShell)
python -m venv venv
.\venv\Scripts\Activate.ps1

# Linux / macOS
python3 -m venv venv
source venv/bin/activate
```

### 3. Install Python dependencies
```bash
pip install -r requirements.txt
```

### 4. Configure environment variables
Create a `.env` file in the project root (refer to `.env.example`):
```ini
DJANGO_SECRET_KEY=replace-with-a-secure-random-key
DJANGO_DEBUG=True
DJANGO_ALLOWED_HOSTS=127.0.0.1,localhost,testserver

DB_NAME=smart_tourism_db
DB_USER=postgres
DB_PASSWORD=your_postgres_password
DB_HOST=localhost
DB_PORT=5432
```

### 5. Apply migrations and run initial seeds
```bash
python manage.py migrate
python manage.py seed_portal_ui
```

### 6. Start the development server
```bash
python manage.py runserver
```
Open `http://127.0.0.1:8000/` in your browser.

---

## Verification and Testing

Run Django system checks and the automated test suite:
```bash
python manage.py check
python manage.py test --noinput
```

---

## Disclaimer

This platform is built for academic, research, and intelligent travel management purposes. It is not affiliated with or operated by the Ministry of Tourism or any Government of India agency. Always verify official visas (`https://indianvisaonline.gov.in/`), local permits, and weather advisories prior to travel.

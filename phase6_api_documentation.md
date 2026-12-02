# Phase 6 API & Route Documentation (`/safety/`)

**URL Namespace:** `safety` (mounted at `/safety/` in `config/urls.py`)  

## 1. Page Routes (HTML Views)
| Route | Name | Auth | Purpose |
| :--- | :--- | :--- | :--- |
| `/safety/weather/` | `safety:weather` | Public | Live Open-Meteo weather explorer (GPS, district, destination, manual query) |
| `/safety/alerts/` | `safety:alerts` | Public | Active Kerala weather, coastal, forest & closure advisories |
| `/safety/festivals/` | `safety:festivals` | Public | Searchable Kerala festivals with month, district & confirmation filters |
| `/safety/festivals/<slug>/` | `safety:festival_detail` | Public | Festival schedule, source verification & nearby stays/hubs/attractions |
| `/safety/emergency/` | `safety:emergency` | Public | Kerala verified emergency services & nearby GPS finder |
| `/safety/sos/` | `safety:sos` | Public (Personal logs/contacts require Auth) | Consent-based SOS message builder, private contacts & emergency helplines |
| `/safety/destination/<id>/` | `safety:destination_safety` | Public | Dedicated weather, active alerts, terrain safety & nearest emergency view |
| `/safety/notifications/` | `safety:notifications` | `@login_required` | In-app notification inbox + configurable preference toggles |
| `/safety/admin-manager/` | `safety:admin_manager` | `@staff_member_required` | Staff portal for alerts, festivals, emergency directory, safety notices & audit logs |

## 2. JSON API Endpoints
| Endpoint | Method | Auth | Key Query / Body Parameters & Response Behaviour |
| :--- | :--- | :--- | :--- |
| `/safety/api/weather/current/` | `GET` | Public | `?lat=&lng=`, `?district=`, `?destination_id=`, `?q=`, `?refresh=1`. Returns normalized current/hourly/daily Open-Meteo forecast with `issued_at`, `last_updated_at`, `disclaimer`. |
| `/safety/api/weather/destination/<id>/` | `GET` | Public | Returns cached/live weather bound to specific `Destination`. |
| `/safety/api/weather/district/<slug>/` | `GET` | Public | Returns cached/live weather for a Kerala `District` centroid. |
| `/safety/api/weather/forecast/` | `GET` | Public | Alias for `/safety/api/weather/current/` supporting 7-day daily + 24h hourly arrays. |
| `/safety/api/alerts/` | `GET` | Public | `?district=`, `?category=`, `?severity=`. Excludes expired & unverified alerts. |
| `/safety/api/festivals/` | `GET` | Public | `?district=`, `?month=`, `?date=`, `?category=`, `?q=`, `?include_pending=0/1`. |
| `/safety/api/festivals/<slug>/` | `GET` | Public | Returns single non-expired/non-rejected `FestivalEvent` JSON. |
| `/safety/api/emergency/nearby/` | `GET` | Public | Requires `?destination_id=` or `?lat=&lng=`; optional `?road=1` computes OSRM road distance cleanly separate from `straight_line_km`. Returns `400` if no coords, `404` if unknown destination. |
| `/safety/api/emergency/directory/` | `GET` | Public | `?category=`, `?district=`. Lists up to 50 verified Kerala emergency centers & helplines. |
| `/safety/api/sos/` | `GET`, `POST` | Auth (`401`) | `GET`: owner's own recent `SOSAlert` rows. `POST`: requires `user_confirmed=True` (`400`), respects `gps_consent_granted` (`MANUAL` fallback strips coords if false), sets `external_dispatch_claimed=False`, rate-limited at `10` requests / `10` mins (`429`). |
| `/safety/api/destination/<id>/safety/` | `GET` | Public | Returns closure status, active alerts count, terrain notices, and nearest emergency services. |
| `/safety/api/notifications/` | `GET`, `POST` | Auth (`401`) | `GET`: syncs & returns owner's notifications. `POST`: marks owner's unread notifications read. |

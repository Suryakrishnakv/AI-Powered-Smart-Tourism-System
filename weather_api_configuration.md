# Weather API Configuration Documentation

**Configured Endpoint:** `OPEN_METEO_BASE_URL` (default `https://api.open-meteo.com/v1/forecast`)  
**Settings File:** `config/settings.py`  

## 1. Settings & Environment Keys
- `OPEN_METEO_BASE_URL`: Base URL for Open-Meteo weather forecasts. Requires no API key for standard non-commercial research/academic usage per Open-Meteo documentation.
- `WEATHER_CACHE_TTL_MINUTES`: Integer cache lifetime in minutes (`30` by default) controlling `WeatherForecastCache.expires_at`.

## 2. Open-Meteo Query Parameters Used
Implemented in `safety/services/weather.py` (`_fetch_open_meteo_json`):
- `latitude`, `longitude`: Decimal coordinates within Kerala.
- `current`: `temperature_2m,apparent_temperature,relative_humidity_2m,cloud_cover,precipitation,wind_speed_10m,wind_direction_10m,weather_code`
- `hourly`: `temperature_2m,precipitation_probability,precipitation,weather_code`
- `daily`: `weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,precipitation_sum,sunrise,sunset`
- `timezone`: `Asia/Kolkata`
- `forecast_days`: `7`

## 3. Operational & Network Safeguards
- HTTP timeout set to `8` seconds via Python standard library `urllib.request` with identifiable User-Agent header (`KeralaSmartTourism/6.0`).
- Live connectivity verified via `check_weather_api_health()` in `/safety/admin-manager/?ping_weather=1` and automated mock/fallback tests in `safety/tests.py`.
- All unit and integration tests patch `_fetch_open_meteo_json` so CI and offline environments execute deterministically without external rate-limit flakiness.

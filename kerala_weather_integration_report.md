# Kerala Weather Integration Report

**Provider:** Open-Meteo Forecast API (`https://api.open-meteo.com/v1/forecast`)  
**Implementation:** `safety/services/weather.py` & `safety/views.py`  

## 1. Weather Attributes Supported
Each Open-Meteo query normalizes `Asia/Kolkata` (`timezone=Asia/Kolkata`) responses into:
- Current conditions: `temperature_2m`, `apparent_temperature`, `relative_humidity_2m`, `cloud_cover`, `precipitation`, `wind_speed_10m`, `wind_direction_10m`, and WMO `weather_code` mapped via `WMO_WEATHER_MAP`.
- Daily 7-day forecast: `weather_code`, `temperature_2m_max`, `temperature_2m_min`, `precipitation_probability_max`, `precipitation_sum`, `sunrise`, `sunset`.
- Hourly next-24-hour forecast: `time`, `temperature_2m`, `precipitation_probability`, `precipitation`, mapped WMO label/icon.
- Transparency metadata: `issued_at`, `last_updated_at`, `expires_at`, and explicit predictive disclaimer (`"Weather data is sourced from Open-Meteo forecast models and is not a guarantee of actual conditions."`).

## 2. Lookup Methods Supported
1. **Current GPS Location:** Browser geolocation (opt-in) querying `/safety/api/weather/current/?lat=...&lng=...`.
2. **Selected Kerala District:** `/safety/api/weather/district/<district_slug>/` across all 14 districts.
3. **Selected Tourist Destination:** `/safety/api/weather/destination/<destination_id>/` and embedded directly on every `destination_detail.html`.
4. **Manually Entered Location:** City/place resolution against `KERALA_CITY_COORDS` + Kerala `District`/`Destination` lookup + verified Nominatim geocoding (`geocode_kerala_location`).

## 3. Caching & Fallback Behaviour
- `WeatherForecastCache` stores normalized JSON keyed to rounded coordinates (`{lat:.2f},{lng:.2f}`) with `WEATHER_CACHE_TTL_MINUTES` (`30` min default).
- Repeated lookups within TTL are served directly from PostgreSQL without redundant API calls.
- On API timeout/unavailability:
  - If an expired `WeatherForecastCache` record exists for that location, returns the last recorded forecast with `is_stale=True` and explicit `stale_notice` including timestamp.
  - If no cached forecast exists, returns `available=False` and `"Weather information currently unavailable."` — never fabricating placeholder temperatures.

## 4. SavedTrip & AI Integration
- `RecommendationService.get_recommendations` uses current origin weather to gently boost sheltered/indoor categories during heavy rain (`WeatherCode` storm/rain codes) and outdoor nature/beaches when conditions are favourable.
- `evaluate_trip_weather_and_safety` matches planned trip dates against the 7-day Open-Meteo horizon and displays a transparent limitation note when planned dates fall beyond the active 7-day window.

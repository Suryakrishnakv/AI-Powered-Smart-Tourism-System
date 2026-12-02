# Emergency Contact Verification Report (`EmergencyService` & `SOSAlert`)

**Seeded Records:** `34` Verified Emergency Records (`34` `VERIFIED`, `0` unverified seeded)  

## 1. Verified Categories Covered (`9` `ServiceCategory` Choices)
1. **GOVT_EMERGENCY** — India National Emergency Response Support System (`112`), KSDMA State Emergency Operations Centre (`1070`), Women Helpline (`1091`)
2. **POLICE** — Kerala Police Emergency (`100`) & geolocated district/tourist police posts
3. **AMBULANCE** — Kaniv 108 Emergency Ambulance (`108`)
4. **FIRE_RESCUE** — Kerala Fire & Rescue Services (`101`) & district fire stations
5. **TOURIST_ASSISTANCE** — Kerala Tourism 24x7 Helpline (`1800-425-4747`) & Tourist Police booths
6. **DISTRICT_CONTROL** — All `14` Kerala District Emergency Operations Centres (`1077` / `Collectorate` verified coordinates)
7. **HOSPITAL** — Verified major government Medical Colleges & District General Hospitals (`Thiruvananthapuram`, `Ernakulam`, `Kozhikode`, `Thrissur`, `Wayanad`, `Idukki`, `Alappuzha`, etc.)
8. **FOREST_WILDLIFE** — Kerala Forest & Wildlife posts (e.g., Thekkady / Periyar, Silent Valley / Mukkali, Parambikulam, Wayanad Sanctuary)
9. **COASTAL_MARINE** — Coastal Police stations (`Fort Kochi`, `Vizhinjam`, `Neendakara`, etc.)

## 2. Safeguards Implemented
- **No Unverified Phone Fabrication:** Every record in `seed_kerala_safety.py` uses statutory national/state numbers (`112`, `100`, `101`, `108`, `1070`, `1077`, `1091`, `1800-425-4747`) or verified official hospital/police directory numbers with explicit `source_name` and `source_url`.
- **No Live Bed Availability Claims:** Serialized hospital records explicitly display `capacity_notice`: `"Verify operational capacity / bed availability directly by phone in urgent emergencies."`
- **Distance Honesty:** `straight_line_km` uses GPS Haversine geometry; `road_distance_km` and `road_duration_min` are strictly queried from OSRM when explicitly requested (`?road=1`) and remain `None` when unavailable.
- **Truthful SOS Assistant (`SOSAlert`):**
  - Requires authenticated user (`401` if anonymous) and explicit `user_confirmed=True` (`400` if missing).
  - Never automatically contacts emergency services (`external_dispatch_claimed=False`); formats a copyable/shareable OpenStreetMap GPS message or manual location fallback and notifies the tourist to dial `112` / `100` / `108` directly.
  - GPS coordinates are stripped and stored as `MANUAL` when `gps_consent_granted=False`.
  - Strict owner isolation on `GET /safety/api/sos/` and `EmergencyContact` records.

# Kerala Destination Data Quality Audit Report (Pre-Edit Baseline)

**Project:** AI-Powered Smart Tourism and Intelligent Travel Management System (Kerala)  
**Database Inspected:** `smart_tourism_db` (PostgreSQL 18.3, read-only audit — **no records modified**)  
**Audit Date:** `2026-11-30`  
**Audit Engine:** `destinations.audit.build_destination_audit_report()` + live ORM inspection  

---

## 1. Executive Summary & Live KPIs

| Metric | Live Count | Status / Notes |
|---|---:|---|
| **Total Destinations** | **627** | Across all **14 districts** of Kerala |
| **VERIFIED** | **603** | Confirmed / public verified dataset (`96.2%`) |
| **PENDING** | **18** | Requires manual verification; currently exposed on public map |
| **EXPIRED** | **6** | Outdated or closed visitor status; currently exposed on public map |
| **ESTIMATED** | **0** | None currently marked `ESTIMATED` |
| **Missing GPS Coordinates** | **0** | Every destination has `latitude` and `longitude` |
| **Exact Duplicate GPS Coordinates** | **1 pair (2 rows)** | `Poovar Backwaters` (`id=27`) & `Poovar Island` (`id=5`) at `8.318200, 77.072600` |
| **Close Proximity Pairs (`< 100 m`)** | **11 pairs** | `1` exact duplicate (`0.0 m`) + `10` co-located neighboring attractions (`31.1 m – 74.3 m`) |
| **Out-of-District GPS (`GeoJSON` check)** | **15** | `4` inside neighboring district polygons + `11` coastal / state border slivers |
| **Duplicate Primary Image URLs (`Destination`)** | **2 groups (4 rows)** | `Oachira` / `Ammachiveedu` (Kollam) and `Sabarimala` / `Malikappuram` (Pathanamthitta) |
| **Duplicate Gallery Image URLs (`DestinationImage`)** | **1 group (2 rows)** | `Sabarimala_3.jpg` shared between `Sabarimala` (`id=103`) & `Malikappuram` (`id=105`) |
| **SVG Fallback / No Photo (`main_image` & `main_image_url` blank)** | **75** | `552` have `main_image_url`, `0` use local `main_image`, `75` fall back to `.svg` (`12.0%`) |
| **Missing Descriptions (`short` or `detailed`)** | **0** | All `627` populated |
| **Missing Source URLs** | **0** | All `627` populated |
| **Missing `last_verified_date`** | **2** | `Erattayar Dam` (`id=275`, Idukki) & `Mozart Art Gallery, Ayemenem` (`id=236`, Kottayam) |
| **Restricted / Controlled Access Mentions** | **106** | Identified via `RESTRICTED_KEYWORDS` scan; requires prominent map badges/notices |

---

## 2. District-Wise Inventory & Verification Breakdown

| # | District | Total | Verified | Pending | Expired | SVG Fallbacks |
|---|---|---:|---:|---:|---:|---:|
| 1 | Alappuzha | 50 | 50 | 0 | 0 | 0 |
| 2 | Ernakulam | 50 | 48 | 1 | 1 | 1 |
| 3 | Idukki | 43 | 42 | 1 | 0 | 0 |
| 4 | Kannur | 55 | 50 | 4 | 1 | 23 |
| 5 | Kasaragod | 39 | 37 | 2 | 0 | 20 |
| 6 | Kollam | 50 | 50 | 0 | 0 | 0 |
| 7 | Kottayam | 43 | 42 | 1 | 0 | 0 |
| 8 | Kozhikode | 44 | 42 | 1 | 1 | 8 |
| 9 | Malappuram | 32 | 30 | 1 | 1 | 3 |
| 10 | Palakkad | 35 | 31 | 3 | 1 | 4 |
| 11 | Pathanamthitta | 50 | 50 | 0 | 0 | 0 |
| 12 | Thiruvananthapuram | 50 | 50 | 0 | 0 | 0 |
| 13 | Thrissur | 45 | 44 | 1 | 0 | 5 |
| 14 | Wayanad | 41 | 37 | 3 | 1 | 11 |
| | **Total** | **627** | **603** | **18** | **6** | **75** |

---

## 3. GPS & Boundary Audit Findings

### 3A. Cross-District Polygon Mismatches (4 Destinations)

Points below fall inside a **neighboring district's GeoJSON polygon** (`static/data/kerala_districts.geojson`):

| ID | District | Destination Name | Current Coords (`lat, lng`) | Audit Diagnostic | Verification Notes |
|---:|---|---|---|---|---|
| `115` | Pathanamthitta | St. Mary's Orthodox Syrian Church, Niranam (Niranam Valiyapally) | `9.356200, 76.512400` | Inside `alappuzha` polygon | **Confirmed GPS offset (~2 km NW of Niranam Church):** authoritative Niranam Valiyapally Church coordinates are `9.34284, 76.52746` (`9°20'34"N 76°31'39"E`). Must be verified against the Pathanamthitta GeoJSON boundary before shifting. |
| `71` | Kollam | Kumbhavurutty Waterfalls | `9.084722, 77.172778` | Inside `pathanamthitta` polygon | **Polygon boundary edge:** `9.084722, 77.172778` (`9°5'5"N 77°10'22"E`) matches Wikipedia/DTPC Kollam waterfall location near Achankovil (Kollam forest division); `kerala_districts.geojson` has a coarse boundary vertex here. Also inspect Achankovil/Kumbhavurutty Eco-Tourism visitor ticket counter/parking on Kollam side. |
| `7` | Thiruvananthapuram | Kappil Beach | `8.784500, 76.680600` | Inside `kollam` polygon | **District-border coastal strip:** Kappil (`Edava`, Thiruvananthapuram) transitions into Paravur (`Kollam`). `8.7809, 76.6774` is the Wikipedia coordinate for Kappil Beach; must inspect GeoJSON border line along Edava–Kappil coast to confirm whether visitor beach point sits south of the border (`~8.779–8.780`) inside Thiruvananthapuram polygon. |
| `28` | Thiruvananthapuram | Kappil Lake | `8.788900, 76.678900` | Inside `kollam` polygon | **District-border backwater strip:** north bank touches Paravur Kayal (Kollam); check south/Edava-side Kappil Lake boat/bridge viewing point inside Thiruvananthapuram boundary. |

### 3B. Coastal / Interstate Border Edge Slivers (11 Destinations)

Points fall immediately outside all Kerala GeoJSON polygons (`out_of_district_gps` without neighboring district overlap), caused by generalized shoreline/Ghats polygon vertices in `kerala_districts.geojson`:

| ID | District | Destination Name | Current Coords (`lat, lng`) | Cause Assessment |
|---:|---|---|---|---|
| `196` | Alappuzha | Pallana Kumaran Asan Memorial (Kumarakodi) | `9.247800, 76.404400` | Coastal shoreline vertex simplification |
| `159` | Alappuzha | Purakkad Beach | `9.349000, 76.364500` | Coastal beach waterline vs simplified shoreline |
| `259` | Idukki | Meesapulimala (KFDC Controlled Trek) | `10.097400, 77.203400` | Kerala–Tamil Nadu Western Ghats border ridge |
| `247` | Idukki | Top Station Viewpoint | `10.126200, 77.241000` | Kerala–Tamil Nadu border viewpoint (Munnar–Theni ridge) |
| `76` | Kollam | Achankovil | `9.079200, 77.220000` | Eastern forest border polygon generalization |
| `86` | Kollam | Aryankavu Sastha Temple | `8.999722, 77.165833` | Tamil Nadu border corridor near Shencottah gap |
| `60` | Kollam | Azheekal Beach | `9.132200, 76.463900` | Coastal shoreline vertex simplification |
| `61` | Kollam | Neendakara Harbour | `8.938600, 76.540300` | Coastal estuary / harbour breakwaters |
| `57` | Kollam | Paravur Beach | `8.782800, 76.671700` | Coastal sandbar strip |
| `66` | Kollam | Paravur Lake | `8.783300, 76.650000` | Sandbar / coastal inlet |
| `14` | Thiruvananthapuram | Agasthyakoodam | `8.615200, 77.247600` | Kerala–Tamil Nadu Western Ghats border ridge |

*Recommendation:* Do **not** blindly pull real beaches, mountain peaks, or temples inland just to satisfy coarse GeoJSON polygons — document boundary-edge verification or use a small coastal/border buffer check alongside exact visitor entrance/parking coordinates where applicable.

### 3C. Exact Duplicate Coordinates (1 Pair — Overlapping Map Pin)

| District | First Destination | Second Destination | Shared Coords | Separation |
|---|---|---|---|---:|
| Thiruvananthapuram | `Poovar Backwaters` (`id=27`) | `Poovar Island` (`id=5`) | `8.318200, 77.072600` | `0.0 m` |

*Recommendation:* Separate the pins onto distinct real visitor locations: assign `Poovar Backwaters` to the primary boat jetty/embarkation area (e.g., Poovar Bridge / Neyyar boat landing) and `Poovar Island` to the estuarine sandspit/Golden Sand Beach island visitor drop-off zone after coordinate verification.

### 3D. Close Proximity Pairs (`< 100 m`, Excluding Exact Duplicate — 10 Valid Co-Located Pairs)

These 10 pairs represent genuinely adjacent landmarks within the same heritage/beach/palace complex (flagged for awareness only; optionally add slight distinct entrance coordinates or marker spiderfy support):

1. **Krishna Menon Museum & Art Gallery, East Hill** & **Pazhassi Raja Archaeological Museum, East Hill** (Kozhikode) — `31.1 m`
2. **Azhimala Beach** & **Azhimala Shiva Temple** (Thiruvananthapuram) — `34.8 m`
3. **Anchuthengu Fort** & **Anchuthengu Lighthouse** (Thiruvananthapuram) — `40.0 m`
4. **Pandalam Valiyakoickal Palace** & **Pandalam Valiyakoickal Sree Dharmasastha Temple** (Pathanamthitta) — `46.9 m`
5. **Kerala Science and Technology Museum** & **Priyadarshini Planetarium** (Thiruvananthapuram) — `46.9 m`
6. **St. John's Anglican Church, Thalassery** & **Thalassery Fort (ASI Monument)** (Kannur) — `55.2 m`
7. **Mother of God Cathedral (Valiyapalli)** & **Valiyangadi (Big Bazaar) Heritage Market** (Kozhikode) — `57.3 m`
8. **Kanakakkunnu Palace** & **Nishagandhi Auditorium** (Thiruvananthapuram) — `59.8 m`
9. **Thangassery Beach** & **Thangassery Lighthouse** (Kollam) — `67.1 m`
10. **St. John's Anglican Church, Thalassery** & **Thalassery Lighthouse** (Kannur) — `74.3 m`

---

## 4. Duplicate Image Issues (`2` Destination Groups + `1` Gallery Group)

| Group | District | Destinations Sharing URL | Current Image URL | Note |
|---|---|---|---|---|
| 1 | Kollam | `Oachira Parabrahma Temple` (`id=83`) & `Ammachiveedu Muhurthi Temple` (`id=89`) | `https://commons.wikimedia.org/wiki/Special:FilePath/Oachira_Temple_Aalthara.jpg?width=1200` | `Oachira_Temple_Aalthara.jpg` depicts Oachira (`id=83`). `Ammachiveedu Muhurthi Temple` (`id=89`, Tangasseri, Kollam) is reusing Oachira's photo and needs an authentic Ammachiveedu image or curated non-SVG temple fallback / Wikimedia upload check. |
| 2 | Pathanamthitta | `Sabarimala Sree Dharma Sastha Temple` (`id=103`) & `Malikappuram Devi Temple` (`id=105`) | `https://thumb.wikimedia.org/wikipedia/commons/thumb/5/5e/Sabarimala_3.jpg/1280px-Sabarimala_3.jpg?...` | `Sabarimala_3.jpg` is also duplicated in `DestinationImage` rows `1` (`id=103`) and `3` (`id=105`). `Malikappuram Devi Temple` (`id=105`) should receive its own distinct verified photograph or verified unique image so neither `main_image_url` nor `DestinationImage` repeats the identical file. |

---

## 5. Destinations Currently Without Photographs (`75` Using SVG Fallback)

Breakdown (`main_image` is blank and `main_image_url` is blank on `75` records): **Ernakulam (1), Kannur (23), Kasaragod (20), Kozhikode (8), Malappuram (3), Palakkad (4), Thrissur (5), Wayanad (11)**.

| # | ID | District | Destination Name | Category SVG Fallback | Status |
|---:|---:|---|---|---|---|
| 1 | 336 | Ernakulam | Kanjiramattom Mosque (Shaikh Fhareedudheen Maqbara) | `temples-and-religious.svg` | VERIFIED |
| 2 | 557 | Kannur | Alakapuri Waterfalls, Kanjirakolly | `waterfalls.svg` | VERIFIED |
| 3 | 548 | Kannur | Baby Beach & Burnassery Coast, Kannur | `beaches-and-coastal.svg` | VERIFIED |
| 4 | 545 | Kannur | Chal Beach Eco-Coast, Azhikode | `beaches-and-coastal.svg` | VERIFIED |
| 5 | 544 | Kannur | Ettikulam Beach, Ezhimala Coast | `beaches-and-coastal.svg` | VERIFIED |
| 6 | 566 | Kannur | Gundert Bungalow & Museum, Illikkunnu | `historical-places-and-museums.svg` | VERIFIED |
| 7 | 585 | Kannur | Holy Trinity Cathedral, Burnassery (Kannur) | `temples-and-religious.svg` | VERIFIED |
| 8 | 568 | Kannur | Kannur Lighthouse & Maritime Museum | `historical-places-and-museums.svg` | VERIFIED |
| 9 | 560 | Kannur | Kattampally Wetlands & Birdwatching Sanctuary | `wildlife-and-ecotourism.svg` | VERIFIED |
| 10 | 586 | Kannur | Kerala Folklore Academy & Chirakkal Palace Museum | `parks-culture-and-entertainment.svg` | VERIFIED |
| 11 | 555 | Kannur | Kunnathur Padi Sacred Forest Abode | `hill-stations-and-nature.svg` | PENDING |
| 12 | 570 | Kannur | Madayi Fort Ruins (Pazhi Kotta) | `historical-places-and-museums.svg` | VERIFIED |
| 13 | 578 | Kannur | Madayi Kavu (Thiruvarkadu Bhagavathy Temple) | `temples-and-religious.svg` | VERIFIED |
| 14 | 579 | Kannur | Madayi Old Juma Masjid (Malik Dinar Mosque) | `temples-and-religious.svg` | VERIFIED |
| 15 | 556 | Kannur | Meenmutty Waterfalls, Aralam Forest | `waterfalls.svg` | VERIFIED |
| 16 | 571 | Kannur | Odam Handloom Museum (HANVEEV), Payyambalam | `historical-places-and-museums.svg` | VERIFIED |
| 17 | 549 | Kannur | Puthiyangadi Beach, Madayi | `beaches-and-coastal.svg` | VERIFIED |
| 18 | 589 | Kannur | Sadhoo Merry Kingdom, Chala | `parks-culture-and-entertainment.svg` | VERIFIED |
| 19 | 552 | Kannur | Sasipara Viewpoint, Kanjirakolly Hills | `hill-stations-and-nature.svg` | VERIFIED |
| 20 | 590 | Kannur | Sea View Park (Centenary Park), Thalassery | `parks-culture-and-entertainment.svg` | VERIFIED |
| 21 | 580 | Kannur | Sree Ramaswami Temple, Thiruvangad (Thalassery) | `temples-and-religious.svg` | VERIFIED |
| 22 | 581 | Kannur | Sree Sundareswara Temple, Talap (Kannur) | `temples-and-religious.svg` | VERIFIED |
| 23 | 569 | Kannur | Thalassery Lighthouse | `historical-places-and-museums.svg` | PENDING |
| 24 | 587 | Kannur | Vismaya Water Theme Park, Parassinikadavu | `parks-culture-and-entertainment.svg` | VERIFIED |
| 25 | 595 | Kasaragod | Azhithala River-Mouth Beach, Nileshwar | `beaches-and-coastal.svg` | VERIFIED |
| 26 | 591 | Kasaragod | Bekal Beach Park & Pallikere Coast | `beaches-and-coastal.svg` | VERIFIED |
| 27 | 629 | Kasaragod | Bekal Hole Aqua Park | `parks-culture-and-entertainment.svg` | VERIFIED |
| 28 | 612 | Kasaragod | Chandragiri River Boat Cruise Terminal | `dams-lakes-and-backwaters.svg` | VERIFIED |
| 29 | 597 | Kasaragod | Chithari Beach & River Estuary | `beaches-and-coastal.svg` | VERIFIED |
| 30 | 596 | Kasaragod | Hosdurg & Kanhangad Beachfront | `beaches-and-coastal.svg` | VERIFIED |
| 31 | 614 | Kasaragod | Kammadam Sacred Grove (Kammadam Kavu), Bheemanady | `wildlife-and-ecotourism.svg` | VERIFIED |
| 32 | 626 | Kasaragod | Kanila Shree Bhagavathi Temple, Manjeshwar | `temples-and-religious.svg` | VERIFIED |
| 33 | 593 | Kasaragod | Kanwatheertha Beach, Manjeshwar | `beaches-and-coastal.svg` | VERIFIED |
| 34 | 592 | Kasaragod | Kappil Beach & Coastal Lagoon, Bekal | `beaches-and-coastal.svg` | VERIFIED |
| 35 | 628 | Kasaragod | Kasaragod Weavers' Cooperative Society (GI Saree Hub) | `parks-culture-and-entertainment.svg` | VERIFIED |
| 36 | 608 | Kasaragod | Kottancheri Hills Forest Range | `hill-stations-and-nature.svg` | PENDING |
| 37 | 611 | Kasaragod | Kottappuram Backwaters & Houseboat Terminal, Nileshwar | `dams-lakes-and-backwaters.svg` | VERIFIED |
| 38 | 605 | Kasaragod | Maipady Palace (Kumbla Kingdom Royal Residence) | `historical-places-and-museums.svg` | PENDING |
| 39 | 609 | Kasaragod | Malom Waterfalls (Theanvarikallu & Edakkanam) | `waterfalls.svg` | VERIFIED |
| 40 | 625 | Kasaragod | Manjeshwar Jain Basti (Chaturmukha Temple) | `temples-and-religious.svg` | VERIFIED |
| 41 | 624 | Kasaragod | Nellikunnu Muhyaddin Juma Masjid | `temples-and-religious.svg` | VERIFIED |
| 42 | 598 | Kasaragod | Padanna Coastal Backwater Shore | `beaches-and-coastal.svg` | VERIFIED |
| 43 | 594 | Kasaragod | Thaikadappuram Beach & Olive Ridley Estuary | `beaches-and-coastal.svg` | VERIFIED |
| 44 | 623 | Kasaragod | Theruvath Juma Masjid, Kasaragod | `temples-and-religious.svg` | VERIFIED |
| 45 | 491 | Kozhikode | Azhakodi Devi Temple | `temples-and-religious.svg` | VERIFIED |
| 46 | 465 | Kozhikode | Elathur Beach & Korapuzha Estuary | `beaches-and-coastal.svg` | VERIFIED |
| 47 | 464 | Kozhikode | Moodadi Beach | `beaches-and-coastal.svg` | VERIFIED |
| 48 | 462 | Kozhikode | Parappally Beach & Historic Mosque Coast, Koyilandy | `beaches-and-coastal.svg` | VERIFIED |
| 49 | 488 | Kozhikode | Sree Pisharikavu Devi Temple, Koyilandy | `temples-and-religious.svg` | VERIFIED |
| 50 | 460 | Kozhikode | Thikkodi Drive-in Beach | `beaches-and-coastal.svg` | VERIFIED |
| 51 | 478 | Kozhikode | Valiyangadi (Big Bazaar) Heritage Market | `parks-culture-and-entertainment.svg` | VERIFIED |
| 52 | 490 | Kozhikode | Varakkal Sree Durga Devi Temple | `temples-and-religious.svg` | VERIFIED |
| 53 | 448 | Malappuram | Aruvakkode Pottery Village (Kumbham), Nilambur | `parks-culture-and-entertainment.svg` | VERIFIED |
| 54 | 445 | Malappuram | Kottakkal Arya Vaidya Sala Herbal Garden | `wildlife-and-ecotourism.svg` | PENDING |
| 55 | 443 | Malappuram | Malappuram Valiya Juma Masjid (Shuhada Masjid) | `temples-and-religious.svg` | VERIFIED |
| 56 | 400 | Palakkad | Chulliyar Dam | `dams-lakes-and-backwaters.svg` | VERIFIED |
| 57 | 395 | Palakkad | Fantasy Park, Malampuzha | `parks-culture-and-entertainment.svg` | VERIFIED |
| 58 | 399 | Palakkad | Meenkara Dam | `dams-lakes-and-backwaters.svg` | VERIFIED |
| 59 | 418 | Palakkad | Thunchath Gurumadam, Chittur | `historical-places-and-museums.svg` | VERIFIED |
| 60 | 350 | Thrissur | Cheppara Rock Garden & Viewpoint | `hill-stations-and-nature.svg` | VERIFIED |
| 61 | 378 | Thrissur | Kauthuka Park, Chalakudy | `parks-culture-and-entertainment.svg` | VERIFIED |
| 62 | 348 | Thrissur | Pathazhakundu Dam | `dams-lakes-and-backwaters.svg` | VERIFIED |
| 63 | 375 | Thrissur | Thrissur Zoological Park, Puthur | `wildlife-and-ecotourism.svg` | VERIFIED |
| 64 | 377 | Thrissur | Vaidyaratnam Ayurveda Museum, Ollur | `historical-places-and-museums.svg` | VERIFIED |
| 65 | 534 | Wayanad | 900 Kandi Skywalk Glass Bridge & Eco-Park | `parks-culture-and-entertainment.svg` | VERIFIED |
| 66 | 509 | Wayanad | Aranamala Foothill Tea Trails & Stream Track, Meppadi | `hill-stations-and-nature.svg` | PENDING |
| 67 | 496 | Wayanad | Banasura Hill Trekking Base (Padinjarathara) | `hill-stations-and-nature.svg` | PENDING |
| 68 | 506 | Wayanad | Chethalayam Waterfalls, Kidanganad | `waterfalls.svg` | VERIFIED |
| 69 | 525 | Wayanad | Korome Historic Timber Mosque | `temples-and-religious.svg` | VERIFIED |
| 70 | 507 | Wayanad | Makkiyad (Banasura) Meenmutty Waterfalls | `waterfalls.svg` | VERIFIED |
| 71 | 517 | Wayanad | Muniyara Megalithic Dolmens & Menhirs, Ambalavayal | `historical-places-and-museums.svg` | VERIFIED |
| 72 | 500 | Wayanad | Neelimala View Point, Vaduvanchal | `hill-stations-and-nature.svg` | VERIFIED |
| 73 | 535 | Wayanad | Priyadarshini Tea Environs, Pancharakolly (Mananthavady) | `parks-culture-and-entertainment.svg` | VERIFIED |
| 74 | 522 | Wayanad | Sree Maha Ganapathi Temple, Sulthan Bathery | `temples-and-religious.svg` | VERIFIED |
| 75 | 527 | Wayanad | St. Mary's Church (Yavanarkulam), Mananthavady | `temples-and-religious.svg` | VERIFIED |

---

## 6. Pending & Expired Records Exposed to Public Views (`24`)

Currently `kerala_interactive_map_view`, `api_destinations_list`, `api_nearby_destinations`, and `district_destinations_view` query `Destination.objects.all()`, exposing all `18 PENDING` and `6 EXPIRED` destinations alongside `VERIFIED` ones even though the map sidebar displays the label `"VERIFIED DESTINATIONS"`:

- **6 `EXPIRED`:** `326` Kodanad Elephant Training Centre (`ernakulam`, Closed 2016), `567` Thalassery Historic Pier (`kannur`), `480` Old Kozhikode Beach Lighthouse (`kozhikode`), `450` Ponnani Nila Heritage Museum (`malappuram`), `416` JP Smriti Vanam & Walayar Deer Park (`palakkad`, Closed), `504` Meenmutty Waterfalls, Vaduvanchal (`wayanad`).
- **18 `PENDING`:** `337` Kadambrayar Eco-Tourism Village (`ernakulam`), `275` Erattayar Dam (`idukki` — also `last_verified_date=None`), `539` Dharmadam Island (`kannur`), `562` Kottiyoor Wildlife Sanctuary (`kannur`), `555` Kunnathur Padi Sacred Forest Abode (`kannur`), `569` Thalassery Lighthouse (`kannur`), `608` Kottancheri Hills Forest Range (`kasaragod`), `605` Maipady Palace (`kasaragod`), `236` Mozart Art Gallery, Ayemenem (`kottayam` — also `last_verified_date=None`), `469` Vellarimala Forest Trekking Base (`kozhikode`), `445` Kottakkal Arya Vaidya Sala Herbal Garden (`malappuram`), `389` Muthikulam Forest Reserve (`palakkad`), `403` Parambikulam–Thunakadavu–Peruvaripallam Dam Circuit (`palakkad`), `401` Walayar Dam (`palakkad`), `349` Peringalkuthu Dam (`thrissur`), `509` Aranamala Foothill Tea Trails (`wayanad`), `496` Banasura Hill Trekking Base (`wayanad`), `511` Pakshipathalam Bird Sanctuary & Cave Trek (`wayanad`).

---

## 7. Data Model & Map Trust Gaps Identified

1. **Public views do not default to `VERIFIED`/`LIVE`:** `destinations/views.py` lacks a default verified-status filter on map/API/listing endpoints, causing `PENDING` and closed `EXPIRED` sites to mix into `"VERIFIED DESTINATIONS"`.
2. **Map UI lacks verification filter & trust badges:** `templates/destinations/kerala_map.html` has District, Category, Text Search, Radius, and Route Mode filters, but no Verification Status filter (`Verified Only` default / `Pending` / `Expired` / `All`), no visual pin distinction by verification state, and no explicit GPS coordinate precision indicator or external OpenStreetMap / Google Maps verification links in popups/drawer.
3. **Closed sites use `EXPIRED` (`REJECTED` missing):** `core/models.py` (`VerificationStatus`) currently defines `LIVE`, `VERIFIED`, `ESTIMATED`, `PENDING`, and `EXPIRED`, without a dedicated `REJECTED` status if needed for permanently closed/excluded entries.
4. **Coordinate-precision model field:** `Destination` stores only one `(latitude, longitude)` pair without a `coordinate_precision` metadata indicator (e.g., `EXACT_ENTRANCE`, `VIEWPOINT`, `ESTIMATED_LOCALITY`, `BOUNDARY_SLIVER`).

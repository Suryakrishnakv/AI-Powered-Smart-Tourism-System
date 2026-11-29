# New Destinations Candidate Verification & Duplicate Detection Report (Pre-Import Audit)

**Generated:** 2026-11-29 | **Baseline Live Database (`smart_tourism_db`):** `627` destinations across `14` districts (`603 VERIFIED`, `18 PENDING`, `6 EXPIRED`)  
**Total Candidates Investigated:** `56` (`4` per district × `14` Kerala districts)  
**Zero Database Writes Performed:** Pre-import verification gate prior to Phases 5–13.

---

## Executive Summary (56 Candidates Evaluated)

| Final Classification | Count | Action Before/During Phase 11 Import |
| --- | ---: | --- |
| **`VERIFIED` (Approved New Attractions)** | **25** | Ready for safe idempotent import with verified coordinates & sources |
| **`PENDING` (Requires Review / Permission Check)** | **5** | Import only as Admin review-queue records (hidden from default public recommendations) |
| **`EXPIRED` (Permanently Closed / Collapsed)** | **1** | Record strictly as `EXPIRED` advisory (`Valiyathura Sea Bridge & Pier`, collapsed 2024) |
| **`DUPLICATE – NOT INSERTED`** | **15** | Blocked — already present in existing `627` PostgreSQL records |
| **`REJECTED`** | **10** | Blocked — private industrial/closed resort, wrong district, or unidentifiable residential hamlet |
| **Total Candidates Audited** | **56** | **100% Accounted For** |

---

## Architecture & Schema Gap Check (Phases 1 & 5)
- **Existing Apps & Migrations Verified:** `core` (abstract `VerifiableDataModel`), `accounts` (`0001_initial`, `0002`), `destinations` (`0001`–`0004`).
- **Missing Status Choice Identified for Phase 5–6:** `VerificationStatus` in `core/models.py` currently includes `LIVE`, `VERIFIED`, `ESTIMATED`, `PENDING`, `EXPIRED`, but lacks **`REJECTED`**. A backward-compatible choice update + migration (`core`) can be added during Phase 5 if rejected candidates are stored in DB rather than excluded from insertion, alongside strict `verification_status__in=['VERIFIED', 'LIVE']` public filtering in public views/APIs/map/nearby search.

---

## District-by-District Audit of All 56 Candidates

### 1. Thiruvananthapuram (Existing DB: 50)
| Candidate | Result | Proposed Target Record / Exact Reason | Verified Coords & Source |
| --- | --- | --- | --- |
| 1. Valiyathura Sea Bridge and Pier | **`EXPIRED`** | *Valiyathura Historic Pier (Closed)* — 1956 pier suffered coastal erosion and partial 2024 collapse; entry prohibited | `8.464530, 76.926924` (inside `thiruvananthapuram`); The Hindu / IndiaTimes / Wikipedia |
| 2. Puthenthope Beach | **`VERIFIED`** | *Puthenthope Beach* — Distinct quiet coast ~15 km north of Thiruvananthapuram city | `8.573393, 76.836847` (inside `thiruvananthapuram`); Kerala Tourism / MakeMyTrip |
| 3. Perumathura Beach and Estuary | **`DUPLICATE – NOT INSERTED`** | Already stored in TVM DB as **`Muthalapozhi Harbour`** (`id=12`, `Perumathura, Chirayinkeezhu`, `8.6360, 76.7865`) | Existing PostgreSQL match |
| 4. Vizhinjam Rock-Cut Cave Temple | **`VERIFIED`** | *Vizhinjam Rock-Cut Cave Temple (ASI)* — 8th-century granite rock cave shrine; Tue–Sun 09:00–18:00, Closed Mondays | `8.381822, 76.991606` (inside `thiruvananthapuram`); ASI / Kerala Tourism |

### 2. Kollam (Existing DB: 50)
| Candidate | Result | Proposed Target Record / Exact Reason | Verified Coords & Source |
| --- | --- | --- | --- |
| 1. Kottarakkara Kathakali Heritage Centre | **`PENDING`** | *Kottarakkara Thampuran Memorial Museum of Classical Arts & Palace* — Historic palace gallery undergoes periodic restoration/Devaswom access checks | `9.005487, 76.783199` (inside `kollam`); Kerala Tourism / New Indian Express |
| 2. Achencoil Sastha Temple | **`DUPLICATE – NOT INSERTED`** | Already represented in Kollam DB by **`Achankovil`** (`id=76`, `9.0792, 77.2200`) covering the Achankovil forest settlement & shrine belt | Existing PostgreSQL match |
| 3. Kottarakkara Palace Heritage Site | **`DUPLICATE – NOT INSERTED`** | Same 350-year-old building complex as *Kottarakkara Thampuran Memorial Kathakali Museum* (#1 above) | Kerala Tourism |
| 4. Punalur Paper Mills Heritage Area | **`REJECTED`** | Private industrial manufacturing property; general public tourist entry is not permitted | LSG Kerala / The Hindu |

### 3. Pathanamthitta (Existing DB: 50)
| Candidate | Result | Proposed Target Record / Exact Reason | Verified Coords & Source |
| --- | --- | --- | --- |
| 1. Poonkunnam Viewpoint | **`REJECTED`** | No verified Pathanamthitta viewpoint named Poonkunnam (*Poonkunnam* is a neighbourhood in Thrissur) | Cross-district research verification |
| 2. Kumbanad Heritage Locations | **`REJECTED`** | General residential/commercial town near Thiruvalla without a single verified public monument | Kerala Tourism / Local research |
| 3. Kavumbhagom Heritage Area, Thiruvalla | **`REJECTED`** | Residential suburb ~3 km from Thiruvalla; region's heritage shrines (*Sree Vallabha*, *Kaviyoor*, *Paliakkara*) already exist in DB | Kerala Tourism |
| 4. Ranni Perunad Scenic Countryside | **`REJECTED`** | Generic countryside label; Ranni taluk's specific river/forest attractions (`14` records) are already stored | Live DB audit |

### 4. Alappuzha (Existing DB: 50)
| Candidate | Result | Proposed Target Record / Exact Reason | Verified Coords & Source |
| --- | --- | --- | --- |
| 1. Padanilam Parabrahma Temple | **`VERIFIED`** | *Padanilam Parabrahma Temple* — Unique open-air Omkaram temple in Nooranad famed for *Kettukazhcha* Sivarathri | `9.191748, 76.635280` (inside `alappuzha`); Wikipedia |
| 2. Vetticode Nagaraja Temple | **`VERIFIED`** | *Aadimoolam Vetticode Sree Nagaraja Swami Temple* — Ancient Kayamkulam serpent shrine distinct from Mannarasala | `9.170067, 76.583705` (inside `alappuzha`); Official Temple Portal |
| 3. Thiruvizha Mahadeva Temple | **`VERIFIED`** | *Thiruvizha Mahadeva Temple, Cherthala* — Historic Shiva shrine renowned for traditional *Marunnu Seva* | `9.640776, 76.324003` (inside `alappuzha`); Temple Portal |
| 4. Mannancherry Village Heritage Locations | **`REJECTED`** | General residential panchayat in Cherthala taluk without an independently verified standalone attraction | Verification audit |

### 5. Kottayam (Existing DB: 43)
| Candidate | Result | Proposed Target Record / Exact Reason | Verified Coords & Source |
| --- | --- | --- | --- |
| 1. Athirampuzha St. Mary's Forane Church | **`VERIFIED`** | *St. Mary's Forane Church, Athirampuzha* — Historic ~835 AD St. Sebastian pilgrim center | `9.667844, 76.532861` (inside `kottayam`); Official Church / Incredible India |
| 2. Kottayam Cheriyapally | **`VERIFIED`** | *St. Mary's Orthodox Syrian Church (Kottayam Cheriyapally)* — 1579 church renowned for rare vegetable-dye murals (distinct from Valiyapally) | `9.597572, 76.510099` (inside `kottayam`); Kerala Tourism / MOSC |
| 3. Aruvithura St. George Forane Church | **`VERIFIED`** | *St. George Forane Church, Aruvithura* — Prominent Meenachil riverside pilgrim basilica-style shrine with 120-ft bell tower | `9.691228, 76.772050` (inside `kottayam`); DTPC Kottayam |
| 4. Pala Heritage Town Attractions | **`REJECTED`** | Vague municipal town label; specific Pala-area attractions (*Bharananganam*, *St. Thomas Cathedral Pala*, *Lalam Mahadeva Temple*) are already in DB | Live DB audit |

### 6. Idukki (Existing DB: 43)
| Candidate | Result | Proposed Target Record / Exact Reason | Verified Coords & Source |
| --- | --- | --- | --- |
| 1. Anakkara Spice Garden Area | **`PENDING`** | Real spice-tourism hub between Munnar & Thekkady; individual gardens operate as private commercial tours without uniform public timings/gate pin | `9.664700, 77.158099` (inside `idukki`); Kerala Tourism |
| 2. Kumbappara Scenic Village | **`REJECTED`** | Offbeat rural hamlet without verified standalone visitor infrastructure or public attraction pin | Idukki Tourism audit |
| 3. Sree Narayanapuram Waterfalls, Rajakkad | **`VERIFIED`** | *Sree Narayanapuram (Ripple) Waterfalls, Rajakkad* — DTPC-managed stepped cascade on Muthirappuzhayar River | `9.961920, 77.090338` (inside `idukki`); Onmanorama / DTPC |
| 4. Chathurangapara Viewpoint | **`VERIFIED`** | *Chathurangapara Windmill Ridge Viewpoint* — Famous Kerala–TN border ridge on Udumbanchola hills | `9.894539, 77.211361` (inside `idukki`); Kerala Tourism |

### 7. Ernakulam (Existing DB: 50)
| Candidate | Result | Proposed Target Record / Exact Reason | Verified Coords & Source |
| --- | --- | --- | --- |
| 1. Kumbalangi Model Tourism Village | **`VERIFIED`** | *Kumbalangi Integrated Eco-Tourism Village* — India's pioneer model fishing village (Chinese nets, mangroves, bioluminescence) | `9.874059, 76.289442` (inside `ernakulam`); Kerala Tourism |
| 2. Pizhala Island | **`DUPLICATE – NOT INSERTED`** | Part of the 14-island Kadamakkudy archipelago already represented in DB as **`Kadamakkudy Islands`** (`10.025, 76.265`) | Existing PostgreSQL + Wikipedia |
| 3. Ezhikkara Village | **`PENDING`** | Verified rural Pokkali aquaculture landscape near North Paravur; requires specific verified public eco-point/landing gate before activation | `10.116418, 76.226945` (inside `ernakulam`); Kerala Tourism |
| 4. Chennamangalam Paliyam Heritage Surroundings | **`DUPLICATE – NOT INSERTED`** | Already stored in Ernakulam DB across **`Paliam Palace & Muziris Heritage Precinct`**, **`Chendamangalam Jewish Synagogue`**, and **`Kottayil Kovilakam`** | Live DB match (`ids=314,315,316`) |

### 8. Thrissur (Existing DB: 45)
| Candidate | Result | Proposed Target Record / Exact Reason | Verified Coords & Source |
| --- | --- | --- | --- |
| 1. Poomala Dam | **`VERIFIED`** | *Poomala Dam & Reservoir Park* — Scenic irrigation dam & walking lakeside near Mulankunnathukavu (free dam entry) | `10.602060, 76.242022` (inside `thrissur`); Manorama / Kerala Tourism |
| 2. Peechi Botanical Garden | **`DUPLICATE – NOT INSERTED`** | Already covered in Thrissur DB by **`KFRI Bambusetum & Botanical Arboretum, Peechi`** (`id=345`) and **`Peechi Dam & Landscaped Gardens`** (`id=343`) | Live DB match |
| 3. Ariyannur Umbrellas (Kudakkallu) | **`VERIFIED`** | *Ariyannur Kudakkallu (ASI Megalithic Umbrella Stones)* — Iron Age archaeological burial site distinct from Kandanassery Munimada rock-cut cave | `10.601608, 76.092006` (inside `thrissur`); DTPC Thrissur / ASI |
| 4. Kodungallur Cheraman Heritage Locations | **`DUPLICATE – NOT INSERTED`** | Already covered in DB by **`Cheraman Juma Masjid`**, **`Kottappuram Fort`**, **`Thiruvanchikulam Temple`**, **`Kodungallur Kurumba Temple`**, and **`Mar Thoma Shrine`** | Live DB match |

### 9. Palakkad (Existing DB: 35)
| Candidate | Result | Proposed Target Record / Exact Reason | Verified Coords & Source |
| --- | --- | --- | --- |
| 1. Thasrak – O. V. Vijayan Memorial | **`VERIFIED`** | *O. V. Vijayan Memorial (Khasak Smarakam), Thasrak* — Literary museum & *Njattupura* celebrating *Khasakkinte Itihasam* | `10.721175, 76.703269` (inside `palakkad`); Kerala Tourism / OVVSmarakam |
| 2. Kollengode Palace | **`REJECTED`** | *Kalari Kovilakam* in Kollengode (Palakkad) is a closed luxury CGH Ayurveda residential resort barred to drop-in tourists (public *Kollengode Palace Museum* is in **Thrissur** DB) | CGH Earth / Thrissur vs Palakkad audit |
| 3. Nenmara Vallanghy Heritage Village | **`VERIFIED`** | Concrete temple host: *Sree Nellikulangara Bhagavathy Temple, Nenmara* (anchor shrine of Nenmara Vallanghy Vela) | `10.593950, 76.601439` (inside `palakkad`); Kerala Tourism |
| 4. Thrithala Heritage Locations | **`REJECTED`** | Generic town label; Thrithala's concrete monument **`Kattilamadom Temple Monument, Thrithala`** (`id=417`) is already in Palakkad DB | Live DB match |

### 10. Malappuram (Existing DB: 32)
| Candidate | Result | Proposed Target Record / Exact Reason | Verified Coords & Source |
| --- | --- | --- | --- |
| 1. Poonthanam Illam, Angadipuram | **`VERIFIED`** | *Poonthanam Illam Memorial, Keezhattoor* — Restored 16th-century home of *Jnanappana* poet maintained by Guruvayur Devaswom | `11.051222, 76.224467` (inside `malappuram`); Kerala Tourism |
| 2. Thirurangadi Historic Heritage Locations | **`VERIFIED`** | Concrete monument: *Huzur Kacheri (Malappuram District Heritage Museum), Tirurangadi* (State Archaeology Museum, Tue–Sun 10–17 hrs) | `11.042228, 75.927931` (inside `malappuram`); LSG Kerala / New Indian Express |
| 3. Angadipuram Thirumandhamkunnu Heritage Surroundings | **`DUPLICATE – NOT INSERTED`** | Already stored in Malappuram DB as **`Thirumandhamkunnu Bhagavathy Temple`** (`id=439`, Angadipuram) | Live DB match |
| 4. Kottakkal Temple Heritage Locations | **`PENDING`** | Concrete historic shrine identified as *Sree Venkitathevar Shiva Temple, Kottappadi (Kottakkal)*; needs exact public/non-Hindu access & coordinates verification | `11.000481, 76.004758` (inside `malappuram`); Historical Kerala temple sources |

### 11. Kozhikode (Existing DB: 44)
| Candidate | Result | Proposed Target Record / Exact Reason | Verified Coords & Source |
| --- | --- | --- | --- |
| 1. Vadakara Sand Banks | **`VERIFIED`** | *Vadakara Sand Banks Beach* — Popular sunset spit at Kottakkal River confluence (free entry) | `11.569569, 75.588881` (inside `kozhikode`); Tripuntold / DTPC Kozhikode |
| 2. Vadakara Historical Heritage Locations | **`VERIFIED`** | Concrete monument: *Kunjali Marakkar Memorial Museum, Iringal (Kottakkal, Vadakara)* — State heritage naval museum (Tue–Sun 09:00–17:00, Closed Mon, ~₹10) | `11.548648, 75.609601` (inside `kozhikode`); DTPC Kozhikode / Incredible India |
| 3. Chombala Harbour | **`VERIFIED`** | *Chombala Fishing Harbour* — Active scenic Malabar coastal fishing harbour north of Vadakara | `11.662224, 75.556815` (inside `kozhikode`); OpenStreetMap / Coastal survey |
| 4. Kallayi River Timber Trade Heritage Locations | **`DUPLICATE – NOT INSERTED`** | Already stored in Kozhikode DB as **`Kallai Timber Yard & Historic Bridge Waterfront`** (`id=479`, `11.235104, 75.788685`) | Live DB match |

### 12. Wayanad (Existing DB: 41)
| Candidate | Result | Proposed Target Record / Exact Reason | Verified Coords & Source |
| --- | --- | --- | --- |
| 1. Muneeswaran Kunnu | **`VERIFIED`** | *Muneeswaran Kunnu Eco-Tourism Hills, Thalappuzha* — North Wayanad Forest Dept 07:00–18:00 meadow & shrine summit (~500 m trek) | `11.840651, 75.953877` (inside `wayanad`); Kerala Forest Dept / Tourism |
| 2. Panamaram Heronry | **`VERIFIED`** | *Panamaram Heronry Bird Reserve Overlook* — Malabar's largest mixed waterbird nesting islet (riverbank viewing only) | `11.739097, 76.073110` (inside `wayanad`); The Hindu / Kerala Forest Dept |
| 3. Pazhassi Park, Mananthavady | **`VERIFIED`** | *DTPC Pazhassi Park, Mananthavady* — Separate family riverside garden & boating park (09:00–19:00, Adults ₹40 / Children ₹20), distinct from *Pazhassi Tomb & Museum* | `11.788162, 76.001554` (inside `wayanad`); DTPC / Kerala Tourism Assoc |
| 4. Tholpetty Village Nature Locations | **`DUPLICATE – NOT INSERTED`** | Already covered in Wayanad DB by **`Wayanad Wildlife Sanctuary – Tholpetty Range`** (`id=513`, `11.951686, 76.059934`) | Live DB match |

### 13. Kannur (Existing DB: 55)
| Candidate | Result | Proposed Target Record / Exact Reason | Verified Coords & Source |
| --- | --- | --- | --- |
| 1. Kavvayi Island Interior Village Attractions | **`DUPLICATE – NOT INSERTED`** | Already represented in Kannur DB as **`Kavvayi Backwaters Jetty, Payyanur (Kannur Bank)`** (`id=559`) and in Kasaragod by **`Valiyaparamba Backwaters`** | Live DB match |
| 2. Chirakkal Kovilakam Heritage Surroundings | **`DUPLICATE – NOT INSERTED`** | Already in Kannur DB as **`Kerala Folklore Academy & Chirakkal Palace Museum`** (`id=586`, Kizhakke Kovilakam) | Live DB match |
| 3. Thalassery Jagannath Temple Heritage Complex | **`DUPLICATE – NOT INSERTED`** | Already in Kannur DB as **`Sree Jagannath Temple & Museum, Thalassery`** (`id=582`) | Live DB match |
| 4. Kanjirakolly Hill Village Attractions | **`DUPLICATE – NOT INSERTED`** | Already covered in Kannur DB by **`Sasipara Viewpoint, Kanjirakolly Hills`** (`id=552`) & **`Alakapuri Waterfalls, Kanjirakolly`** (`id=557`) | Live DB match |

### 14. Kasaragod (Existing DB: 39)
| Candidate | Result | Proposed Target Record / Exact Reason | Verified Coords & Source |
| --- | --- | --- | --- |
| 1. Kareem's Forest Park, Parappa | **`PENDING`** | *Kareem's Forest Park, Puliyamkulam (Parappa)* — Privately owned 32-acre forest sanctuary requiring prior owner approval/tour booking + exact Kinanoor-Parappa gate GPS verification | Kerala Tourism / Malabaroutes |
| 2. Mogral River Estuary | **`VERIFIED`** | *Mogral River Mangrove Estuary* — Open estuarine wetland at Mogral-Puthur prized for birdlife & mangroves | `12.544015, 74.968960` (inside `kasaragod`); Wikipedia / KarmicTourism |
| 3. Kumbla Backwater Village | **`VERIFIED`** | *Kumbla & Shiriya Mangrove Backwater Estuary* — Serene lagoon at Shiriya river mouth 10 km north of Kasaragod | `12.619690, 74.928260` (inside `kasaragod`); Kerala Tourism |
| 4. Nileshwar Heritage Village Attractions | **`DUPLICATE – NOT INSERTED`** | Already covered in Kasaragod DB by **`Nileshwar Kovilakam`**, **`Kottappuram Backwaters`**, **`Azhithala`**, & **`Thaikadappuram`** | Live DB match |

# Kerala Transport Hub Inventory — Phase 4

**Database:** PostgreSQL (`smart_tourism_db`) &bull; `destinations_transporthub`  
**Total Verified Hubs:** `74` across all `14` Kerala Districts  
**Last Verified Date:** `2026-12-01`

---

## 1. Summary by Transport Category

| Hub Category (`hub_type`) | Verified Count | Scope & Sources |
| --- | :---: | --- |
| International Airports (`AIRPORT`) | 4 | CIAL (`COK`), AAI/Adani (`TRV`), AAI (`CCJ`), KIAL (`CNN`) |
| Railway Stations (`RAILWAY`) | 27 | Southern Railway / IRCTC codes & OpenStreetMap verified coordinates |
| KSRTC Bus Stands (`KSRTC_BUS`) | 27 | KSRTC portals & OpenStreetMap verified coordinates across all 14 districts |
| Private / Municipal Bus Terminals (`PRIVATE_BUS`) | 2 | Palakkad Stadium, Kaloor Bus Station |
| Kochi Water Metro Terminals (`WATER_METRO`) | 9 | Kochi Water Metro Limited (KWML) & OpenStreetMap verified terminals |
| Ferry / Backwater Boat Jetties (`FERRY_JETTY`) | 5 | SWTD & DTPC backwater jetties (Alappuzha, Kollam, Kottayam) |
| **Total Verified Hubs** | **74** | **All 14 Districts Covered (`100%`)** |

---

## 2. District-Wise Coverage Summary

| District | Hubs Count | Included Hub Modes |
| --- | :---: | --- |
| Thiruvananthapuram | 6 | Airport (`TRV`), 2 Railway (`TVC`, `VAK`), 3 KSRTC |
| Kollam | 5 | 3 Railway (`QLN`, `KKZ`, `PUV`), 1 KSRTC, 1 Boat Jetty |
| Pathanamthitta | 2 | 1 Railway (`TRVL`), 1 KSRTC |
| Alappuzha | 6 | 3 Railway (`ALLP`, `CNGR`, `KYJ`), 1 KSRTC, 2 Boat Jetties |
| Kottayam | 5 | 1 Railway (`KTYM`), 2 KSRTC, 2 Boat Jetties |
| Idukki | 4 | 4 KSRTC (Adimali, Kumily, Munnar, Thodupuzha) — No passenger rail |
| Ernakulam | 18 | Airport (`COK`), 4 Railway (`ERS`, `ERN`, `AWY`, `AFK`), 3 KSRTC, 1 Private Bus, 9 Water Metro |
| Thrissur | 6 | 3 Railway (`TCR`, `CKI`, `GUV`), 3 KSRTC |
| Palakkad | 4 | 2 Railway (`PGT`, `SRR`), 1 KSRTC, 1 Private Bus |
| Malappuram | 4 | Airport (`CCJ`), 2 Railway (`TIR`, `NIL`), 1 KSRTC |
| Kozhikode | 2 | 1 Railway (`CLT`), 1 KSRTC |
| Wayanad | 2 | 2 KSRTC (Kalpetta, Sulthan Bathery) — No passenger rail |
| Kannur | 6 | Airport (`CNN`), 3 Railway (`CAN`, `PAY`, `TLY`), 2 KSRTC |
| Kasaragod | 4 | 2 Railway (`KZE`, `KGQ`), 2 KSRTC |

---

## 3. Complete Verified Hub Directory

| District | Type | Official Name | Code | Coordinates (`lat, lng`) | Primary Verification Source |
| --- | --- | --- | --- | --- | --- |
| Alappuzha | FERRY_JETTY | Alappuzha Finishing Point Boat Jetty (SWTD) | - | `9.500500, 76.345200` | Official Kerala Transport Authority |
| Alappuzha | FERRY_JETTY | Muhamma Boat Jetty | - | `9.607981, 76.365280` | OpenStreetMap / SWTD |
| Alappuzha | KSRTC_BUS | Alappuzha KSRTC Bus Stand | - | `9.493027, 76.339695` | OpenStreetMap / KSRTC |
| Alappuzha | RAILWAY | Alappuzha Railway Station | ALLP | `9.493600, 76.318300` | Official Kerala Transport Authority |
| Alappuzha | RAILWAY | Chengannur Railway Station | CNGR | `9.318900, 76.615200` | Official Kerala Transport Authority |
| Alappuzha | RAILWAY | Kayamkulam Junction Railway Station | KYJ | `9.170425, 76.506064` | OpenStreetMap / Southern Railway |
| Ernakulam | AIRPORT | Cochin International Airport (CIAL) | COK | `10.151840, 76.401910` | Cochin International Airport Ltd |
| Ernakulam | KSRTC_BUS | Aluva KSRTC Bus Stand | - | `10.106668, 76.357885` | OpenStreetMap / KSRTC |
| Ernakulam | KSRTC_BUS | Ernakulam KSRTC Bus Stand | - | `9.969300, 76.292800` | Official Kerala Transport Authority |
| Ernakulam | KSRTC_BUS | Muvattupuzha KSRTC Bus Stand | - | `9.977626, 76.578455` | OpenStreetMap / KSRTC |
| Ernakulam | PRIVATE_BUS | Kaloor Bus Station | - | `9.995131, 76.292100` | OpenStreetMap Survey |
| Ernakulam | RAILWAY | Aluva Railway Station | AWY | `10.107600, 76.357800` | Official Kerala Transport Authority |
| Ernakulam | RAILWAY | Angamaly for Kalady Railway Station | AFK | `10.190378, 76.382908` | OpenStreetMap / Southern Railway |
| Ernakulam | RAILWAY | Ernakulam Junction (South) Railway Station | ERS | `9.969800, 76.291200` | Official Kerala Transport Authority |
| Ernakulam | RAILWAY | Ernakulam Town (North) Railway Station | ERN | `9.991200, 76.288200` | Official Kerala Transport Authority |
| Ernakulam | WATER_METRO | Bolgatty Water Metro Terminal | - | `9.980377, 76.265461` | OpenStreetMap / Kochi Water Metro |
| Ernakulam | WATER_METRO | Cheranallur Water Metro Terminal | - | `10.056601, 76.274763` | OpenStreetMap / Kochi Water Metro |
| Ernakulam | WATER_METRO | Eloor Water Metro Terminal | - | `10.072579, 76.292373` | OpenStreetMap / Kochi Water Metro |
| Ernakulam | WATER_METRO | Fort Kochi Water Metro & Ferry Jetty | - | `9.968500, 76.244200` | Official Kerala Transport Authority |
| Ernakulam | WATER_METRO | High Court Water Metro Terminal | - | `9.985200, 76.273500` | Official Kerala Transport Authority |
| Ernakulam | WATER_METRO | Kakkanad Water Metro Terminal | - | `10.008022, 76.357853` | OpenStreetMap / Kochi Water Metro |
| Ernakulam | WATER_METRO | South Chittoor Water Metro Terminal | - | `10.036922, 76.271261` | OpenStreetMap / Kochi Water Metro |
| Ernakulam | WATER_METRO | Vypin Water Metro Terminal | - | `9.969492, 76.244975` | OpenStreetMap / Kochi Water Metro |
| Ernakulam | WATER_METRO | Vyttila Mobility Hub & Water Metro | - | `9.967400, 76.318900` | Official Kerala Transport Authority |
| Idukki | KSRTC_BUS | Adimali KSRTC Bus Stand | - | `10.011057, 76.956267` | OpenStreetMap / KSRTC |
| Idukki | KSRTC_BUS | Kumily KSRTC Bus Stand (Thekkady) | - | `9.607500, 77.162300` | Official Kerala Transport Authority |
| Idukki | KSRTC_BUS | Munnar KSRTC Bus Stand | - | `10.088900, 77.059500` | Official Kerala Transport Authority |
| Idukki | KSRTC_BUS | Thodupuzha KSRTC Bus Stand | - | `9.895900, 76.718400` | Official Kerala Transport Authority |
| Kannur | AIRPORT | Kannur International Airport | CNN | `11.918610, 75.547220` | Kannur International Airport Ltd |
| Kannur | KSRTC_BUS | Kannur KSRTC Bus Stand | - | `11.874670, 75.367957` | OpenStreetMap / KSRTC |
| Kannur | KSRTC_BUS | Thalassery KSRTC Bus Stand | - | `11.747879, 75.495999` | OpenStreetMap / KSRTC |
| Kannur | RAILWAY | Kannur Railway Station | CAN | `11.873600, 75.369400` | Official Kerala Transport Authority |
| Kannur | RAILWAY | Payyanur Railway Station | PAY | `12.104542, 75.190468` | OpenStreetMap / Southern Railway |
| Kannur | RAILWAY | Thalassery Railway Station | TLY | `11.748300, 75.492600` | Official Kerala Transport Authority |
| Kasaragod | KSRTC_BUS | Kanhangad KSRTC Bus Stand | - | `12.313251, 75.091287` | OpenStreetMap / KSRTC |
| Kasaragod | KSRTC_BUS | Kasaragod KSRTC Bus Stand | - | `12.502612, 74.991247` | OpenStreetMap / KSRTC |
| Kasaragod | RAILWAY | Kanhangad Railway Station | KZE | `12.309100, 75.091300` | Official Kerala Transport Authority |
| Kasaragod | RAILWAY | Kasaragod Railway Station | KGQ | `12.500800, 74.985400` | Official Kerala Transport Authority |
| Kollam | FERRY_JETTY | Kollam KSRTC / DTPC Boat Jetty | - | `8.890200, 76.584400` | Official Kerala Transport Authority |
| Kollam | KSRTC_BUS | Kollam KSRTC Bus Stand | - | `8.890212, 76.583194` | OpenStreetMap / KSRTC |
| Kollam | RAILWAY | Kollam Junction Railway Station | QLN | `8.886100, 76.594400` | Official Kerala Transport Authority |
| Kollam | RAILWAY | Kottarakkara Railway Station | KKZ | `9.007910, 76.766213` | OpenStreetMap / Southern Railway |
| Kollam | RAILWAY | Punalur Railway Station | PUV | `9.019153, 76.925501` | OpenStreetMap / Southern Railway |
| Kottayam | FERRY_JETTY | Kumarakom Boat Jetty | - | `9.619925, 76.430720` | OpenStreetMap / SWTD |
| Kottayam | FERRY_JETTY | Vaikom Boat Jetty | - | `9.748453, 76.387978` | OpenStreetMap / SWTD |
| Kottayam | KSRTC_BUS | Kottayam KSRTC Bus Stand | - | `9.589887, 76.523699` | OpenStreetMap / KSRTC |
| Kottayam | KSRTC_BUS | Pala KSRTC Bus Station | - | `9.712406, 76.682065` | OpenStreetMap / KSRTC |
| Kottayam | RAILWAY | Kottayam Railway Station | KTYM | `9.593900, 76.531300` | Official Kerala Transport Authority |
| Kozhikode | KSRTC_BUS | Kozhikode KSRTC Bus Stand | - | `11.258933, 75.786714` | OpenStreetMap / KSRTC |
| Kozhikode | RAILWAY | Kozhikode Railway Station | CLT | `11.247100, 75.781000` | Official Kerala Transport Authority |
| Malappuram | AIRPORT | Calicut International Airport (Karipur) | CCJ | `11.136840, 75.955300` | Airports Authority of India |
| Malappuram | KSRTC_BUS | Malappuram KSRTC Bus Depot | - | `11.043934, 76.071525` | OpenStreetMap / KSRTC |
| Malappuram | RAILWAY | Nilambur Road Railway Station | NIL | `11.258709, 76.215365` | OpenStreetMap / Southern Railway |
| Malappuram | RAILWAY | Tirur Railway Station | TIR | `10.916300, 75.923400` | Official Kerala Transport Authority |
| Palakkad | KSRTC_BUS | Palakkad KSRTC Bus Stand | - | `10.779838, 76.647618` | OpenStreetMap / KSRTC |
| Palakkad | PRIVATE_BUS | Palakkad Stadium Private Bus Stand | - | `10.768958, 76.654007` | OpenStreetMap Survey |
| Palakkad | RAILWAY | Palakkad Junction Railway Station (Olavakkode) | PGT | `10.802900, 76.641600` | Official Kerala Transport Authority |
| Palakkad | RAILWAY | Shoranur Junction Railway Station | SRR | `10.761100, 76.271900` | Official Kerala Transport Authority |
| Pathanamthitta | KSRTC_BUS | Pathanamthitta KSRTC Bus Stand | - | `9.264700, 76.787000` | KSRTC Official |
| Pathanamthitta | RAILWAY | Thiruvalla Railway Station | TRVL | `9.383500, 76.565300` | Southern Railway Official |
| Thiruvananthapuram | AIRPORT | Thiruvananthapuram International Airport | TRV | `8.482120, 76.920040` | Airport Authority / Adani Trivandrum |
| Thiruvananthapuram | KSRTC_BUS | Nedumangad KSRTC Bus Stand | - | `8.604201, 77.001711` | OpenStreetMap / KSRTC |
| Thiruvananthapuram | KSRTC_BUS | Thampanoor KSRTC Central Bus Terminal | - | `8.488200, 76.951900` | Official Kerala Transport Authority |
| Thiruvananthapuram | KSRTC_BUS | Vithura KSRTC Bus Stand | - | `8.672522, 77.084700` | OpenStreetMap / KSRTC |
| Thiruvananthapuram | RAILWAY | Thiruvananthapuram Central Railway Station | TVC | `8.487200, 76.952500` | Official Kerala Transport Authority |
| Thiruvananthapuram | RAILWAY | Varkala Sivagiri Railway Station | VAK | `8.736300, 76.722200` | Official Kerala Transport Authority |
| Thrissur | KSRTC_BUS | Chalakudy KSRTC Bus Stand | - | `10.302944, 76.331657` | OpenStreetMap / KSRTC |
| Thrissur | KSRTC_BUS | Guruvayur KSRTC Bus Station | - | `10.594495, 76.038548` | OpenStreetMap / KSRTC |
| Thrissur | KSRTC_BUS | Thrissur KSRTC Bus Stand | - | `10.517740, 76.209052` | OpenStreetMap / KSRTC |
| Thrissur | RAILWAY | Chalakudy Railway Station | CKI | `10.303705, 76.341338` | OpenStreetMap / Southern Railway |
| Thrissur | RAILWAY | Guruvayur Railway Station | GUV | `10.593692, 76.047315` | OpenStreetMap / Southern Railway |
| Thrissur | RAILWAY | Thrissur Railway Station | TCR | `10.514200, 76.208900` | Official Kerala Transport Authority |
| Wayanad | KSRTC_BUS | Kalpetta KSRTC Bus Stand | - | `11.610400, 76.082500` | Official Kerala Transport Authority |
| Wayanad | KSRTC_BUS | Sulthan Bathery KSRTC Bus Stand | - | `11.662600, 76.264700` | Official Kerala Transport Authority |

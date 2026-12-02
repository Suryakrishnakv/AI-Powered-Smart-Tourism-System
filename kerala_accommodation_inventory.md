# Kerala Accommodation Inventory — Phase 5

**Database:** PostgreSQL (`smart_tourism_db`) &bull; `accommodations_accommodation`  
**Total Verified Stays:** `32` across all `14` Kerala Districts and all `14` Stay Categories  
**Room Types & Pricing Records:** `57` `AccommodationRoomType` rows &bull; `57` `AccommodationPricing` rows  
**Last Verified Date:** `2026-12-02`

---

## 1. Category-Wise Breakdown (`14 / 14` Categories Covered)

| Accommodation Category | Verified Stays | Map Marker Group |
| --- | :---: | --- |
| Hotels | 3 | `HOTEL` |
| Budget Lodges | 2 | `HOTEL` |
| Resorts | 2 | `RESORT` |
| Luxury Stays | 2 | `RESORT` |
| Beach Resorts | 2 | `RESORT` |
| Homestays | 4 | `HOMESTAY` |
| Authorized Guest Houses | 2 | `HOMESTAY` |
| KTDC Properties | 2 | `KTDC` |
| Government Tourism Accommodation | 2 | `KTDC` |
| Forest and Eco-Tourism Accommodation | 4 | `FOREST_ECO` |
| Hill Station Stays | 2 | `FOREST_ECO` |
| Houseboats | 1 | `HOUSEBOAT` |
| Backwater Resorts | 2 | `HOUSEBOAT` |
| Campsites and Nature Stays | 2 | `CAMPSITE` |
| **Total Verified Properties** | **32** | **7 Interactive Map Groups** |

---

## 2. District-Wise Verified Stay Directory (`14 / 14` Districts Covered)

| District | Category | Property Name | Coordinates (`lat, lng`) | Provider / Source | Contact | Booking / Official URL |
| --- | --- | --- | --- | --- | --- | --- |
| Alappuzha | Houseboats | Alappuzha Accredited Backwater Houseboats (DTPC Terminal) | `9.503600, 76.351400` | Authorized Kerala Backwater Houseboat Registry | Not available | `https://www.keralatourism.org/houseboat` |
| Alappuzha | KTDC Properties | KTDC Ripple Land, Alappuzha | `9.500342, 76.412336` | KTDC | `+91-477-2244460` | `https://booking.ktdcbooking.com/` |
| Alappuzha | Backwater Resorts | KTDC Suvasam Lake Resort, Thanneermukkom | `9.607981, 76.365280` | KTDC | `+91 9400008558` | `https://booking.ktdcbooking.com/` |
| Ernakulam | Authorized Guest Houses | Ernakulam Government Guest House (PWD / Tourism) | `9.968875, 76.283659` | Department of Tourism / Govt. Guest House | Not available | `https://www.keralatourism.org/` |
| Ernakulam | Homestays | Fort Kochi Accredited Heritage Homestay Cluster | `9.967212, 76.239916` | Kerala Tourism Accredited Homestays | Not available | `https://www.keralatourism.org/homestays` |
| Ernakulam | Resorts | KTDC Bolgatty Palace & Island Resort, Kochi | `9.987100, 76.265000` | KTDC | `+91 9400008558` | `https://booking.ktdcbooking.com/` |
| Idukki | Homestays | 7's Castle Homestay, Koompanpara (Munnar Approach) | `10.025500, 76.988200` | Kerala Tourism Accredited Homestays | Not available | `https://www.keralatourism.org/homestays/7-s-castle-homestay-koompanpara-munnar/6386` |
| Idukki | Resorts | KTDC Aranya Nivas, Thekkady | `9.580500, 77.181142` | KTDC | `+91 9400008558` | `https://booking.ktdcbooking.com/` |
| Idukki | Luxury Stays | KTDC Lake Palace, Thekkady | `9.581800, 77.182500` | KTDC | `+91 9400008558` | `https://booking.ktdcbooking.com/` |
| Idukki | Forest & Eco-Tourism | KTDC Periyar House, Thekkady | `9.583200, 77.177800` | KTDC | `+91 9400008558` | `https://booking.ktdcbooking.com/` |
| Idukki | Hill Station Stays | KTDC Tea County Hill Resort, Munnar | `10.086996, 77.060091` | KTDC | `+91 9400008558` | `https://booking.ktdcbooking.com/` |
| Kannur | Budget Lodges | KTDC Loom Land (Yatri Nivas), Kannur | `11.874477, 75.370366` | KTDC | `+91-497-2960100` | `https://booking.ktdcbooking.com/` |
| Kannur | Beach Resorts | KTDC Malabar Courtyard, Muzhappilangad | `11.797215, 75.445503` | KTDC | `+91 9400008558` | `https://booking.ktdcbooking.com/` |
| Kasaragod | Campsites & Nature Stays | KTDC Bekal Beach Camp, Kasaragod | `12.395725, 75.037192` | KTDC | `+91 9400008558` | `https://booking.ktdcbooking.com/` |
| Kollam | Budget Lodges | KTDC Aqua Land (Yatri Nivas), Kollam | `8.887053, 76.590670` | KTDC | `+91-474-2745538` | `https://booking.ktdcbooking.com/` |
| Kollam | Campsites & Nature Stays | Thenmala Eco-Tourism Campsite & Nature Stay | `8.963400, 77.065100` | Thenmala Ecotourism Promotion Society | Not available | `https://www.keralatourism.org/ecotourism` |
| Kottayam | Govt. Tourism Accommodation | KTDC Tamarind Easy Hotel, Changanacherry | `9.442200, 76.539600` | KTDC | `+91 9400008558` | `https://booking.ktdcbooking.com/` |
| Kottayam | Backwater Resorts | KTDC Waterscapes Backwater Resort, Kumarakom | `9.596054, 76.430538` | KTDC | `+91 9400008558` | `https://booking.ktdcbooking.com/` |
| Kozhikode | Authorized Guest Houses | Government Guest House, Kozhikode | `11.255511, 75.769704` | Department of Tourism / Govt. Guest House | Not available | `https://www.keralatourism.org/` |
| Malappuram | Hotels | KTDC Tamarind Easy Hotel, Kondotty | `11.145720, 75.964375` | KTDC | `+91 9400008558` | `https://booking.ktdcbooking.com/` |
| Malappuram | Forest & Eco-Tourism | KTDC Tamarind Easy Hotel, Nilambur | `11.286508, 76.240739` | KTDC | `+91 9400008558` | `https://booking.ktdcbooking.com/` |
| Palakkad | Govt. Tourism Accommodation | KTDC Garden House, Malampuzha | `10.819100, 76.665248` | KTDC | `+91-491-2815217` | `https://booking.ktdcbooking.com/` |
| Palakkad | Hotels | KTDC Tamarind Easy Hotel, Mannarkkad | `10.992900, 76.456860` | KTDC | `+91 9400008558` | `https://booking.ktdcbooking.com/` |
| Pathanamthitta | Forest & Eco-Tourism | Gavi Eco-Tourism Green Mansion & Forest Stay | `9.435729, 77.159472` | KFDC | Not available | `https://www.keralatourism.org/ecotourism/destinations/gavi` |
| Thiruvananthapuram | Hill Station Stays | KTDC Golden Peak Hill Resort, Ponmudi | `8.760000, 77.115000` | KTDC | `+91-472-2890225` | `https://booking.ktdcbooking.com/` |
| Thiruvananthapuram | KTDC Properties | KTDC Grand Chaithram Hotel, Thiruvananthapuram | `8.487667, 76.952434` | KTDC | `+91-471-2330977` | `https://booking.ktdcbooking.com/` |
| Thiruvananthapuram | Beach Resorts | KTDC Hotel Samudra, Kovalam | `8.396230, 76.973207` | KTDC | `+91 9400008558` | `https://booking.ktdcbooking.com/` |
| Thiruvananthapuram | Luxury Stays | KTDC Mascot Hotel, Thiruvananthapuram | `8.508200, 76.952200` | KTDC | `+91 9400008558` | `https://booking.ktdcbooking.com/` |
| Thiruvananthapuram | Homestays | Varkala Accredited Homestay Hub (Kerala Tourism Listed) | `8.732800, 76.713900` | Kerala Tourism Accredited Homestays | Not available | `https://www.keralatourism.org/homestays` |
| Thrissur | Hotels | KTDC Tamarind Easy Hotel, Thrissur | `10.478697, 76.273651` | KTDC | `+91 9400008558` | `https://booking.ktdcbooking.com/` |
| Wayanad | Homestays | Aromal Homestay (Kerala Tourism Listed), Wayanad | `11.685358, 76.131995` | Kerala Tourism Accredited Homestays | Not available | `https://www.keralatourism.org/homestays/aromal-homestay/8409` |
| Wayanad | Forest & Eco-Tourism | KTDC Tamarind Hotel, Thirunelly (Wayanad) | `11.909898, 75.994875` | KTDC | `+91 9400008558` | `https://booking.ktdcbooking.com/` |

# Kerala Festival Inventory (`FestivalEvent`)

**Management Command:** `python manage.py seed_kerala_safety`  
**Total Seeded Festival Records:** `13` (`3` Confirmed `VERIFIED` with exact Gregorian dates; `10` Variable / Lunar / Malayalam-Calendar events tracked truthfully as `PENDING` with `dates_confirmed=False`)  

## 1. Confirmed Date Festivals (`VERIFIED`, `dates_confirmed=True`)
| Festival Name | District | Category | Dates | Source |
| :--- | :--- | :--- | :--- | :--- |
| Malabar Theyyam Ritual Art Season (North Kerala) | Kannur | `THEYYAM_RITUAL` | 2026-10-27 to 2027-05-31 | Kerala Tourism Events Portal |
| Sabarimala Mandala-Makaravilakku Pilgrimage Season | Pathanamthitta | `PILGRIMAGE` | 2026-11-17 to 2027-01-20 | Kerala Tourism / Travancore Devaswom Board |
| Cochin Carnival & Year-End Heritage Festival, Fort Kochi | Ernakulam | `DISTRICT_TOURISM` | 2026-12-25 to 2026-12-31 | Kerala Tourism Events Portal |

## 2. Variable / Annual Lunar-Calendar Festivals (`PENDING`, `dates_confirmed=False`)
Gregorian dates shift every year based on Malayalam star/lunar calendars (Kollavarsham / Panchangam) or annual DTPC announcements. No unverified future dates were invented:
1. **Onam State Harvest & Cultural Celebrations** — Thiruvananthapuram (`HARVEST_CULTURAL`, Chingam — Thiruvonam star)
2. **Vishu Celebrations (Kerala Astronomical New Year)** — Thrissur (`HARVEST_CULTURAL`, Medam 1)
3. **Thrissur Pooram** — Thrissur (`TEMPLE`, Medam — Pooram star)
4. **Attukal Pongala Festival** — Thiruvananthapuram (`TEMPLE`, Kumbham — Pooram star)
5. **Kottiyoor Vysakha Mahotsavam** — Kannur (`TEMPLE`, Edavam — Chothi to Chithira)
6. **Nehru Trophy Boat Race (Punnamada)** — Alappuzha (`BOAT_RACE`, August DTPC announcement)
7. **Aranmula Uthrattathi Boat Race (Vallam Kali)** — Pathanamthitta (`BOAT_RACE`, Chingam — Uthrattathi star)
8. **Malayattoor Perunal (St. Thomas International Shrine Feast)** — Ernakulam (`CHURCH`, Octave of Easter)
9. **Beemapally Uroos Festival** — Thiruvananthapuram (`MOSQUE`, Lunar Jamadul Akhir / Hijri calendar)
10. **Ernakulam / Bekal & District Tourism Cultural Weeks** — Kasaragod (`DISTRICT_TOURISM`, Annual DTPC schedule)

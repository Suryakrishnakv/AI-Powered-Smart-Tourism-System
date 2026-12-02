# Accommodation Verification, Governance & Audit Report — Phase 5

**Verification Architecture:** [accommodations/models.py](file:///d:/Surya/SmartTourism/accommodations/models.py) (`AccommodationVerificationStatus` + `AccommodationVerificationHistory`)

---

## 1. Four-Status Publishing Workflow

| Status (`AccommodationVerificationStatus`) | Public Search / Nearby / Map Visibility | Admin Dashboard | Notes |
| --- | :---: | :---: | --- |
| `VERIFIED` | **Shown normally** | Shown | Requires Kerala coordinate validation (`8.0–13.0`, `74.5–77.8`), source name, and verification date (`valid_until` honored). |
| `PENDING` | **Hidden from public** (`404` on direct URL for non-staff) | Shown & filterable | Default status for new draft records; only staff may promote to `VERIFIED`. |
| `EXPIRED` | **Excluded** | Shown in Missing/Expired review | Flags outdated records needing administrator re-verification. |
| `REJECTED` | **Excluded from all tourist results & AI picks** | Shown & auditable | Permanently hidden from tourist searches, comparisons, maps, and chatbot replies. |

---

## 2. Admin Governance Capabilities (`/stays/admin-manager/`)

Staff users can access [admin_accommodation_manager_view](file:///d:/Surya/SmartTourism/accommodations/views.py) (`@staff_member_required`):
- View real-time KPI counts (`Total Stays`, `Verified`, `Pending`, `Expired / Rejected`, `Missing Price`, `Placeholder Photos`) and filter across all **14 districts**.
- Add verified properties with Kerala coordinate bounds enforcement (`full_clean()`) and duplicate prevention (`unique_together = ('name', 'district')`).
- Update contact details, check-in/out timings, booking URLs, source names, and verification status inline.
- Manage room types (`AccommodationRoomType`) and published/indicative tariffs (`AccommodationPricing`).
- Upload validated property photographs (`validate_stay_image`: `.jpg`, `.jpeg`, `.png`, `.webp`, max `5 MB`).
- Inspect immutable `AccommodationVerificationHistory` audit entries (`entity_type`, `entity_id`, `changed_by`, `old_status -> new_status`, `change_summary`, `source_reference`, `created_at`).

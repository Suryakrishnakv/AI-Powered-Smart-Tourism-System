# Database Schema Documentation — All-India Smart Tourism (`smart_tourism_db`)

## 1. Core National Geographical Hierarchy
```
Country (India)
 └── StateOrUT (28 States + 8 Union Territories; code, slug, capital, region_type, tourism_helpline, coordinates)
      └── District (792 recognized LGD/official districts; state FK, district_code, former_names, headquarters, requires_additional_research, research_notes)
           ├── City (Cities, Towns, Villages; district FK, state FK, locality_type, is_major_hub)
           ├── TourismRegion (Curated tourism circuits; state FK, district FK)
           └── Destination (Tourist Destinations; state FK, district FK, category FK, nullable latitude/longitude, verification_status, provenance)
                ├── DestinationImage (Gallery images + source attribution & license_info)
                ├── AttractionSite (Micro-attractions / viewpoints / wings inside a Destination)
                ├── DestinationOperatingSchedule / DestinationPermitDetail / DestinationEntryFee
                ├── DestinationReview / FavoriteDestination / SavedTripStop
                └── CoordinateAuditLog
```

## 2. Progress Tracking & Audit Models (`destinations.0013`)
- **`StateProgress` (`destinations_stateprogress`)**:
  - `state` (`OneToOneField -> StateOrUT`)
  - `status` (`NOT_STARTED`, `RESEARCHING`, `DATA_COLLECTION`, `IMPORT_IN_PROGRESS`, `VALIDATION_IN_PROGRESS`, `COMPLETED`, `COMPLETED_WITH_PENDING`, `FAILED`)
  - `target_per_district` (`50`), `git_commit_hash`, `git_commit_message`, `git_pushed`, `notes`, `last_imported_at`, `updated_at`.
- **`ImportBatch` (`destinations_importbatch`)**:
  - `state` (`ForeignKey -> StateOrUT`)
  - `source_file`, `source_format`, `created_count`, `reused_count`, `updated_count`, `skipped_bad_coords`, `unknown_districts_count`, `verified_after_import`, `pending_after_import`, `status`, `summary_notes`, `created_at`.

## 3. Verification Governance & Non-Hallucination Constraints
- `VerifiableDataModel` abstract base provides `source_name`, `source_url`, `verification_status` (`VERIFIED`, `PENDING`, `EXPIRED`, `LIVE`), `last_verified_date`, and `valid_until`.
- Un-geolocated or un-sourced destinations remain strictly `PENDING` and are excluded from Leaflet marker pin rendering until GPS coordinates are verified.

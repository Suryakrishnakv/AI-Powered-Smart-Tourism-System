# Multi-Image Destination Gallery Data Architecture & Management Guide

## 1. Schema Architecture
- **Existing Model Reused & Extended:** `DestinationImage` ([destinations/models.py](destinations/models.py))
- **Relationship:** `Destination` (1) → `DestinationImage` (`many`, `related_name='gallery_images'`)
- **Fields Supported:**
  - `destination` (`ForeignKey` to `Destination`)
  - `image` (`ImageField`, validated for `.jpg`, `.jpeg`, `.png`, `.webp`, `.gif`, `.avif` and `<= 5 MB`)
  - `image_url` (`URLField` for verified external Wikimedia / official tourism images; duplicates rejected per destination)
  - `title`, `caption`, `alt_text`
  - `source_name`, `source_url`, `license_info`, `photographer_attribution`
  - `display_order` (ascending gallery sort order)
  - `is_primary` (single primary thumbnail constraint enforced per destination; keeps `Destination.main_image` / `main_image_url` aligned cleanly for listing performance)
  - `is_verified` (truthful photographic relevance verification flag)
  - `created_at`, `updated_at`

## 2. Listing vs. Detail Separation Rule
- **Listing cards** (`state_detail.html`, `district_list.html`, `india_search.html`) render **only 1 primary thumbnail** (`dest.display_image_url`) without querying `gallery_images` (`0` extra gallery queries).
- **Detail pages** (`destination_detail.html`) prefetch `gallery_images` and display the complete multi-image gallery and lightbox.

## 3. Idempotent Import & Enrichment CLI
```bash
# Backfill primary flags & sync single-image baselines cleanly
python manage.py import_destination_galleries --sync-primary

# Discover verified Wikimedia Commons multi-image galleries for destinations
python manage.py import_destination_galleries --enrich-wiki --limit 300 --per-dest 4 --save-json

# Re-import from version-controlled dataset
python manage.py import_destination_galleries --json-file destinations/data/galleries/india_galleries.json
```

## 4. Honesty & Attribution Policy
- Gallery counts honestly distinguish **Complete (`>= 3` verified images)**, **Incomplete (`1–2` images)**, and **Missing Images (`0` images)**.
- Random stock images, unrelated scenic photos, and duplicate URLs per destination are blocked. Every Wikimedia Commons photo stores its file description URL, Creative Commons license, and photographer attribution.

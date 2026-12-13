import json
import os

from django.core.management.base import BaseCommand
from django.db.models import Count

from destinations.models import Destination
from destinations.services.gallery_importer import (
    GALLERIES_DATA_DIR,
    fetch_wikipedia_gallery_candidates,
    get_gallery_coverage_report,
    import_gallery_records,
    sync_existing_primary_thumbnails,
)


class Command(BaseCommand):
    help = 'Sync primary thumbnails, enrich multi-image Wikimedia galleries, or import JSON gallery datasets.'

    def add_arguments(self, parser):
        parser.add_argument('--sync-primary', action='store_true', help='Backfill primary DestinationImage flags & missing primary entries')
        parser.add_argument('--enrich-wiki', action='store_true', help='Fetch real Wikimedia Commons gallery photos for landmarks with Wikipedia URLs')
        parser.add_argument('--limit', type=int, default=120, help='Maximum destinations to enrich per --enrich-wiki run')
        parser.add_argument('--per-dest', type=int, default=4, help='Max additional Commons photos per destination')
        parser.add_argument('--json-file', type=str, default='', help='Import verified gallery records from a JSON file')
        parser.add_argument('--save-json', action='store_true', help='Persist newly discovered gallery records to destinations/data/galleries/india_galleries.json')

    def handle(self, *args, **options):
        if options['sync_primary']:
            res = sync_existing_primary_thumbnails()
            self.stdout.write(self.style.SUCCESS(f"Primary thumbnail sync: {res}"))

        if options['json_file']:
            with open(options['json_file'], 'r', encoding='utf-8') as f:
                recs = json.load(f)
            res = import_gallery_records(recs)
            self.stdout.write(self.style.SUCCESS(f"Imported JSON gallery file: {res}"))

        if options['enrich_wiki']:
            import urllib.parse
            qs = (
                Destination.objects.filter(source_url__icontains='en.wikipedia.org/wiki/')
                .annotate(gal_cnt=Count('gallery_images'))
                .filter(gal_cnt__lt=3)
                .order_by('-is_featured', 'gal_cnt', 'id')[:options['limit']]
            )
            title_to_dests = {}
            for d in qs:
                part = d.source_url.split('/wiki/')[-1].split('#')[0].split('?')[0]
                wtitle = urllib.parse.unquote(part).replace('_', ' ').strip()
                if wtitle:
                    title_to_dests.setdefault(wtitle, []).append(d)

            # Also include verified iconic Kerala & featured destinations without full galleries by exact name
            feat_qs = (
                Destination.objects.filter(is_featured=True)
                .annotate(gal_cnt=Count('gallery_images'))
                .filter(gal_cnt__lt=3)[:60]
            )
            for d in feat_qs:
                clean_t = d.name.split('(')[0].split('&')[0].strip()
                if clean_t:
                    title_to_dests.setdefault(clean_t, []).append(d)

            self.stdout.write(f"Querying Wikipedia & Commons Category photos for {len(title_to_dests)} landmarks...")
            resolved = fetch_wikipedia_gallery_candidates(list(title_to_dests.keys()), max_per_title=options['per_dest'])

            new_records = []
            for wtitle, dest_list in title_to_dests.items():
                photos = resolved.get(wtitle, [])
                for d in dest_list:
                    for idx, ph in enumerate(photos, start=2):
                        new_records.append({
                            'destination_slug': d.slug,
                            'image_url': ph['image_url'],
                            'title': ph['title'],
                            'caption': ph['caption'],
                            'alt_text': f"{d.name} - {ph['title']}"[:255],
                            'source_name': 'Wikimedia Commons',
                            'source_url': ph['source_url'],
                            'license_info': ph['license_info'],
                            'photographer_attribution': ph['photographer_attribution'],
                            'display_order': idx,
                            'is_primary': False,
                            'is_verified': True,
                        })

            res = import_gallery_records(new_records)
            self.stdout.write(self.style.SUCCESS(f"Wikimedia enrichment import: {res}"))

            if options['save_json']:
                os.makedirs(GALLERIES_DATA_DIR, exist_ok=True)
                out_path = os.path.join(GALLERIES_DATA_DIR, 'india_galleries.json')
                existing = []
                if os.path.exists(out_path):
                    with open(out_path, 'r', encoding='utf-8') as f:
                        existing = json.load(f)
                seen_pairs = {(r.get('destination_slug'), r.get('image_url')) for r in existing}
                for r in new_records:
                    pair = (r['destination_slug'], r['image_url'])
                    if pair not in seen_pairs:
                        existing.append(r)
                        seen_pairs.add(pair)
                with open(out_path, 'w', encoding='utf-8') as f:
                    json.dump(existing, f, indent=2, ensure_ascii=False)
                self.stdout.write(self.style.SUCCESS(f"Saved {len(existing)} records to {out_path}"))

        rep = get_gallery_coverage_report()
        self.stdout.write(
            f"Gallery Summary: TotalDests={rep['total_destinations']}, WithAny={rep['with_any_image']}, "
            f"Multiple(>=2)={rep['with_multiple_images']}, Complete(>=3)={rep['complete_galleries']}, "
            f"Incomplete={rep['incomplete_galleries']}, Missing={rep['without_images']}, "
            f"TotalImages={rep['total_gallery_images']}, Verified={rep['verified_images']}"
        )

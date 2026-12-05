from django.core.management.base import BaseCommand
from destinations.services.geography import (
    check_missing_registry_districts,
    detect_district_duplicates,
    import_india_districts_from_registry,
)


class Command(BaseCommand):
    help = 'Safely import all verified Indian States, Union Territories, and Districts without duplicating existing records.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--overwrite-metadata',
            action='store_true',
            help='Update existing state image URLs from registry while keeping existing PKs and links intact.',
        )

    def handle(self, *args, **options):
        summary = import_india_districts_from_registry(
            overwrite_existing_metadata=options['overwrite_metadata']
        )
        dups = detect_district_duplicates()
        missing = check_missing_registry_districts()

        self.stdout.write(
            self.style.SUCCESS(
                f"All-India Districts Import Complete: "
                f"Created={summary['created']}, "
                f"ReusedExisting={summary['matched_existing']}, "
                f"UpdatedMetadata={summary['updated_metadata']}, "
                f"TotalDistrictsNow={summary['total_districts_now']}, "
                f"DuplicateCandidates={len(dups)}, "
                f"StillMissing={len(missing)}"
            )
        )
        if summary['skipped_states']:
            self.stdout.write(
                self.style.WARNING(f"Skipped missing state codes: {summary['skipped_states']}")
            )

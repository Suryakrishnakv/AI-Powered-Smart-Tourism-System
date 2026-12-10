from django.core.management.base import BaseCommand
from destinations.services.andhra_pradesh import (
    AP_CSV_PATH,
    import_andhra_pradesh_destinations,
)


class Command(BaseCommand):
    help = 'Safely import verified and pending documented Andhra Pradesh tourist destinations district by district.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--csv',
            action='store_true',
            help='Import from destinations/data/andhra_pradesh_destinations.csv instead of JSON.',
        )

    def handle(self, *args, **options):
        summary = import_andhra_pradesh_destinations(
            source_format='csv' if options['csv'] else 'json',
            file_path=AP_CSV_PATH if options['csv'] else None,
        )
        self.stdout.write(
            self.style.SUCCESS(
                f"Andhra Pradesh Import Complete: "
                f"Created={summary['created']}, "
                f"ReusedExisting={summary['reused_existing']}, "
                f"SkippedBadCoords={summary['skipped_bad_coords']}, "
                f"UnknownDistricts={summary['unknown_districts']}, "
                f"TotalAPDestinationsNow={summary['total_ap_destinations']}"
            )
        )

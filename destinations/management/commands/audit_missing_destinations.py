from django.core.management.base import BaseCommand

from destinations.models import StateOrUT
from destinations.services.discovery_audit import (
    audit_existing_database,
    generate_master_audit_report,
    generate_state_audit_markdown,
    sync_district_discovery_audits,
)


class Command(BaseCommand):
    help = 'Audit existing All-India tourism destinations, detect quality gaps/duplicates, and generate missing-places audit reports.'

    def add_arguments(self, parser):
        parser.add_argument('--state', type=str, default='', help='Optional state slug to audit')
        parser.add_argument('--report', action='store_true', help='Write master/state audit markdown reports')

    def handle(self, *args, **options):
        state_slug = (options.get('state') or '').strip()
        summary = audit_existing_database(state_slug=state_slug or None)
        audits = sync_district_discovery_audits(state_slug=state_slug or None)

        self.stdout.write(
            self.style.SUCCESS(
                f"Audited {summary['total_destinations']} destinations across {summary['total_districts']} districts "
                f"(Verified={summary['verified_destinations']}, Pending={summary['pending_destinations']}, "
                f"NoGPS={summary['missing_gps']}, NoImg={summary['missing_images']}, "
                f"OutOfBounds={len(summary['out_of_state_coords'])}, Dups={len(summary['duplicate_groups'])})."
            )
        )
        if options.get('report'):
            if state_slug:
                st = StateOrUT.objects.get(slug=state_slug)
                path = generate_state_audit_markdown(st, audits=audits)
                self.stdout.write(self.style.SUCCESS(f"Wrote state audit report: {path}"))
            else:
                path = generate_master_audit_report()
                self.stdout.write(self.style.SUCCESS(f"Wrote master audit report: {path}"))

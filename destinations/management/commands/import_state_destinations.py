from django.core.management.base import BaseCommand, CommandError

from destinations.models import StateOrUT, StateProgress
from destinations.services.state_importer import (
    get_state_data_file_path,
    import_state_destinations,
)


class Command(BaseCommand):
    help = "Idempotently import verified destinations for any Indian State/UT with ImportBatch & StateProgress tracking."

    def add_arguments(self, parser):
        parser.add_argument('state', nargs='?', help='State/UT slug or 2-letter code (e.g. arunachal-pradesh or AR)')
        parser.add_argument('--csv', dest='csv_path', help='Optional explicit CSV file path')
        parser.add_argument('--json', dest='json_path', help='Optional explicit JSON file path')
        parser.add_argument('--record-commit', dest='commit_hash', help='Record verified git commit hash on StateProgress')
        parser.add_argument('--commit-msg', dest='commit_msg', default='', help='Commit message summary')
        parser.add_argument('--pushed', action='store_true', help='Mark git commit as pushed to remote')

    def handle(self, *args, **options):
        state_arg = options.get('state')
        if not state_arg:
            raise CommandError("Specify a State/UT slug or code, e.g. 'arunachal-pradesh' or 'AR'.")

        if options.get('commit_hash'):
            st = (
                StateOrUT.objects.filter(slug__iexact=state_arg).first()
                or StateOrUT.objects.filter(code__iexact=state_arg).first()
            )
            if not st:
                raise CommandError(f"StateOrUT '{state_arg}' not found.")
            tracker, _ = StateProgress.objects.get_or_create(state=st)
            tracker.git_commit_hash = options['commit_hash'][:40]
            if options.get('commit_msg'):
                tracker.git_commit_message = options['commit_msg'][:255]
            tracker.git_pushed = bool(options.get('pushed'))
            tracker.save()
            self.stdout.write(
                self.style.SUCCESS(
                    f"Recorded commit {tracker.git_commit_hash} for {st.name} (pushed={tracker.git_pushed})."
                )
            )
            return

        if options.get('csv_path'):
            summary = import_state_destinations(
                state_arg, source_format='csv', file_path=options['csv_path']
            )
        elif options.get('json_path'):
            summary = import_state_destinations(
                state_arg, source_format='json', file_path=options['json_path']
            )
        else:
            st = (
                StateOrUT.objects.filter(slug__iexact=state_arg).first()
                or StateOrUT.objects.filter(code__iexact=state_arg).first()
            )
            if not st:
                raise CommandError(f"StateOrUT '{state_arg}' not found.")
            default_json = get_state_data_file_path(st, 'json')
            summary = import_state_destinations(state_arg, source_format='json', file_path=default_json)

        self.stdout.write(
            self.style.SUCCESS(
                f"{summary['state']} ({summary['state_code']}) Import Complete: "
                f"Created={summary['created']}, Reused={summary['reused']}, Updated={summary['updated']}, "
                f"BadCoords={summary['skipped_bad_coords']}, UnknownDistricts={summary['unknown_districts']}, "
                f"TotalNow={summary['total_destinations_now']} (Verified={summary['verified_now']}, Pending={summary['pending_now']})"
            )
        )

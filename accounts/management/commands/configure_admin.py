import os
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q


class Command(BaseCommand):
    help = (
        'Safely create or update the system administrator account using CLI options or '
        'environment variables (ADMIN_EMAIL / ADMIN_USERNAME / ADMIN_PASSWORD) without hardcoding secrets.'
    )

    def add_arguments(self, parser):
        parser.add_argument('--email', type=str, default='', help='Admin email address (overrides ADMIN_EMAIL)')
        parser.add_argument('--username', type=str, default='', help='Admin username (overrides ADMIN_USERNAME)')
        parser.add_argument('--password', type=str, default='', help='Admin password (overrides ADMIN_PASSWORD)')

    def handle(self, *args, **options):
        email = (options['email'] or os.environ.get('ADMIN_EMAIL', '')).strip().lower()
        username = (options['username'] or os.environ.get('ADMIN_USERNAME', '') or email).strip()
        password = options['password'] or os.environ.get('ADMIN_PASSWORD', '')

        if not email or not username or not password:
            raise CommandError(
                'Provide --email, --username, and --password or set ADMIN_EMAIL, ADMIN_USERNAME, and ADMIN_PASSWORD.'
            )

        User = get_user_model()
        with transaction.atomic():
            matches = list(
                User.objects.filter(Q(username__iexact=username) | Q(email__iexact=email)).order_by('id')
            )
            if len(matches) > 1:
                raise CommandError(
                    f'Multiple accounts match username "{username}" or email "{email}". Resolve duplicates manually before updating.'
                )

            if matches:
                admin_user = matches[0]
                admin_user.username = username
                admin_user.email = email
                admin_user.is_staff = True
                admin_user.is_superuser = True
                admin_user.is_active = True
                admin_user.set_password(password)
                admin_user.save()
                action_label = 'Updated'
            else:
                admin_user = User.objects.create_superuser(
                    username=username,
                    email=email,
                    password=password,
                )
                admin_user.is_active = True
                admin_user.save(update_fields=['is_active'])
                action_label = 'Created'

        self.stdout.write(
            self.style.SUCCESS(
                f'{action_label} superuser administrator "{admin_user.username}" ({admin_user.email}) securely.'
            )
        )

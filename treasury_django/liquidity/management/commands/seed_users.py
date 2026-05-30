"""Seed three demo users for evaluating the app.

Usage:  python manage.py seed_users
        make seed

DEMO USE ONLY - passwords are intentionally trivial.
"""
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand


DEMO_USERS = [
    # username, password, is_admin
    ('admin', 'admin', True),
    ('alice', 'alice', False),
    ('bob',   'bob',   False),
]


class Command(BaseCommand):
    help = 'Create three demo users (admin, alice, bob) for evaluating the app.'

    def add_arguments(self, parser):
        parser.add_argument('--if-empty', action='store_true',
                            help='Silently no-op if any of the demo users already exist '
                                 '(used by `make run` so re-runs are quiet).')

    def handle(self, *_args, **options):
        User = get_user_model()
        existing = set(User.objects
                       .filter(username__in=[u[0] for u in DEMO_USERS])
                       .values_list('username', flat=True))
        if options['if_empty'] and existing:
            return  # silent skip
        self.stdout.write('Seeding demo users ...')
        for username, password, is_admin in DEMO_USERS:
            if username in existing:
                self.stdout.write(f'  • {username:<6} already exists, skipping')
                continue
            if is_admin:
                User.objects.create_superuser(username, password=password)
            else:
                User.objects.create_user(username, password=password)
            badge = ' [admin]' if is_admin else ''
            self.stdout.write(self.style.SUCCESS(
                f'  [+] created {username:<6} (password: {password}){badge}'
            ))
        self.stdout.write('')
        self.stdout.write(self.style.WARNING(
            '  [!] These passwords are public - never use them outside a local demo.'
        ))

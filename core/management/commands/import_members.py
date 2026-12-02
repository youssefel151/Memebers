import secrets

from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from django.contrib.auth.hashers import make_password
from django.db import transaction
from openpyxl import load_workbook
from core.models import Member


class Command(BaseCommand):
    help = "Import members from an Excel file"

    def add_arguments(self, parser):
        parser.add_argument("path")

    def handle(self, *args, **options):
        wb = load_workbook(options["path"], read_only=True, data_only=True, keep_links=False)
        ws = wb.active
        created = 0

        for row in ws.iter_rows(min_row=2, values_only=True):
            first, last, email, phone = row[:4]
            if not email:
                continue

            with transaction.atomic():
                user, is_new = User.objects.get_or_create(
                    username=email,
                    defaults={
                        "first_name": first or "",
                        "last_name": last or "",
                        "email": email,
                        "password": lambda: make_password(secrets.token_urlsafe(32)),
                    },
                )
                Member.objects.get_or_create(
                    user=user, defaults={"phone": str(phone or "")}
                )
            created += is_new

        wb.close()
        self.stdout.write(self.style.SUCCESS(f"Done: {created} new members"))

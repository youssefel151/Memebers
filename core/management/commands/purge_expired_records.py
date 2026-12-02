from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from core.models import Attendance, EventRegistration, Guest, JoinApplication, Message


class Command(BaseCommand):
    help = "Review records past the configured retention limits. Add --apply to delete them."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true")

    @transaction.atomic
    def handle(self, *args, **options):
        now = timezone.now()
        scopes = {
            "applications": lambda cutoff: [
                JoinApplication.objects.filter(status="rejected", reviewed_at__lt=cutoff),
            ],
            "guests": lambda cutoff: [
                Guest.objects.filter(event__date__lt=cutoff, created_at__lt=cutoff)
                .exclude(checked_in_at__gte=cutoff),
            ],
            "attendance": lambda cutoff: [
                Attendance.objects.filter(event__date__lt=cutoff, scanned_at__lt=cutoff),
                EventRegistration.objects.filter(event__date__lt=cutoff, created_at__lt=cutoff),
            ],
            "messages": lambda cutoff: [Message.objects.filter(created_at__lt=cutoff)],
        }
        for kind, select_records in scopes.items():
            value = settings.ORIONEX_RETENTION.get(kind)
            if not value:
                self.stdout.write(f"{kind}: no approved period configured.")
                continue
            try:
                days = int(value)
                if days <= 0:
                    raise ValueError
                cutoff = now - timedelta(days=days)
            except (TypeError, ValueError, OverflowError) as error:
                raise CommandError(f"Configure a positive retention period for {kind}.") from error
            records = select_records(cutoff)
            if options["apply"]:
                count = sum(query.delete()[0] for query in records)
                self.stdout.write(f"{kind}: deleted {count} record(s).")
            else:
                count = sum(query.count() for query in records)
                self.stdout.write(f"{kind}: {count} record(s) eligible for deletion.")

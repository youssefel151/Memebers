from django.core.management.base import BaseCommand
from django.utils import timezone

from core.models import RateLimitBucket


class Command(BaseCommand):
    help = "Remove expired security rate-limit counters."

    def handle(self, *args, **options):
        deleted, _ = RateLimitBucket.objects.filter(expires_at__lt=timezone.now()).delete()
        self.stdout.write(f"Removed {deleted} expired rate-limit counters.")

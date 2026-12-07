from ipaddress import ip_address
from urllib.parse import urlsplit

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import URLValidator
from django.db.models.functions import Trim
from django.urls import reverse

from core.models import Partner

https_url = URLValidator(schemes=["https"])
LOCAL_SUFFIXES = (".localhost", ".local", ".internal", ".test", ".invalid", ".example", ".onion", ".home.arpa")


def attendee_url(public_id):
    origin = settings.SITE_URL.rstrip("/")
    try:
        https_url(origin)
        parts = urlsplit(origin)
        host = parts.hostname.rstrip(".")
        if origin != f"https://{parts.netloc}" or parts.username is not None or parts.port == 0:
            return None
        try:
            address = ip_address(host)
        except ValueError:
            if "." not in host or host.endswith(LOCAL_SUFFIXES):
                return None
        else:
            if not address.is_global or address.is_multicast:
                return None
    except (ValidationError, ValueError):
        return None
    return origin + reverse("live_qa:ask", args=[public_id])


def approved_partners():
    return Partner.objects.filter(active=True, logo_url__startswith="https://").alias(
        approval=Trim("logo_permission"),
    ).exclude(approval="")



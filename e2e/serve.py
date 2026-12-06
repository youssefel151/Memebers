"""Migrate and seed a fresh in-memory database, then serve on loopback."""
import json
import os
from uuid import UUID
from datetime import timedelta
from pathlib import Path

import django
from django.core.management import call_command
from django.db import connection
from django.utils import timezone


def main():
    port = int(os.environ.get("ORIONEX_E2E_PORT", "8765"))
    if not 1024 <= port <= 65535:
        raise ValueError("Use a local test port from 1024 through 65535.")
    os.environ["DJANGO_SETTINGS_MODULE"] = "e2e.django_settings"
    django.setup()
    if connection.vendor != "sqlite" or connection.settings_dict["NAME"] != ":memory:":
        raise RuntimeError("Playwright requires an in-memory SQLite database.")

    from django.contrib.auth import get_user_model
    from core.models import Event, GalleryItem, Guest, Member, Partner, Project, Responsibility
    from django.conf import settings

    with Path(__file__).with_name("fixtures.json").open(encoding="utf-8") as stream:
        fixtures = json.load(stream)

    call_command("migrate", interactive=False, verbosity=0)
    settings.STATIC_ROOT.mkdir(parents=True, exist_ok=True)
    users = get_user_model().objects
    for account in fixtures["accounts"]:
        user = users.create_user(
            username=account["email"],
            email=account["email"],
            password=account["password"],
            first_name=account["firstName"],
            last_name=account["lastName"],
            is_staff=account["admin"],
            is_superuser=account["admin"],
        )
        Member.objects.create(user=user)

    Event.objects.create(
        title=fixtures["eventTitle"],
        date=timezone.now() + timedelta(days=7),
        registration_open=True,
    )

    event_mode = os.environ.get("ORIONEX_E2E_EMPTY")
    if event_mode == "true":
        Event.objects.all().delete()
    elif event_mode != "single":
        now = timezone.now()
        for index in range(1, 15):
            Event.objects.create(
                title=f"Playwright Workshop {index:02d}",
                date=now + timedelta(days=index + 7),
                registration_open=index < 10,
            )
        full = Event.objects.create(title="Playwright Full Event", date=now + timedelta(days=40), capacity=1, registration_open=True)
        Event.objects.create(title="Playwright Past Event", date=now - timedelta(days=1), registration_open=True)
        event = Event.objects.get(title=fixtures["eventTitle"])
        for index, status in enumerate(("approved", "pending", "rejected"), start=1):
            Guest.objects.create(event=event, name=f"Synthetic {status} guest", status=status, qr_token=UUID(int=index))
        Guest.objects.create(event=full, name="Synthetic capacity holder", status="approved")
        public_member = Member.objects.get(user__username=fixtures["accounts"][0]["email"])
        public_member.public_profile_consent_at = now
        public_member.save(update_fields=["public_profile_consent_at"])
        Responsibility.objects.create(name="Synthetic Organizer").members.add(public_member)
        hidden_members = [Member.objects.get(user__username=fixtures["accounts"][1]["email"])]
        for name, visible, active in [("Moderated", False, True), ("Disabled", True, False)]:
            email = f"{name.lower()}@orionex.example.test"
            user = users.create_user(
                username=email, email=email, password=fixtures["accounts"][0]["password"],
                first_name="Synthetic", last_name=name, is_active=active,
            )
            hidden_members.append(Member.objects.create(user=user, public_team_visible=visible, public_profile_consent_at=now))
        project = Project.objects.create(title="Synthetic Published Project", status="completed", public=True)
        project.members.add(public_member, *hidden_members)
        Project.objects.create(title="Synthetic Private Project", status="completed")
        Project.objects.create(title="Synthetic Unfinished Project", status="active", public=True)
        logo = f"{os.environ['SITE_URL']}/static/core/orionex-mark.svg"
        Partner.objects.create(name="Synthetic Partner", website="https://partner.example.test/", logo_url=logo, logo_permission="Synthetic permission")
        Partner.objects.create(name="Synthetic Unlicensed Partner", logo_url=logo)
        Partner.objects.create(name="Synthetic Inactive Partner", active=False)
        GalleryItem.objects.create(title="Synthetic Gallery Image", media_url=logo, alt_text="Synthetic orbit illustration", publication_permission="Synthetic permission")
        GalleryItem.objects.create(title="Synthetic Unlicensed Image", media_url=logo)
        GalleryItem.objects.create(title="Synthetic Unpublished Image", media_url=logo, publication_permission="Synthetic permission", published=False)
        GalleryItem.objects.create(title="Synthetic Gallery Video", media_url=f"{os.environ['SITE_URL']}/__e2e__/video/", media_type="video", publication_permission="Synthetic permission")
        for browser in ("chromium", "firefox", "webkit"):
            email = f"reset-{browser}@orionex.example.test"
            users.create_user(username=email, email=email, password=fixtures["accounts"][0]["password"])

    # Keep requests on the migration thread so SQLite uses the seeded connection.
    call_command("runserver", f"127.0.0.1:{port}", use_reloader=False, use_threading=False, insecure_serving=True)


if __name__ == "__main__":
    main()

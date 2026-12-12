"""Seed an empty, migrated SQLite database under the local .e2e directory."""

import os
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import User
from django.db import connection, transaction
from django.utils import timezone

from core.models import Announcement, Attendance, Event, LearningResource, Member, Message, Project, Responsibility


database = Path(connection.settings_dict["NAME"]).resolve()
fixture_dir = (settings.BASE_DIR / ".e2e").resolve()
if (settings.PRODUCTION or connection.vendor != "sqlite" or not database.is_relative_to(fixture_dir)
        or not database.is_file() or User.objects.exists() or Event.objects.exists()):
    raise SystemExit("Use an empty, migrated development SQLite file under .e2e.")

password = os.environ["ORIONEX_TEST_PASSWORD"]
with transaction.atomic():
    member = Member.objects.create(user=User.objects.create_user(
        "native-member", email="native-member@example.test", first_name="Amal", password=password,
    ))
    admin = Member.objects.create(user=User.objects.create_superuser(
        "native-admin", email="native-admin@example.test", first_name="Alex", password=password,
    ))
    peer = Member.objects.create(user=User.objects.create_user(
        "native-other", email="native-other@example.test", first_name="Robin",
        last_name="ResponsablePrincipalPourLaVerificationDesNomsLongs",
    ))
    now = timezone.now()
    upcoming = Event.objects.create(title="Launch briefing", date=now + timedelta(days=1), registration_open=True)
    past = Event.objects.create(title="Feedback fixture", date=now - timedelta(days=1))
    Attendance.objects.bulk_create([Attendance(member=attendee, event=past) for attendee in (member, admin)])
    Event.objects.bulk_create([
        Event(title=f"Pagination fixture {index}", date=now - timedelta(days=index))
        for index in range(2, 17)
    ])
    project = Project.objects.create(title="Telemetry", leader=member)
    project.members.add(member)
    Announcement.objects.create(title="Workspace news", message="Browser test fixture")
    Responsibility.objects.create(name="Test coordinator")
    LearningResource.objects.create(title="Test guide", url="https://example.test/guide", contributor=member)
    Message.objects.create(sender=peer.user, recipient=member.user, body="Fixture message")

assert (member.user_id, admin.user_id, peer.user_id, upcoming.pk, past.pk, project.pk) == (1, 2, 3, 1, 2, 1)

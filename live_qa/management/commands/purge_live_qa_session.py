from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from live_qa.models import QASession, SessionStatus


class Command(BaseCommand):
    help = "Review or purge one closed, hidden Q&A session and its related records."

    def add_arguments(self, parser):
        parser.add_argument("session_id", type=int)
        parser.add_argument("--apply", action="store_true")

    @transaction.atomic
    def handle(self, *args, **options):
        session = QASession.objects.select_for_update().filter(pk=options["session_id"]).first()
        if not session:
            raise CommandError("Q&A session not found.")
        if session.status != SessionStatus.CLOSED or session.public_questions_visible:
            raise CommandError("Close the session and turn off public question visibility before purging it.")
        counts = (
            f"{session.questions.count()} questions, {session.assignments.count()} assignments, "
            f"{session.audit_entries.count()} audit entries"
        )
        session_id = session.pk
        if options["apply"]:
            session.delete()
            self.stdout.write(f"Purged Q&A session {session_id} and {counts}.")
        else:
            self.stdout.write(f"Dry run for Q&A session {session_id}: {counts}.")

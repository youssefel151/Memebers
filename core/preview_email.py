from django.core.mail.backends.base import BaseEmailBackend


class PreviewEmailBackend(BaseEmailBackend):
    """Skip delivery in Vercel previews without authenticated SMTP."""

    def send_messages(self, email_messages):
        return 0

"""Settings used only by the local Playwright server."""
from pathlib import Path
import os

# Load the real application configuration with controlled development inputs.
for name in (
    "DATABASE_URL", "DJANGO_TEST_DATABASE_URL", "DJANGO_SECRET_KEY",
    "DJANGO_CSRF_TRUSTED_ORIGINS", "DJANGO_STATIC_ROOT", "DJANGO_TRUST_PROXY_PROTO",
    "DJANGO_TRUST_PROXY_CLIENT_IP", "BLOB_READ_WRITE_TOKEN",
    "VERCEL_BLOB_READ_WRITE_TOKEN",
):
    os.environ.pop(name, None)

os.environ.update(
    DJANGO_ENV="development",
    DJANGO_DEBUG="true",
    VERCEL="0",
    DJANGO_ALLOWED_HOSTS="127.0.0.1",
    SITE_URL=f"http://127.0.0.1:{os.environ.get('ORIONEX_E2E_PORT', '8765')}",
    ORIONEX_MAINTENANCE_MODE=os.environ.get("ORIONEX_E2E_MAINTENANCE", "false"),
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    ORIONEX_OPERATOR_NAME="Synthetic Orionex",
    ORIONEX_PRIVACY_EMAIL="privacy@orionex.example.test",
    ORIONEX_MAIL_PROVIDER="Synthetic mail provider",
    ORIONEX_CNDP_REFERENCE="SYNTHETIC-001",
    ORIONEX_RETENTION_APPLICATIONS_DAYS="30",
    ORIONEX_RETENTION_GUESTS_DAYS="30",
    ORIONEX_RETENTION_ATTENDANCE_DAYS="30",
    ORIONEX_RETENTION_MESSAGES_DAYS="30",
)

from config.settings import *  # noqa: E402,F403

DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
STATIC_ROOT = Path(BASE_DIR) / ".e2e" / "static"
MEDIA_ROOT = Path(BASE_DIR) / ".e2e" / "media"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
DEBUG = False
ROOT_URLCONF = "e2e.urls"
CLIENT_IP_HEADER = "HTTP_X_ORIONEX_E2E_CLIENT"

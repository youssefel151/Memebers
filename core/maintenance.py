import os
from datetime import datetime, timezone

from django.conf import settings
from django.http import HttpResponse
from django.template.loader import render_to_string
from django.utils.cache import add_never_cache_headers


# Devices that connect during maintenance discard previously cached passes.
MAINTENANCE_WORKER = """
self.addEventListener('install', (event) => {
  event.waitUntil(self.skipWaiting());
});

self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys.filter((key) => key.startsWith('orionex-')).map((key) => caches.delete(key)));
    await self.clients.claim();
  })());
});
"""


class MaintenanceMiddleware:
    """Serve the maintenance page before sessions, views or file serving run."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Neon suspended production until its monthly compute allowance resets.
        # Check on each request so warm instances also reopen without a redeploy.
        awaiting_reset = (
            settings.VERCEL_DEPLOYMENT
            and os.environ.get("VERCEL_ENV") == "production"
            and datetime.now(timezone.utc) < datetime(2027, 1, 1, tzinfo=timezone.utc)
        )
        if not (settings.ORIONEX_MAINTENANCE_MODE or awaiting_reset):
            return self.get_response(request)

        request.get_host()
        if request.path_info == "/sw.js" and request.method in {"GET", "HEAD"}:
            response = HttpResponse(MAINTENANCE_WORKER, content_type="application/javascript; charset=utf-8")
            response["Service-Worker-Allowed"] = "/"
        else:
            response = HttpResponse(render_to_string("maintenance.html"), status=503)
            response["Retry-After"] = "3600"

        add_never_cache_headers(response)
        return response

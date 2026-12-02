"""Progressive Web App endpoints: manifest, service worker and offline page.

The service worker has to be served from the site root so that its scope covers
every page, which is why these are views instead of plain static files.
"""
import json
from base64 import b64encode
from hashlib import sha256
from pathlib import Path

from django.conf import settings
from django.http import HttpResponse
from django.templatetags.static import static
from django.utils.csp import CSP, build_policy
from django.views.decorators.cache import cache_control
from django.views.decorators.http import require_GET

SERVICE_WORKER_PATH = Path(__file__).resolve().parent / "static" / "core" / "sw.js"


@require_GET
@cache_control(public=True, max_age=3600)
def manifest(request):
    data = {
        "name": "Orionex Members",
        "short_name": "Orionex",
        "description": "Orionex community: events, member pass, projects and messages.",
        "start_url": "/home/",
        "scope": "/",
        "display": "standalone",
        "orientation": "portrait",
        "background_color": "#0b1026",
        "theme_color": "#0b1026",
        "lang": "en",
        "icons": [
            {"src": static("core/icon-192.png"), "sizes": "192x192", "type": "image/png", "purpose": "any"},
            {"src": static("core/icon-512.png"), "sizes": "512x512", "type": "image/png", "purpose": "any"},
            {"src": static("core/icon-maskable-512.png"), "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
        ],
        "shortcuts": [
            {"name": "My pass", "short_name": "Pass", "url": "/profile/"},
            {"name": "Events", "short_name": "Events", "url": "/activities/"},
            {"name": "Messages", "short_name": "Messages", "url": "/messages/"},
        ],
    }
    return HttpResponse(json.dumps(data), content_type="application/manifest+json")


@require_GET
@cache_control(no_cache=True, max_age=0)
def service_worker(request):
    response = HttpResponse(
        SERVICE_WORKER_PATH.read_text(encoding="utf-8"),
        content_type="application/javascript; charset=utf-8",
    )
    response["Service-Worker-Allowed"] = "/"
    return response


OFFLINE_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<meta name="theme-color" content="#0b1026">
<title>Offline · Orionex</title>
<style>
*{box-sizing:border-box}
body{margin:0;min-height:100vh;display:grid;place-items:center;padding:24px;background:#0b1026;color:#f6f7fb;font:16px/1.55 system-ui,-apple-system,'Segoe UI',Roboto,sans-serif;text-align:center}
main{width:min(100%,420px)}
h1{margin:0 0 8px;font-size:26px;letter-spacing:-.02em}
p{margin:0 0 18px;color:#aeb7d2}
.pass{display:none;margin:22px auto;padding:18px;border-radius:22px;background:#18204a;border:1px solid #303a63}
.pass img{display:block;width:min(100%,260px);margin:12px auto 0;border-radius:14px;background:#fff;padding:12px}
.pass strong{font-size:18px}
button{min-height:46px;padding:11px 22px;border:0;border-radius:999px;background:#8c78f2;color:#0b1026;font:700 15px system-ui,sans-serif}
</style>
</head>
<body>
<main>
<h1 data-t="title">You're offline</h1>
<p data-t="text">No connection right now. Your member pass still works at the entrance.</p>
<section class="pass" id="pass"><strong id="pass-name"></strong><img id="pass-qr" alt="Member QR code"></section>
<button type="button" id="retry" data-t="retry">Try again</button>
</main>
<script>
(function(){
  var fr={title:"Vous êtes hors ligne",text:"Pas de connexion pour le moment. Votre pass membre reste utilisable à l’entrée.",retry:"Réessayer"};
  try{
    if(localStorage.getItem('orionex-language')==='fr'){
      document.documentElement.lang='fr';
      document.querySelectorAll('[data-t]').forEach(function(n){n.textContent=fr[n.dataset.t]});
    }
    var pass=JSON.parse(localStorage.getItem('orionex-pass')||'null');
    if(pass&&pass.qr&&/^\\/qr\\/[0-9a-f-]+\\/?$/i.test(pass.qr)){
      document.getElementById('pass-name').textContent=pass.name||'';
      document.getElementById('pass-qr').src=pass.qr;
      document.getElementById('pass').style.display='block';
    }
  }catch(e){}
  document.getElementById('retry').addEventListener('click',function(){location.reload()});
})();
</script>
</body>
</html>
"""


@require_GET
@cache_control(public=True, max_age=300)
def offline(request):
    response = HttpResponse(OFFLINE_HTML, content_type="text/html; charset=utf-8")
    script = OFFLINE_HTML.split("<script>", 1)[1].split("</script>", 1)[0]
    digest = b64encode(sha256(script.encode()).digest()).decode()
    policy = {**settings.SECURE_CSP, "script-src": [CSP.SELF, f"'sha256-{digest}'"]}
    response["Content-Security-Policy"] = build_policy(policy)
    return response

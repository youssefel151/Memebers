# Orionex mobile polish: what changed

Drop these files into your project (same paths), then run `python manage.py collectstatic --noinput` before deploying.
Roll back the visual layer by removing the `polish.css` / `polish.js` lines from `base.html`.

New: core/pwa.py, core/static/core/{polish.css, polish.js, sw.js, icon-192.png, icon-512.png, icon-maskable-512.png, apple-touch-icon.png}
Edited: config/urls.py (3 routes), core/templates/core/{base,landing,login,scan,home}.html, core/static/core/site.css (removed render-blocking font @import)

- Installable app (manifest + service worker); member QR pass opens offline after one online visit to My profile
- Landing: hero first, join banner after the stats, starfield + logo mark on phones
- Phone dark mode followed on first visit; page transitions; scroll reveal; tap feedback; count-up stats
- Signed-in phone header decluttered (theme/language moved into the menu drawer)
- Readability: darker muted text, larger tiny labels, fonts with proper fallback
- Login keyboard hints + show/hide password; scanner result is large/colour-coded + vibrates
- Tap the QR on My profile to enlarge it
- FIX: home.html had double-encoded characters (shown as "â†’", "Â·"); repaired

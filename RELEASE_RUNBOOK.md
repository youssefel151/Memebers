# ORIONEX release runbook

## Workspace architecture

Django owns authentication, authorization, rendering, and writes. The registry in `core/context_processors.py` maps workspace routes to navigation sections and binds the shell to account and capability identity. Fragments mount in `#workspace-content` while the header, sidebar, and bottom navigation stay mounted. Fragment or identity mismatches trigger document recovery. Public pages, downloads, Live Q&A, and Django Admin have their own navigation.

`workspace-requests.js` provides same-origin Fetch, submission and response checks. Sign-in establishes a Django session and enters the workspace with a document navigation. Async forms preserve bound errors and report success after server confirmation. Navigation revisions and AbortControllers guard against stale responses. Logout, expiration, and identity changes clear the private shell. The browser masks the workspace before it can enter the back-forward cache.

`language.js` updates EN/FR copy and accessibility labels in place with server-localized validation metadata. Motion progressively enhances transitions and respects reduced motion. The mobile stylesheet and visual viewport script handle safe areas, touch targets, scrolling, and keyboard visibility. Conversation drafts stay in tab memory and clear on session teardown.

| Synchronization topic | Nominal interval |
| --- | --- |
| Summary badges | 25 seconds |
| Active / quiet conversation | 4.5 / 9 seconds, after three quiet polls |
| Inbox | 15 seconds |
| Notification list / open notification menu | 20 seconds |
| Event / activities / dashboard | 30 / 40 / 55 seconds |

The scheduler serializes background reads, pauses for foreground requests and hidden or offline tabs, staggers resume, and backs off on failure. Each server read checks authorization before ETag handling. Counts reuse per-request queries, inbox summaries aggregate in SQL, and conversation requests are incremental. The PWA uses `/home/` for identity and start URL, root scope, and standalone display. The worker caches only the generic offline page and eligible fingerprinted static assets, and retires old ORIONEX caches.

## Repeat local verification

Run `python manage.py check`, `python manage.py makemigrations --check --dry-run`, and `python manage.py collectstatic --noinput` with a fresh `DJANGO_STATIC_ROOT`. Run `python manage.py test --noinput` with development settings for SQLite, then with `DJANGO_TEST_DATABASE_URL` pointing to a disposable **UTF-8** PostgreSQL cluster. Allow the test role to create a dedicated database. Keep all tests isolated from hosted or personal data.

Create a fresh local browser fixture from PowerShell. Use a new fixture file and a password dedicated to the test accounts.

```powershell
New-Item -ItemType Directory -Force .e2e | Out-Null
$env:DJANGO_ENV = 'development'
$env:DJANGO_ALLOWED_HOSTS = '127.0.0.1'
$env:DATABASE_URL = 'sqlite:///' + (Join-Path $PWD '.e2e/release-browser.sqlite3').Replace('\','/')
$env:EMAIL_BACKEND = 'django.core.mail.backends.locmem.EmailBackend'
$env:ORIONEX_TEST_PASSWORD = '<local fixture password>'
python manage.py migrate --noinput
python manage.py shell -c 'exec(open("e2e/workspace-fixture.py", encoding="utf-8").read())'
python manage.py runserver 127.0.0.1:8740 --noreload
```

In a second shell set `ORIONEX_TEST_URL=http://127.0.0.1:8740`, `ORIONEX_TEST_MEMBER=native-member`, `ORIONEX_TEST_ADMIN=native-admin`, and the same fixture password. Use local Playwright and select `ORIONEX_BROWSER_ENGINE=chromium|firefox|webkit`. Set `ORIONEX_BROWSER_EXECUTABLE` only for a custom executable. For a targeted sweep, set `ORIONEX_TEST_WIDTHS` to a comma-separated list.

```powershell
node e2e/workspace-routes.cjs
node e2e/workspace-forms.cjs
node e2e/workspace-language-motion.cjs
node e2e/workspace-mobile.cjs
node e2e/workspace-sync.cjs
node e2e/workspace-pwa.cjs
node --test e2e/workspace-worker.test.cjs
# Chromium only. Use a clean fixture for scanner writes and timing.
node e2e/workspace-checkin.cjs
node e2e/workspace-a11y.cjs
node e2e/workspace-benchmark.cjs
node e2e/workspace-soak.cjs
python e2e/workspace-load.py .e2e/release-browser.sqlite3
```

Use separate fixture instances when running parallel browser suites to avoid synthetic writes or login rate limits affecting another suite. The load script copies the supplied SQLite fixture and issues concurrent Django Test Client calls. The browser benchmark uses loopback HTTP. Use authorized preview HTTP and PostgreSQL for production-like timing and capacity. See [release verification](RELEASE_VERIFICATION.md) for the measured results.

## Protected preview configuration

Obtain explicit approval before creating or altering a remote resource. Restrict preview access with Vercel Authentication, package a clean Git archive, and use an isolated PostgreSQL database and private Blob store with synthetic data. Give preview its own credentials, signing key, and SMTP sandbox. Restrict the sandbox to designated test recipients. Keep production webhooks, email distribution and jobs out of preview.

| Settings | Verification |
| --- | --- |
| Build and runtime | Use the Django preset, check actual Python/runtime and resolved packages, and verify `manage.py` resolves `config.wsgi.application`. Confirm Vercel ran fresh static collection and serves hashed assets. |
| Host and session | Configure `DJANGO_ENV`, `DJANGO_SECRET_KEY`, exact `DJANGO_ALLOWED_HOSTS`, HTTPS `SITE_URL`, and explicit `DJANGO_CSRF_TRUSTED_ORIGINS` where needed. Verify Vercel system host variables and proxy header trust. |
| Database | Configure Preview `DATABASE_URL` with TLS. Verify its identity before applying migrations. Keep `DJANGO_TEST_DATABASE_URL` exclusive to disposable tests. |
| Private files | Configure `BLOB_STORE_ID` with OIDC or a dedicated Blob token. Check a private upload, an authorized attachment download, denial of direct access, and deletion. Verify Vercel request and response limits for allowed files. |
| Sandbox mail | Configure `EMAIL_BACKEND`, `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, and `DEFAULT_FROM_EMAIL`. Verify recipient restrictions and HTTPS links. |
| Feature flags and privacy | Review `ORIONEX_MAINTENANCE_MODE`, `ORIONEX_LIVE_ENABLED` and its limits, public operator information and approved retention settings. The full variable names are in [.env.example](.env.example). |
| HTTPS, storage and errors | Verify redirects, secure session and CSRF cookies, CSP, HSTS, no-store, redacted proxy and application logs, sanitized 404/500 pages, and worker updates. |
| Capacity | Record function region, duration, memory, payload and concurrency limits, DB connection budget, representative latency and spend. |

Keep HSTS subdomain coverage and preload as operator decisions. Inventory HTTPS support for every affected hostname and review the consequences of opting in before enabling either. [Vercel Django deployment](https://vercel.com/docs/frameworks/full-stack/django) · [Deployment Protection](https://vercel.com/docs/deployment-protection) · [Function limits](https://vercel.com/docs/functions/limitations)

## Production release and rollback

1. Verify the Git checkpoint. Record the deployment ID and source SHA currently serving production in Vercel. `9e6c800` is the prior locally verified feature checkpoint. The local `origin/main` pointer was `9b288e0`. The live stable deployment ID requires operator verification.
2. Restore verified database and private-file backups in isolation. Check schema compatibility with the previous deployment. This checkpoint introduces no migrations.
3. After approval, create and verify the protected preview. Complete browser and physical-device checks, PostgreSQL integration, production-like performance, deployed headers, data separation, and email and Blob checks. Close applicable [privacy and CNDP gates](PRIVACY_OPERATIONS.md#release-privacy-checklist).
4. Obtain separate production approval. Use the existing Vercel release path with production-scoped settings. Rebuild for production if the tested preview used different or sandbox credentials. Verify the domain assignment and smoke test the public site, member and admin navigation, sync, a controlled QR check-in, private downloads, Live Q&A, and Django Admin. Monitor request errors, database connections, and latency.
5. On a critical regression, stop the rollout and use Vercel **Instant Rollback** to the recorded stable deployment. Check the production alias, cookies, existing and newly opened tabs, service worker update, critical writes, and sync. If the earlier application cannot use the current schema, pause writes and coordinate with the database owner. Database restoration is a separate decision because it can lose intervening writes.
6. Record the incident and correct it in a new reviewed commit. Keep the stable artifact and backup pointers in the release record. [Vercel promotion](https://vercel.com/docs/deployments/promoting-a-deployment) · [Vercel Instant Rollback](https://vercel.com/docs/instant-rollback)

```powershell
git switch feature/native-app-experience
git status --short --branch
git rev-parse HEAD
git merge-base --is-ancestor d467f06 HEAD
git log -1 --format="%h %s" origin/main
git diff --check 9e6c800..HEAD
git diff --name-status 9e6c800..HEAD
git archive --format=zip -o .e2e/orionex-release-source.zip HEAD
```

Only after approval, use `vercel deploy` from the approved preview project and source tree. Use `vercel rollback <recorded-stable-deployment-url>` only within the approved production rollback process. Verify project, environment, and domain before either action.

## Physical-device checklist

Use an iPhone with Safari and an Android with Chrome. Record OS and browser versions. Run in the browser and from the installed home-screen icon.

1. Confirm the current icon and launch screen. Rotate, change themes and language, and navigate Home, Events, Profile, Messages, and More. Check cutouts, scroll restoration, readable reports, and overflow with enlarged text.
2. Open the keyboard in login, Settings, search, the composer and an administrator form. Confirm focused fields and actions stay reachable and drafts survive navigation. Use VoiceOver or TalkBack to review errors, modal focus, zoom, and reduced motion.
3. Background and lock the device. Switch Wi-Fi, cellular and airplane mode. Verify quiet resume, recovery after an interrupted write, the generic offline page, and logout and expiration behavior in two tabs.
4. With a test event, use the real camera to verify a current pass, duplicate, invalid and inactive credentials, and an interrupted scan. Confirm offline relaunch cannot expose the pass. Repeat app launch after a worker update while a previous version remains installed.

# ORIONEX Phase 11 and 12 release verification

December 12, 2026. Scope starts from `9e6c800` and preserves the logo work in `d467f06`. The [runbook](RELEASE_RUNBOOK.md) contains the reproducible commands, preview settings, rollout and rollback steps, and physical-device checklist.

## Functional, browser, and database results

Linux hosting and physical mobile devices were outside the local test environment. Browser tests used synthetic data and real Django loopback HTTP. Layout tests used Playwright emulation.

| Check | Result |
| --- | --- |
| Django on PostgreSQL 17.12, UTF-8 | 153 passed, no skips. Included both previously skipped Live Q&A cases, concurrent authorized scanner writes with unauthorized access denied, and simultaneous, bidirectional messaging. |
| SQLite | 149 passed, four skipped. The skipped tests require PostgreSQL row locks and all four passed on PostgreSQL. |
| Django checks and asset build | System checks, migration drift, development collection and production-like static collection passed. |
| Production-like security | HTTPS redirect, secure cookie settings, CSP, HSTS, private no-store, and generic 404 and 500 behavior verified locally. Remaining deployment checks are HSTS subdomains and preload. |
| Independent application surfaces | Public home, public application and privacy pages, Live Q&A management, and the separate Django Admin passed browser smoke checks. The full Django suite covers the separate Live Q&A behavior. |
| QR | Real Django endpoint with mocked camera decoder. Success awaited the server, duplicate produced an already-checked-in result, invalid and interrupted scans gave feedback, and route exit disposed the scanner. Django tests covered inactive accounts, UUID-only requests, object scope, and CSRF. |
| Accessibility | axe-core 4.14.1 reported zero WCAG A/AA rule violations in the sampled member dashboard, profile, settings, admin roster, and analytics content. Keyboard tests covered modal focus and Escape restoration, French labels and headings, reduced motion, and narrow reflow. Human screen-reader and zoom checks remain. |

| Engine | Routes and layout | Forms, language, motion, touch | PWA and network |
| --- | --- | --- | --- |
| Chromium 158 | 16 member and 41 admin workspace routes per viewport, at 320, 375, 390, 412, 667 landscape, 768, 834, 1,024, 1,280, and 1,440 px. No overflow, unexpected document requests, or shell replacement. | Passed. Used iPhone and Android device profiles with simulated keyboard and safe-area values. | Real worker, icons, legacy cache removal, generic offline response and reconnect passed. A clean persistent profile reported no installability errors. |
| Firefox 159 | Same 57 role-route checks at 390 and 1,280 px. | Passed in desktop-based viewport and touch emulation. Normal navigation and translations worked with the available motion APIs. | Real worker passed. A loopback TCP reset exercised offline and reconnect after Firefox's offline emulation intercepted the reload before the worker. |
| Playwright WebKit 27.2 | Same 57 role-route checks at 390 and 1,280 px. | Passed in Windows Playwright WebKit. | Real worker passed offline and retry. The server answered a conditional synchronization request with a zero-body `304`. WebKit surfaced that request as `200` to Playwright. |

The route suite includes the attendance-gated event feedback route missing from the prior 15/40 sweep. Login, logout, deep links, Back and Forward, search and pagination, uploads, download permissions, validation, multi-tab sign-out, interrupted requests, and background/online changes are also exercised by the focused browser and Django suites. Simulated latency used a 500 ms request delay. The browser tests do not establish touch-screen, camera, standalone home-screen, or Safari behavior on physical hardware.

The long-name sweep exposed a conversation heading that extended past the workspace at 768 px. Workspace headings now wrap at long words without changing layout or copy for ordinary names.

The manifest uses the existing Orionex icons, root scope, `/home/`, standalone display, and theme colors. Browser tests loaded the icon files at their declared dimensions and checked the Apple touch icon request. The v4 service worker removed seeded v2 and v3 caches. The protected pass and workspace HTML were absent from Cache Storage after online use.

## Performance baseline

Chromium on Windows, real loopback HTTP, development Django with synthetic SQLite. Median and nearest-rank p95 are in milliseconds. p95 is shown for 24 observations.

| Measurement | Samples | Median | p95 |
| --- | ---: | ---: | ---: |
| Initial login document | 7 | 141 | |
| Sign-in to workspace | 7 | 1,749 | |
| Overview to Profile | 24 | 135 | 213 |
| Profile to Activities | 24 | 121.5 | 185 |
| Settings save | 7 | 354 | |
| JavaScript for Profile navigation | 24 | 20.5 | 29 |

The repeated profile/dashboard session ran 150 route changes with zero additional document requests and stable post-GC counters of four documents, 1,430 nodes, and 122 listeners. This was an accelerated 22-second exercise. It does not establish multi-hour mobile memory or timer behavior.

A separate 90-second quiet-conversation test issued 11 conversation and three summary polls. At most one background request was in flight. Conversation polls increased from about 4.1–4.4 seconds to 8.7–9.9 seconds, the draft remained available, and polling stopped after logout.

Separate instrumented Django Test Client runs on local SQLite measured a 15,756-byte login page, 34,375-byte authenticated dashboard and 2,861-byte Profile fragment. The login POST median was 2.14 s, including roughly 2.06 s of password verification. Profile used nine queries, Settings save seven, summary four, empty conversation five, and a populated or conditional conversation six. Profile was 35.7 ms, summary 16.3 ms, populated conversation 29.4 ms, and conditional conversation 22.6 ms. These are instrumented request timings and should not be subtracted from browser timings collected separately. Password hashing was unchanged.

### Synchronization workload

Isolated local SQLite, one concurrent Django request per fixture account for each measured burst. Cells show median/p95 milliseconds. The mixed burst selected two summaries, one quiet thread, one active thread, and one notification list per five users.

| Concurrent requests | Badges | Quiet thread | Active thread | Mixed |
| --- | ---: | ---: | ---: | ---: |
| 10 | 101 / 124 | 122 / 137 | 310 / 314 | 114 / 130 |
| 50 | 624 / 694 | 581 / 666 | 678 / 812 | 585 / 765 |
| 100 | 1,112 / 1,460 | 1,368 / 1,637 | 1,421 / 1,760 | 1,119 / 1,338 |
| 150 | 1,703 / 2,109 | 2,032 / 2,361 | 1,953 / 2,662 | 1,782 / 2,418 |

At 150 concurrent requests, badge, quiet, active, and mixed bursts used 600, 900, 900 and 720 queries. Response body totals were 17,448, 0, 43,098 and 38,582 bytes. All quiet requests returned `304`. The mixed burst returned 30 conditional responses. These are synchronized bursts and include local scheduling and SQLite contention.

At 150 concurrently visible tabs, the nominal steady-state estimates are 6 requests/s and 24 SQL/s for badges, 22.7 and 124 with all tabs in quiet threads, and 39.3 and 224 with all tabs in active threads. A sample mix of 60% badges-only, 20% quiet, 10% active and 10% notification lists estimates 13.4 requests/s and about 67 SQL/s before other activity. Browser jitter, slow-network cadence, inactive tabs, retries and actions alter the observed workload. Use a protected preview to measure function latency, database connections and ingress controls before changing the scheduler.

## Security and remaining decisions

The release review covered authorization, object access, CSRF, escaping and fragment checks, redirect policy, secure sessions, conditional reads, private uploads/downloads, cache and storage boundaries. History still contains previously tracked member records and the historical shared import-password issue. The current index contained no databases, member spreadsheet, archive, or matches for the checked literal credential patterns. This was a bounded scan of tracked source, separate from historical database and credential remediation. The new `.vercelignore` keeps local data, private media, QA artifacts and stale static output out of CLI uploads. Review [security history and controls](SECURITY_AUDIT.md) and complete the [privacy checklist](PRIVACY_OPERATIONS.md#release-privacy-checklist).

`pip check` passed. The PyPI API listed no advisories for the 29 installed application and transitive packages reviewed. The deployed Linux inventory and scanner CDN availability remain preview checks.

| Priority | Open decision and impact | Owner | Gate |
| --- | --- | --- | --- |
| Critical | Authorize protected preview and confirm access, isolated synthetic database, Blob store and mail sink. A shared environment could use private data or reach real recipients. | Vercel operator | Before creating preview |
| Critical | Resolve historical data/credential exposure, required rotations, retention and CNDP/transfer determinations. | Data controller, counsel and infrastructure owner | Before public production |
| High | Run the physical-device checklist, including Safari, Android Chrome, installed PWA, real camera and assistive technology. | QA and event operations | Before production |
| High | Verify the actual Vercel build and runtime, database collation and TLS, headers, private storage, egress mail, production-like capacity and the backup/rollback rehearsal. | Hosting, database and release operator | Before production |
| Medium | Decide HSTS subdomains and preload after confirming HTTPS coverage. Confirm ingress redaction, enforcement and sync capacity. | Domain and hosting operator | Review before production. Existing HSTS remains. |
| Medium | Rehearse QR handling at a real venue. A copied long-lived UUID can be shown to an authorized scanner. Duplicates are constrained per event. | Event operations | Physical pilot before production |
| Low | Collect longer memory and responsiveness samples from real device sessions. | QA | Follow-up after the required physical checks |
| Optional | Consider event-scoped, short-lived offline display only if operationally necessary. Offline validation would separately need trusted scanners, expiry, replay controls and reconciliation. | Product and security owners | Requires explicit approval |

The local results support a **controlled preview** once its isolation and access controls are approved. Production remains gated on the checks above.

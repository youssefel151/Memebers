# ORIONEX localhost redesign

## Audit and design decisions

The project uses Django templates, native JavaScript, shared CSS and a PWA service worker. The previous homepage already had a branded constellation, but it occupied a small corner of the hero. Several public sections relied on the same plain heading and card grid. Workspace cards shared the same scroll entrances as marketing content. The dashboard led with profile access, and the workspace drawer could move offscreen while remaining available to keyboard focus.

The homepage builds on the original mark, starfield, amethyst and glacier colors. The first actions are applying and browsing open events. The public nav also exposes the full events list and makes the existing gallery discoverable. On the dashboard, active tasks take priority for members with project access, with events as the next option for eligible members. The workspace uses stable figures and groups work, events, community and management links. These priorities were inferred from the available routes and recurring actions. Usage analytics were unavailable.

The project progress bar reads completed tasks from the project’s existing task list. It works with server-rendered data and uses a native progress element. The existing Django authorization checks, form validation, privacy policy, and service worker integration still govern those flows. The localhost preview database contains demo records.

## Implementation checklist

| # | Principle | Implementation |
|---|---|---|
| 1 | Squash & Stretch | Short press compression on page actions and header controls. |
| 2 | Anticipation Wind-up | Navigation disclosures start with a small upward offset and compression before they settle. |
| 3 | Staging the Focus | Primary and secondary homepage actions, public page headings, prioritized member shortcuts, and an at-a-glance next event. |
| 4 | Pose to Pose | Defined start, settle and end states for disclosures, the home hero, and the decorative orbit. |
| 5 | Follow Through | Overshoot on disclosures and the QR dialog, with short staggered reveals for public cards. |
| 6 | Slow In & Slow Out | Shared easing and duration tokens. A spring-like CSS curve is used for disclosures and feedback. |
| 7 | Moving in Arcs | The decorative satellite moves along a short circular path on the landing hero. |
| 8 | Secondary Action | Small directional cues on event cards and pointer-driven parallax on the decorative constellation. |
| 9 | Snappy Timing | 150 ms feedback, 280 ms component transitions, 500 ms section reveals, and a bounded 1.1-second decorative entrance. |
| 10 | Exaggerated Feedback | Status-specific toast symbols with persistent dismissal, accessible submission notices, and task progress. |
| 11 | Solid Drawing in 3D | Layered curves, shallow perspective, and controlled depth in the public hero. |
| 12 | Overall Appeal | Unified public headings, branded hero and stats, consistent cards and forms, and matching workspace surfaces. |
| 13 | Fitts’s Law | Frequent actions appear in the hero, dashboard welcome, and existing mobile workspace navigation. |
| 14 | Bigger Hit Areas | 44 px minimum sizing for key page actions, workspace links, mobile header controls, and dismiss buttons. |
| 15 | Hick’s Law | Public browsing groups related pages under Explore. The dashboard prioritizes a small set of current actions. |
| 16 | Miller’s Law | Dashboard sections group upcoming work, activity, community updates, and management. Public topics are grouped by theme. |
| 17 | Doherty Threshold | Immediate press and submit feedback, with the existing navigation skeleton shown after 300 ms. Server responses remain authoritative. |
| 18 | Postel’s Law | Sign-in retains the entered identifier after errors. Existing bound forms, whitespace handling, and strict server validation continue to apply. |
| 19 | Jakob’s Law | Native disclosures, keyboard Escape and focus return, conventional page navigation, and native progress and dialog semantics. |
| 20 | Frequency of Use | Member tasks and events, public applications and events, and management shortcuts are surfaced according to their existing workflows and permissions. |

## Source files

- Added `core/static/core/experience.css` and `core/static/core/experience.js`.
- Updated `core/static/core/admin-responsive.css`, `core/static/core/language.js`, `core/static/core/polish.css`, and `core/static/core/polish.js`.
- Updated `core/templates/core/about.html`, `activities.html`, `apply.html`, `base.html`, `gallery.html`, `home.html`, `landing.html`, `login.html`, `partners.html`, `privacy_request.html`, `project_detail.html`, `public_projects.html`, `register.html`, and `team_public.html` in the same directory.
- Updated `templates/admin/base_site.html` and `core/views.py`.

## Screenshots and measurements

| Screen | Before | After |
|---|---|---|
| Public desktop | [Before](before-public-desktop.png) | [After](after-public-desktop.png) |
| Public mobile | [Before](before-public-mobile.png) | [After](after-public-mobile.png) |
| Workspace desktop | [Before](before-workspace-desktop.png) | [After](after-workspace-desktop.png) |
| Workspace mobile | [Before](before-workspace-mobile.png) | [After](after-workspace-mobile.png) |

Chrome ran locally against the same demo records for both versions, with browser caching and the service worker bypassed and external fonts blocked. The [baseline](before-browser.json) and [redesign](after-browser.json) logs record Largest Contentful Paint, Cumulative Layout Shift, and the checks performed. The measurements represent local rendering and are sensitive to machine load. Field INP, production Core Web Vitals, full screen-reader coverage, and WCAG 2.2 AA conformance remain unverified.

| Screen | Baseline LCP | Redesign LCP | CLS before and after |
|---|---:|---:|---:|
| Public desktop | 376 ms | 556 ms | 0 |
| Public mobile | 120 ms | 112 ms | 0 |
| Workspace desktop | 356 ms | 160 ms | 0 |
| Workspace mobile | 120 ms | 128 ms | 0 |

All 28 Chrome checks passed. They covered sampled layouts from 320 px through desktop, the French light-mode homepage, keyboard focus, Escape and focus return for navigation, the member QR dialog, accurate project progress, and reduced-motion behavior.

All 74 Django tests passed after collecting static assets into a temporary directory. Django reported no system-check issues. JavaScript syntax checks and `git diff --check` also passed.

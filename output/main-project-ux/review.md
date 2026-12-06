# Orionex main project UX review

The implementation runs in the original Django application on `main`. The audit covered public routes, the member workspace, the management home, shared templates, styles, scripts, navigation, and Django forms. The existing brand, responsive layouts, native form submissions, and capability checks provided the starting point.

The homepage previously presented sign-in beside events and introduced joining farther down. Joining now has the main public call to action, events have their own secondary action, and the header still offers direct member sign-in. On the workspace homepage, assigned work takes priority when it exists, with events, projects, or messages available according to permissions. Staff get direct shortcuts for creating events, checking in attendees, adding members, and posting announcements. These priorities come from the existing workflows. Usage analytics were unavailable.

The project progress bar counts saved tasks with the existing Done status. The project page displays status controls for people who can use them, and the server continues checking every update. Public motion is concentrated on the hero and content groups. Workspace figures remain stable while members scan the page.

## 20 principles

| # | Principle | Implementation and location |
|---|---|---|
| 1 | Squash & Stretch | Buttons, event cards, and dashboard shortcuts compress briefly on press. |
| 2 | Anticipation Wind-up | The public menu starts slightly compressed and raised before settling into position. |
| 3 | Staging the Focus | The homepage leads with joining and events. The dashboard and management home elevate immediate actions. Public collection headings separate introductions from results. |
| 4 | Pose to Pose | The hero title, constellation, curved satellite, and menu use defined opening and resting poses. |
| 5 | Follow Through | Menus settle through a small intermediate pose. The first visible cards in public collections enter with a short stagger. |
| 6 | Slow In & Slow Out | Shared easing curves govern press feedback, menu and drawer transitions, and the orbit entrance. |
| 7 | Moving in Arcs | The decorative landing-page satellite travels along the constellation arc. |
| 8 | Secondary Action | Event arrows react on hover and the landing constellation responds gently to mouse movement. |
| 9 | Snappy Timing | The main tokens are 150 ms for micro-interactions, 280 ms for components, 480 ms for section reveals, and 620 ms for hero text. Decorative art completes within 1.05 seconds. |
| 10 | Exaggerated Feedback | Server messages use severity-specific color and symbols. Form errors receive focus and saved status changes report success and updated task progress. |
| 11 | Solid Drawing in 3D | The public hero uses layered brand lighting, shallow perspective, and restrained mouse-driven parallax. |
| 12 | Overall Appeal | Shared type hierarchy, page introductions, spacing, colors, focus styling, and motion tie the public pages and member workspace together. |
| 13 | Fitts’s Law | Primary public, member, and staff actions are grouped in prominent locations. Task links open the relevant task in the project. |
| 14 | Bigger Hit Areas | Key navigation, form actions, dashboard links, toast dismissal, and public header controls use 44 CSS pixels or more where applicable. |
| 15 | Hick’s Law | Explore groups public discovery links. The dashboard picks one primary workflow and management separates common actions from review tools. |
| 16 | Miller’s Law | The dashboard groups work, events, and community. Project detail groups progress, team, and tasks. Notifications display an explicit unread badge. |
| 17 | Doherty Threshold | A POST shows immediate busy feedback. Eligible navigations show the skeleton after 300 ms. Saved results come from Django. |
| 18 | Postel’s Law | Sign-in accepts surrounding whitespace through the existing Django field and preserves the entered identifier after an error. Application fields remain bound after validation errors. |
| 19 | Jakob’s Law | Native disclosures support Enter and Escape. Menus restore focus, the QR uses a native dialog, and project progress uses the native progress element. |
| 20 | Frequency of Use | Public joining and events, member tasks and events, and permission-based staff actions are easier to reach. Priorities were inferred from the available workflows. |

## Changed files

- Shared styles and scripts in `core/static/core/polish.css`, `polish.js`, and `language.js`.
- Public and shared templates in `core/templates/core/base.html`, `landing.html`, `about.html`, `activities.html`, `team_public.html`, `public_projects.html`, `partners.html`, `gallery.html`, `apply.html`, and `login.html`.
- Workspace templates in `core/templates/core/home.html`, `manage.html`, `project_detail.html`, `tasks.html`, and `notifications.html`.
- Project progress and confirmation in `core/views.py` and regression tests in `core/tests.py`.
- Screenshots and browser measurements in this report directory.

## Before and after

| View | Before | After |
|---|---|---|
| Public desktop | [Before](before-public-desktop.png) | [After](after-public-desktop.png) |
| Public mobile | [Before](before-public-mobile.png) | [After](after-public-mobile.png) |
| Workspace desktop | [Before](before-workspace-desktop.png) | [After](after-workspace-desktop.png) |
| Workspace mobile | [Before](before-workspace-mobile.png) | [After](after-workspace-mobile.png) |

The baseline uses the previous committed state of `main`. Both local previews use the same synthetic records and Chrome emulation. The browser bypassed asset caching and the service worker and blocked external font requests.

## Accessibility and interaction checks

All 30 Chrome checks passed. They covered public and member menu focus, keyboard opening and dismissal, 44 px public menu sizing, reduced motion, French and dark-mode rendering at 320 px, task progress, notifications, sign-in recovery, and the member QR dialog. Checked layouts fit at 320 px through desktop. The baseline logged a view-transition exception during login. The updated build had no uncaught exceptions in these checks. Full WCAG 2.2 AA conformance, physical devices, and screen-reader behavior remain unverified.

## Application tests

All 76 Django tests passed, including the new regression checks for recovering from failed sign-in and for project progress and assignment controls. Django reported no system-check issues. JavaScript syntax checks and `git diff --check` passed.

## Local performance measurements

| View | LCP before | LCP after | CLS before and after |
|---|---:|---:|---:|
| Public desktop | 984 ms | 312 ms | 0 |
| Public mobile | 192 ms | 172 ms | 0 |
| Workspace desktop | 256 ms | 156 ms | 0 |
| Workspace mobile | 240 ms | 156 ms | 0 |

These samples describe the local run. Production Core Web Vitals and field INP remain unmeasured. The [browser results](browser-results.json) contain the underlying values and individual checks.

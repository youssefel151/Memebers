# ORIONEX public functionality test report

Suite derived from [FUNCTIONALITY_INVENTORY.md](FUNCTIONALITY_INVENTORY.md). Playwright executed locally against fresh, seeded in-memory SQLite databases. The public suite uses synthetic records, email, and media, and a simulated external font response.

## Browser results

48 public scenarios across Chromium, Firefox and WebKit. **123 passed, 21 failed, 0 blocked and 0 untested browser cases.** Fixture-specific runs replace the corresponding conditional skips. When a targeted verification run exists, its results replace that browser and scenario's initial result. External prerequisites and untested subcases are listed below.

[public HTML report](.e2e/public-report/index.html) · [public-empty HTML report](.e2e/public-empty-report/index.html) · [public-single HTML report](.e2e/public-single-report/index.html) · [public-maintenance HTML report](.e2e/public-maintenance-report/index.html) · [public-verification HTML report](.e2e/public-verification-report/index.html) · [public-followup HTML report](.e2e/public-followup-report/index.html) · [public-form-confirmation HTML report](.e2e/public-form-confirmation-report/index.html) · [public-webkit-guest HTML report](.e2e/public-webkit-guest-report/index.html) · [public-gallery HTML report](.e2e/public-gallery-report/index.html) · [public-audit HTML report](.e2e/public-audit-report/index.html) · [public-gallery-load HTML report](.e2e/public-gallery-load-report/index.html) · [public-media-confirmation HTML report](.e2e/public-media-confirmation-report/index.html)

| ID | Functionality | Chromium | Firefox | WebKit |
| --- | --- | --- | --- | --- |
| PUB-01 | Landing shows the next three open events and all primary links work | Passed | Passed | Passed |
| PUB-02 | About and showcase CTAs work and private projects stay hidden | Passed | Passed | Passed |
| PUB-03 | Team shows only opted-in active public members and responsibilities | Passed | Passed | Passed |
| PUB-04 | Activities pagination, event dates and links work | Passed | Passed | Passed |
| PUB-05 | Public event detail switches actions for open, closed, past and full events | Passed | Passed | Passed |
| PUB-06 | Partners honor visibility and logo permissions and open the outbound link | Passed | Passed | Passed |
| PUB-07 | Gallery filters publication and exposes a contact link and playable media | Passed | Passed | Passed |
| PUB-08 | Native gallery video plays, pauses and can seek | Passed | Passed | Passed |
| PUB-09 | Guest invites and PNGs enforce token status and no-store | Passed | Passed | Passed |
| PUB-10 | Legal pages render versions, retention and configured contact links | Passed | Passed | Passed |
| PUB-11 | Unknown page shows the custom 404 and homepage recovery works | Passed | Passed | Passed |
| PUB-12 | Custom 404 Go back returns to browser history under CSP | Failed ([screenshot](.e2e/public-results/public-pages-PUB-12-Custom-00bcd-o-browser-history-under-CSP-chromium/test-failed-1.png)) | Failed ([screenshot](.e2e/public-results/public-pages-PUB-12-Custom-00bcd-o-browser-history-under-CSP-firefox/test-failed-1.png)) | Failed ([screenshot](.e2e/public-results/public-pages-PUB-12-Custom-00bcd-o-browser-history-under-CSP-webkit/test-failed-1.png)) |
| PUB-13 | Signing in from the event RSVP link returns to that event | Failed ([screenshot](.e2e/public-results/public-pages-PUB-13-Signin-36a3d--link-returns-to-that-event-chromium/test-failed-1.png)) | Failed ([screenshot](.e2e/public-results/public-pages-PUB-13-Signin-36a3d--link-returns-to-that-event-firefox/test-failed-1.png)) | Failed ([screenshot](.e2e/public-results/public-pages-PUB-13-Signin-36a3d--link-returns-to-that-event-webkit/test-failed-1.png)) |
| PUB-14 | Guest picker filters choices, supports keyboard use and preselects deep links | Passed | Passed | Passed |
| PUB-15 | Guest registration saves consent and normalized details and suppresses duplicates | Passed | Passed | Passed |
| PUB-16 | Guest registration validates required fields, email and both agreements | Passed | Passed | Passed |
| PUB-17 | Guest registration rejects full, closed, past and malformed events and ignores honeypot | Passed | Passed | Passed |
| PUB-18 | Application agreement links, submit, one-time receipt and repeat application work | Passed | Passed | Passed |
| PUB-19 | Application validates required fields, malformed/long email and missing consent | Passed | Passed | Passed |
| PUB-20 | Privacy request validates and stores each kind without accepting a forged status | Passed | Passed | Passed |
| PUB-21 | Public POSTs require CSRF and application and privacy throttles return Retry-After | Failed ([screenshot](.e2e/public-results/public-forms-PUB-21-Public-7d296-hrottles-return-Retry-After-chromium/test-failed-1.png)) | Failed ([screenshot](.e2e/public-results/public-forms-PUB-21-Public-7d296-hrottles-return-Retry-After-firefox/test-failed-1.png)) | Failed ([screenshot](.e2e/public-results/public-forms-PUB-21-Public-7d296-hrottles-return-Retry-After-webkit/test-failed-1.png)) |
| PUB-22 | Login toggles password visibility, keeps invalid identifier and links to reset | Failed ([screenshot](.e2e/public-results/public-forms-PUB-22-Login--1c796-entifier-and-links-to-reset-chromium/test-failed-1.png)) | Failed ([screenshot](.e2e/public-results/public-forms-PUB-22-Login--1c796-entifier-and-links-to-reset-firefox/test-failed-1.png)) | Failed ([screenshot](.e2e/public-results/public-forms-PUB-22-Login--1c796-entifier-and-links-to-reset-webkit/test-failed-1.png)) |
| PUB-23 | Login ignores an external next and redirects signed-in visitors to the workspace | Passed | Passed | Passed |
| PUB-24 | Disabled login shows feedback after the correct password only | Passed | Passed | Passed |
| PUB-25 | Reset email is private, localized, multipart and supports password replacement and one-time use | Passed | Passed | Passed |
| PUB-26 | Reset validates malformed email and rejects invalid tokens | Failed ([screenshot](.e2e/public-followup-results/public-forms-PUB-26-Reset--eab5a--and-rejects-invalid-tokens-chromium/test-failed-1.png)) | Failed ([screenshot](.e2e/public-followup-results/public-forms-PUB-26-Reset--eab5a--and-rejects-invalid-tokens-firefox/test-failed-1.png)) | Failed ([screenshot](.e2e/public-followup-results/public-forms-PUB-26-Reset--eab5a--and-rejects-invalid-tokens-webkit/test-failed-1.png)) |
| PUB-27 | French reset email and disabled-email silence use the synthetic outbox | Passed | Passed | Passed |
| PUB-28 | Desktop Explore, header, footer, brand and keyboard skip links work | Passed | Passed | Failed ([screenshot](.e2e/public-followup-results/public-interactions-PUB-28-52743-nd-keyboard-skip-links-work-webkit/test-failed-1.png)) |
| PUB-29 | Mobile navigation opens, closes, restores focus and follows every menu link | Passed | Passed | Passed |
| PUB-30 | English/French toggle and footer picker translate and persist across navigation | Failed ([screenshot](.e2e/public-results/public-interactions-PUB-30-80f4e-d-persist-across-navigation-chromium/test-failed-1.png)) | Failed ([screenshot](.e2e/public-results/public-interactions-PUB-30-80f4e-d-persist-across-navigation-firefox/test-failed-1.png)) | Failed ([screenshot](.e2e/public-results/public-interactions-PUB-30-80f4e-d-persist-across-navigation-webkit/test-failed-1.png)) |
| PUB-31 | Theme respects device default and the device notice can be followed and dismissed | Passed | Passed | Passed |
| PUB-32 | Hero parallax and stagger animate once and respect reduced motion | Passed | Passed | Passed |
| PUB-33 | First-party public links, fragments, JavaScript and network are healthy | Passed | Passed | Passed |
| PUB-34 | Manifest, favicon, local icons and worker headers resolve correctly | Passed | Passed | Passed |
| PUB-35 | Offline page localizes and Try again reloads | Passed | Passed | Passed |
| PUB-36 | Worker serves the offline fallback and recovers after reconnecting | Passed | Failed ([screenshot](.e2e/public-results/public-interactions-PUB-36-c0a86-recovers-after-reconnecting-firefox/test-failed-1.png)) | Passed |
| PUB-37 | Anonymous entry points enforce login and private data boundaries | Passed | Passed | Passed |
| PUB-38 | Gallery handles a failed media request without breaking the rest of the page | Passed | Passed | Passed |
| PUB-39 | Landing, activities and guest registration show empty states with no events | Passed | Passed | Passed |
| PUB-40 | Maintenance replaces the public site and submissions and serves a clearing worker | Passed | Passed | Passed |
| PUB-41 | Expired reset token is rejected before the password form is shown | Passed | Passed | Passed |
| PUB-42 | Public admin sign-in and safe Admin next respect account permissions | Passed | Passed | Passed |
| PUB-43 | French validation text appears after a rejected submission and survives a page reload | Passed | Passed | Passed |
| PUB-44 | Guest form agreement links and server-side missing name work | Passed | Passed | Passed |
| PUB-45 | Privacy request field limits reject oversized details and malformed email | Passed | Passed | Passed |
| PUB-46 | A single open event is selected automatically and empty public lists have placeholders | Passed | Passed | Passed |
| PUB-47 | Submission feedback appears and a second submit is blocked while pending | Passed | Passed | Passed |
| PUB-48 | Gallery reaches the browser load event with published media | Passed | Passed | Failed ([screenshot](.e2e/public-media-confirmation-results/public-pages-PUB-48-Galler-b58fd--event-with-published-media-webkit/attachments/screenshot-2c54957c784731263ccd609d04f3e74e42718e2d.png)) |

## Confirmed findings

- **PUB-12** The custom 404 page’s Go back link uses a JavaScript URL. With the site CSP active, clicking it leaves the visitor on the 404 page.
- **PUB-13** Sign in to RSVP carries the event in its next parameter, but a successful sign-in opens the workspace. The event route is discarded by the existing login redirect rules.
- **PUB-21** The application endpoint returned HTTP 200 on the eleventh same-client POST. The configured throttle covers an apply_to_join scope, while the route name is apply. The privacy-form control check uses the same harness.
- **PUB-22** The password field changes visibility, but the toggle can keep announcing Show password while the visible button says Hide.
- **PUB-26** The reset request rejects an invalid email on the server, then renders the form without a visible validation message.
- **PUB-28** The first Tab key did not focus the skip link in this WebKit configuration. Chromium and Firefox completed the desktop navigation scenario. The mobile navigation check is separate.
- **PUB-30** Language switching changes the displayed content, but the quick switch can retain its English Switch the site to French accessible name after switching to French.
- **PUB-36** In the failing browser run, offline navigation reached the browser’s own network error before Orionex displayed its cached fallback. The report describes the Playwright environment.
- **PUB-48** WebKit renders the gallery and plays the synthetic video, but its browser load event did not arrive within 15 seconds in the published-media test. Chromium and Firefox completed it.

## Failure screenshots and traces

### PUB-12 · chromium

[Screenshot](.e2e/public-results/public-pages-PUB-12-Custom-00bcd-o-browser-history-under-CSP-chromium/test-failed-1.png) · [Trace](.e2e/public-results/public-pages-PUB-12-Custom-00bcd-o-browser-history-under-CSP-chromium/trace.zip)

<details>
<summary>Playwright assertion</summary>

```text
Error: expect(page).toHaveURL(expected) failed

Expected: "http://127.0.0.1:8775/about/"
Received: "http://127.0.0.1:8775/missing-public-page/"
Timeout:  5000ms

Call log:
  - Expect "toHaveURL" with timeout 5000ms
    13 × locator resolved to <html lang="en">…</html>
       - unexpected value "http://127.0.0.1:8775/missing-public-page/"


   at ..\public-support.cjs:32

  30 |   const finalURL = new URL(destination, page.url()).href;
  31 |   await link.click();
> 32 |   await expect(page).toHaveURL(finalURL);
     |                      ^
  33 | }
  34 |
  35 | async function login(page, credentials = member) {
    at follow (C:\Users\PC\Desktop\members_app\Memebers\e2e\public-support.cjs:32:22)
    at C:\Users\PC\Desktop\members_app\Memebers\e2e\specs\public-pages.spec.cjs:175:3
```

</details>

### PUB-12 · firefox

[Screenshot](.e2e/public-results/public-pages-PUB-12-Custom-00bcd-o-browser-history-under-CSP-firefox/test-failed-1.png) · [Trace](.e2e/public-results/public-pages-PUB-12-Custom-00bcd-o-browser-history-under-CSP-firefox/trace.zip)

<details>
<summary>Playwright assertion</summary>

```text
Error: expect(page).toHaveURL(expected) failed

Expected: "http://127.0.0.1:8775/about/"
Received: "http://127.0.0.1:8775/missing-public-page/"
Timeout:  5000ms

Call log:
  - Expect "toHaveURL" with timeout 5000ms
    12 × locator resolved to <html lang="en">…</html>
       - unexpected value "http://127.0.0.1:8775/missing-public-page/"


   at ..\public-support.cjs:32

  30 |   const finalURL = new URL(destination, page.url()).href;
  31 |   await link.click();
> 32 |   await expect(page).toHaveURL(finalURL);
     |                      ^
  33 | }
  34 |
  35 | async function login(page, credentials = member) {
    at follow (C:\Users\PC\Desktop\members_app\Memebers\e2e\public-support.cjs:32:22)
    at C:\Users\PC\Desktop\members_app\Memebers\e2e\specs\public-pages.spec.cjs:175:3
```

</details>

### PUB-12 · webkit

[Screenshot](.e2e/public-results/public-pages-PUB-12-Custom-00bcd-o-browser-history-under-CSP-webkit/test-failed-1.png) · [Trace](.e2e/public-results/public-pages-PUB-12-Custom-00bcd-o-browser-history-under-CSP-webkit/trace.zip)

<details>
<summary>Playwright assertion</summary>

```text
Error: expect(page).toHaveURL(expected) failed

Expected: "http://127.0.0.1:8775/about/"
Received: "http://127.0.0.1:8775/missing-public-page/"
Timeout:  5000ms

Call log:
  - Expect "toHaveURL" with timeout 5000ms
    13 × locator resolved to <html lang="en">…</html>
       - unexpected value "http://127.0.0.1:8775/missing-public-page/"


   at ..\public-support.cjs:32

  30 |   const finalURL = new URL(destination, page.url()).href;
  31 |   await link.click();
> 32 |   await expect(page).toHaveURL(finalURL);
     |                      ^
  33 | }
  34 |
  35 | async function login(page, credentials = member) {
    at follow (C:\Users\PC\Desktop\members_app\Memebers\e2e\public-support.cjs:32:22)
    at C:\Users\PC\Desktop\members_app\Memebers\e2e\specs\public-pages.spec.cjs:175:3
```

</details>

### PUB-13 · chromium

[Screenshot](.e2e/public-results/public-pages-PUB-13-Signin-36a3d--link-returns-to-that-event-chromium/test-failed-1.png) · [Trace](.e2e/public-results/public-pages-PUB-13-Signin-36a3d--link-returns-to-that-event-chromium/trace.zip)

<details>
<summary>Playwright assertion</summary>

```text
Error: expect(page).toHaveURL(expected) failed

Expected: "http://127.0.0.1:8775/events/1/"
Received: "http://127.0.0.1:8775/home/"
Timeout:  5000ms

Call log:
  - Expect "toHaveURL" with timeout 5000ms
    13 × locator resolved to <html lang="en">…</html>
       - unexpected value "http://127.0.0.1:8775/home/"


  182 |   await page.getByRole('link', { name: 'Sign in to RSVP' }).click();
  183 |   await login(page);
> 184 |   await expect(page).toHaveURL(new URL(path, page.url()).href);
      |                      ^
  185 | });
  186 |
    at C:\Users\PC\Desktop\members_app\Memebers\e2e\specs\public-pages.spec.cjs:184:22
```

</details>

### PUB-13 · firefox

[Screenshot](.e2e/public-results/public-pages-PUB-13-Signin-36a3d--link-returns-to-that-event-firefox/test-failed-1.png) · [Trace](.e2e/public-results/public-pages-PUB-13-Signin-36a3d--link-returns-to-that-event-firefox/trace.zip)

<details>
<summary>Playwright assertion</summary>

```text
Error: expect(page).toHaveURL(expected) failed

Expected: "http://127.0.0.1:8775/events/1/"
Received: "http://127.0.0.1:8775/home/"
Timeout:  5000ms

Call log:
  - Expect "toHaveURL" with timeout 5000ms
    10 × locator resolved to <html lang="en">…</html>
       - unexpected value "http://127.0.0.1:8775/home/"


  182 |   await page.getByRole('link', { name: 'Sign in to RSVP' }).click();
  183 |   await login(page);
> 184 |   await expect(page).toHaveURL(new URL(path, page.url()).href);
      |                      ^
  185 | });
  186 |
    at C:\Users\PC\Desktop\members_app\Memebers\e2e\specs\public-pages.spec.cjs:184:22
```

</details>

### PUB-13 · webkit

[Screenshot](.e2e/public-results/public-pages-PUB-13-Signin-36a3d--link-returns-to-that-event-webkit/test-failed-1.png) · [Trace](.e2e/public-results/public-pages-PUB-13-Signin-36a3d--link-returns-to-that-event-webkit/trace.zip)

<details>
<summary>Playwright assertion</summary>

```text
Error: expect(page).toHaveURL(expected) failed

Expected: "http://127.0.0.1:8775/events/1/"
Received: "http://127.0.0.1:8775/home/"
Timeout:  5000ms

Call log:
  - Expect "toHaveURL" with timeout 5000ms
    - waiting for navigation to finish...
    - navigated to "http://127.0.0.1:8775/home/"
    11 × locator resolved to <html lang="en">…</html>
       - unexpected value "http://127.0.0.1:8775/home/"


  182 |   await page.getByRole('link', { name: 'Sign in to RSVP' }).click();
  183 |   await login(page);
> 184 |   await expect(page).toHaveURL(new URL(path, page.url()).href);
      |                      ^
  185 | });
  186 |
  187 | test('PUB-48 Gallery reaches the browser load event with published media', async ({ page }) => {
    at C:\Users\PC\Desktop\members_app\Memebers\e2e\specs\public-pages.spec.cjs:184:22
```

</details>

### PUB-21 · chromium

[Screenshot](.e2e/public-results/public-forms-PUB-21-Public-7d296-hrottles-return-Retry-After-chromium/test-failed-1.png) · [Trace](.e2e/public-results/public-forms-PUB-21-Public-7d296-hrottles-return-Retry-After-chromium/trace.zip)

<details>
<summary>Playwright assertion</summary>

```text
Error: /apply/ should throttle the eleventh submission

expect(received).toBe(expected) // Object.is equality

Expected: 429
Received: 200

  219 |     }
  220 |     const limited = await page.request.post(path, { form });
> 221 |     expect.soft(limited.status(), `${path} should throttle the eleventh submission`).toBe(429);
      |                                                                                      ^
  222 |     if (limited.status() === 429) {
  223 |       expect(Number(limited.headers()['retry-after'])).toBeGreaterThan(0);
  224 |       expect(limited.headers()['cache-control']).toContain('no-store');
    at C:\Users\PC\Desktop\members_app\Memebers\e2e\specs\public-forms.spec.cjs:221:86
```

</details>

### PUB-21 · firefox

[Screenshot](.e2e/public-results/public-forms-PUB-21-Public-7d296-hrottles-return-Retry-After-firefox/test-failed-1.png) · [Trace](.e2e/public-results/public-forms-PUB-21-Public-7d296-hrottles-return-Retry-After-firefox/trace.zip)

<details>
<summary>Playwright assertion</summary>

```text
Error: /apply/ should throttle the eleventh submission

expect(received).toBe(expected) // Object.is equality

Expected: 429
Received: 200

  291 |   await submit(page, 'Save password');
  292 |   await expect(page.getByText(/passwords.*match/i)).toBeVisible();
> 293 |   await first.fill(replacement);
      |                                 ^
  294 |   await second.fill(replacement);
  295 |   await submit(page, 'Save password');
  296 |   await expect(page).toHaveURL(/\/password\/reset\/complete\/$/);
    at C:\Users\PC\Desktop\members_app\Memebers\e2e\specs\public-forms.spec.cjs:293:86
```

</details>

### PUB-21 · webkit

[Screenshot](.e2e/public-results/public-forms-PUB-21-Public-7d296-hrottles-return-Retry-After-webkit/test-failed-1.png) · [Trace](.e2e/public-results/public-forms-PUB-21-Public-7d296-hrottles-return-Retry-After-webkit/trace.zip)

<details>
<summary>Playwright assertion</summary>

```text
Error: /apply/ should throttle the eleventh submission

expect(received).toBe(expected) // Object.is equality

Expected: 429
Received: 200

  220 |       expect((await page.request.post(path, { form })).status(), path).toBe(200);
  221 |     }
> 222 |     const limited = await page.request.post(path, { form });
      |                                                             ^
  223 |     expect.soft(limited.status(), `${path} should throttle the eleventh submission`).toBe(429);
  224 |     if (limited.status() === 429) {
  225 |       expect(Number(limited.headers()['retry-after'])).toBeGreaterThan(0);
    at C:\Users\PC\Desktop\members_app\Memebers\e2e\specs\public-forms.spec.cjs:222:86
```

</details>

### PUB-22 · chromium

[Screenshot](.e2e/public-results/public-forms-PUB-22-Login--1c796-entifier-and-links-to-reset-chromium/test-failed-1.png) · [Trace](.e2e/public-results/public-forms-PUB-22-Login--1c796-entifier-and-links-to-reset-chromium/trace.zip)

<details>
<summary>Playwright assertion</summary>

```text
Error: expect(locator).toHaveAccessibleName(expected) failed

Locator:  locator('.password-toggle')
Expected: "Hide password"
Received: "Show password"
Timeout:  5000ms

Call log:
  - Expect "soft toHaveAccessibleName" locator('.password-toggle') with timeout 5000ms
  - waiting for locator('.password-toggle')
    13 × locator resolved to <button type="button" class="password-toggle" aria-label="Show password">Hide</button>
       - unexpected value "Show password"


  234 |   await submit(page, 'Show password');
  235 |   await expect(password).toHaveAttribute('type', 'text');
> 236 |   await expect.soft(toggle).toHaveAccessibleName('Hide password');
      |                             ^
  237 |   await toggle.click();
  238 |   await expect(password).toHaveAttribute('type', 'password');
  239 |   await page.getByLabel('Email', { exact: true }).fill('unknown@orionex.example.test');
    at C:\Users\PC\Desktop\members_app\Memebers\e2e\specs\public-forms.spec.cjs:236:29
```

</details>

### PUB-22 · firefox

[Screenshot](.e2e/public-results/public-forms-PUB-22-Login--1c796-entifier-and-links-to-reset-firefox/test-failed-1.png) · [Trace](.e2e/public-results/public-forms-PUB-22-Login--1c796-entifier-and-links-to-reset-firefox/trace.zip)

<details>
<summary>Playwright assertion</summary>

```text
Error: expect(locator).toHaveAccessibleName(expected) failed

Locator:  locator('.password-toggle')
Expected: "Hide password"
Received: "Show password"
Timeout:  5000ms

Call log:
  - Expect "soft toHaveAccessibleName" locator('.password-toggle') with timeout 5000ms
  - waiting for locator('.password-toggle')
    11 × locator resolved to <button type="button" class="password-toggle" aria-label="Show password">Hide</button>
       - unexpected value "Show password"


  309 |   await submit(page, 'Send reset link');
  310 |   await expect.soft(page.getByText('Enter a valid email address.')).toBeVisible();
> 311 |   await page.goto('/password/reset/bad-uid/invalid-token/');
      |                             ^
  312 |   await expect(page.getByText(/password link is invalid or expired/)).toBeVisible();
  313 |   await follow(page, page.getByRole('link', { name: 'Request new link' }), '/password/reset/');
  314 | });
    at C:\Users\PC\Desktop\members_app\Memebers\e2e\specs\public-forms.spec.cjs:311:29
```

</details>

### PUB-22 · webkit

[Screenshot](.e2e/public-results/public-forms-PUB-22-Login--1c796-entifier-and-links-to-reset-webkit/test-failed-1.png) · [Trace](.e2e/public-results/public-forms-PUB-22-Login--1c796-entifier-and-links-to-reset-webkit/trace.zip)

<details>
<summary>Playwright assertion</summary>

```text
Error: expect(locator).toHaveAccessibleName(expected) failed

Locator:  locator('.password-toggle')
Expected: "Hide password"
Received: "Show password"
Timeout:  5000ms

Call log:
  - Expect "soft toHaveAccessibleName" locator('.password-toggle') with timeout 5000ms
  - waiting for locator('.password-toggle')
    12 × locator resolved to <button type="button" class="password-toggle" aria-label="Show password">Hide</button>
       - unexpected value "Show password"


  236 |   await submit(page, 'Show password');
  237 |   await expect(password).toHaveAttribute('type', 'text');
> 238 |   await expect.soft(toggle).toHaveAccessibleName('Hide password');
      |                             ^
  239 |   await toggle.click();
  240 |   await expect(password).toHaveAttribute('type', 'password');
  241 |   await page.getByLabel('Email', { exact: true }).fill('unknown@orionex.example.test');
    at C:\Users\PC\Desktop\members_app\Memebers\e2e\specs\public-forms.spec.cjs:238:29
```

</details>

### PUB-26 · chromium

[Screenshot](.e2e/public-followup-results/public-forms-PUB-26-Reset--eab5a--and-rejects-invalid-tokens-chromium/test-failed-1.png) · [Trace](.e2e/public-followup-results/public-forms-PUB-26-Reset--eab5a--and-rejects-invalid-tokens-chromium/trace.zip)

<details>
<summary>Playwright assertion</summary>

```text
Error: expect(locator).toBeVisible() failed

Locator: getByText('Enter a valid email address.')
Expected: visible
Timeout: 5000ms
Error: element(s) not found

Call log:
  - Expect "soft toBeVisible" getByText('Enter a valid email address.') with timeout 5000ms
  - waiting for getByText('Enter a valid email address.')


  308 |   await allowInvalidSubmit(page);
  309 |   await submit(page, 'Send reset link');
> 310 |   await expect.soft(page.getByText('Enter a valid email address.')).toBeVisible();
      |                                                                     ^
  311 |   await page.goto('/password/reset/bad-uid/invalid-token/');
  312 |   await expect(page.getByText(/password link is invalid or expired/)).toBeVisible();
  313 |   await follow(page, page.getByRole('link', { name: 'Request new link' }), '/password/reset/');
    at C:\Users\PC\Desktop\members_app\Memebers\e2e\specs\public-forms.spec.cjs:310:69
```

</details>

### PUB-26 · firefox

[Screenshot](.e2e/public-followup-results/public-forms-PUB-26-Reset--eab5a--and-rejects-invalid-tokens-firefox/test-failed-1.png) · [Trace](.e2e/public-followup-results/public-forms-PUB-26-Reset--eab5a--and-rejects-invalid-tokens-firefox/trace.zip)

<details>
<summary>Playwright assertion</summary>

```text
Error: expect(locator).toBeVisible() failed

Locator: getByText('Enter a valid email address.')
Expected: visible
Timeout: 5000ms
Error: element(s) not found

Call log:
  - Expect "soft toBeVisible" getByText('Enter a valid email address.') with timeout 5000ms
  - waiting for getByText('Enter a valid email address.')


  308 |   await page.locator('[name=email]').fill('bad-email');
  309 |   await allowInvalidSubmit(page);
> 310 |   await submit(page, 'Send reset link');
      |                                         ^
  311 |   await expect.soft(page.getByText('Enter a valid email address.')).toBeVisible();
  312 |   await page.goto('/password/reset/bad-uid/invalid-token/');
  313 |   await expect(page.getByText(/password link is invalid or expired/)).toBeVisible();
    at C:\Users\PC\Desktop\members_app\Memebers\e2e\specs\public-forms.spec.cjs:310:69
```

</details>

### PUB-26 · webkit

[Screenshot](.e2e/public-followup-results/public-forms-PUB-26-Reset--eab5a--and-rejects-invalid-tokens-webkit/test-failed-1.png) · [Trace](.e2e/public-followup-results/public-forms-PUB-26-Reset--eab5a--and-rejects-invalid-tokens-webkit/trace.zip)

<details>
<summary>Playwright assertion</summary>

```text
Error: expect(locator).toBeVisible() failed

Locator: getByText('Enter a valid email address.')
Expected: visible
Timeout: 5000ms
Error: element(s) not found

Call log:
  - Expect "soft toBeVisible" getByText('Enter a valid email address.') with timeout 5000ms
  - waiting for getByText('Enter a valid email address.')
    - waiting for navigation to finish...
    - navigated to "http://127.0.0.1:8778/password/reset/"


  309 |   await allowInvalidSubmit(page);
  310 |   await submit(page, 'Send reset link');
> 311 |   await expect.soft(page.getByText('Enter a valid email address.')).toBeVisible();
      |                                                                     ^
  312 |   await page.goto('/password/reset/bad-uid/invalid-token/');
  313 |   await expect(page.getByText(/password link is invalid or expired/)).toBeVisible();
  314 |   await follow(page, page.getByRole('link', { name: 'Request new link' }), '/password/reset/');
    at C:\Users\PC\Desktop\members_app\Memebers\e2e\specs\public-forms.spec.cjs:311:69
```

</details>

### PUB-28 · webkit

[Screenshot](.e2e/public-followup-results/public-interactions-PUB-28-52743-nd-keyboard-skip-links-work-webkit/test-failed-1.png) · [Trace](.e2e/public-followup-results/public-interactions-PUB-28-52743-nd-keyboard-skip-links-work-webkit/trace.zip)

<details>
<summary>Playwright assertion</summary>

```text
Error: expect(locator).toBeFocused() failed

Locator:  getByRole('link', { name: 'Skip to main content' })
Expected: focused
Received: inactive
Timeout:  5000ms

Call log:
  - Expect "toBeFocused" getByRole('link', { name: 'Skip to main content' }) with timeout 5000ms
  - waiting for getByRole('link', { name: 'Skip to main content' })
    10 × locator resolved to <a class="skip-link" href="#main-content">Skip to main content</a>
       - unexpected value "inactive"


  16 |   await page.keyboard.press('Tab');
  17 |   const skip = page.getByRole('link', { name: 'Skip to main content' });
> 18 |   await expect(skip).toBeFocused();
     |                      ^
  19 |   await skip.press('Enter');
  20 |   await expect(page.locator('#main-content')).toBeFocused();
  21 |   await explore.focus();
    at C:\Users\PC\Desktop\members_app\Memebers\e2e\specs\public-interactions.spec.cjs:18:22
```

</details>

### PUB-30 · chromium

[Screenshot](.e2e/public-results/public-interactions-PUB-30-80f4e-d-persist-across-navigation-chromium/test-failed-1.png) · [Trace](.e2e/public-results/public-interactions-PUB-30-80f4e-d-persist-across-navigation-chromium/trace.zip)

<details>
<summary>Playwright assertion</summary>

```text
Error: expect(locator).toHaveAccessibleName(expected) failed

Locator:  locator('.language-quick-toggle')
Expected: "Passer le site en anglais"
Received: "Switch the site to French"
Timeout:  5000ms

Call log:
  - Expect "soft toHaveAccessibleName" locator('.language-quick-toggle') with timeout 5000ms
  - waiting for locator('.language-quick-toggle')
    14 × locator resolved to <button type="button" class="language-quick-toggle" title="Switch the site to French" aria-label="Switch the site to French">FR</button>
       - unexpected value "Switch the site to French"


  81 |   await page.locator('#site-language').selectOption('fr');
  82 |   const toggle = page.locator('.language-quick-toggle');
> 83 |   await expect.soft(toggle).toHaveAccessibleName('Passer le site en anglais');
     |                             ^
  84 |   await toggle.click();
  85 |   await expect(page.locator('html')).toHaveAttribute('lang', 'en');
  86 | });
    at C:\Users\PC\Desktop\members_app\Memebers\e2e\specs\public-interactions.spec.cjs:83:29
```

</details>

### PUB-30 · firefox

[Screenshot](.e2e/public-results/public-interactions-PUB-30-80f4e-d-persist-across-navigation-firefox/test-failed-1.png) · [Trace](.e2e/public-results/public-interactions-PUB-30-80f4e-d-persist-across-navigation-firefox/trace.zip)

<details>
<summary>Playwright assertion</summary>

```text
Error: expect(locator).toHaveAccessibleName(expected) failed

Locator:  locator('.language-quick-toggle')
Expected: "Passer le site en anglais"
Received: "Switch the site to French"
Timeout:  5000ms

Call log:
  - Expect "soft toHaveAccessibleName" locator('.language-quick-toggle') with timeout 5000ms
  - waiting for locator('.language-quick-toggle')
    9 × locator resolved to <button type="button" class="language-quick-toggle" title="Switch the site to French" aria-label="Switch the site to French">FR</button>
      - unexpected value "Switch the site to French"


  81 |   await page.locator('#site-language').selectOption('en');
  82 |   await expect(page.getByRole('heading', { name: 'Privacy and contact' })).toBeVisible();
> 83 |   await page.locator('#site-language').selectOption('fr');
     |                             ^
  84 |   const toggle = page.locator('.language-quick-toggle');
  85 |   await expect.soft(toggle).toHaveAccessibleName('Passer le site en anglais');
  86 |   await toggle.click();
    at C:\Users\PC\Desktop\members_app\Memebers\e2e\specs\public-interactions.spec.cjs:83:29
```

</details>

### PUB-30 · webkit

[Screenshot](.e2e/public-results/public-interactions-PUB-30-80f4e-d-persist-across-navigation-webkit/test-failed-1.png) · [Trace](.e2e/public-results/public-interactions-PUB-30-80f4e-d-persist-across-navigation-webkit/trace.zip)

<details>
<summary>Playwright assertion</summary>

```text
Error: expect(locator).toHaveAccessibleName(expected) failed

Locator:  locator('.language-quick-toggle')
Expected: "Passer le site en anglais"
Received: "Switch the site to French"
Timeout:  5000ms

Call log:
  - Expect "soft toHaveAccessibleName" locator('.language-quick-toggle') with timeout 5000ms
  - waiting for locator('.language-quick-toggle')
    12 × locator resolved to <button type="button" class="language-quick-toggle" title="Switch the site to French" aria-label="Switch the site to French">FR</button>
       - unexpected value "Switch the site to French"


  83 |   await page.locator('#site-language').selectOption('fr');
  84 |   const toggle = page.locator('.language-quick-toggle');
> 85 |   await expect.soft(toggle).toHaveAccessibleName('Passer le site en anglais');
     |                             ^
  86 |   await toggle.click();
  87 |   await expect(page.locator('html')).toHaveAttribute('lang', 'en');
  88 | });
    at C:\Users\PC\Desktop\members_app\Memebers\e2e\specs\public-interactions.spec.cjs:85:29
```

</details>

### PUB-36 · firefox

[Screenshot](.e2e/public-results/public-interactions-PUB-36-c0a86-recovers-after-reconnecting-firefox/test-failed-1.png) · [Trace](.e2e/public-results/public-interactions-PUB-36-c0a86-recovers-after-reconnecting-firefox/trace.zip)

<details>
<summary>Playwright assertion</summary>

```text
Error: page.goto: NS_ERROR_OFFLINE
Call log:
  - navigating to "http://127.0.0.1:8775/about/", waiting until "load"


  234 | test('PUB-36 Worker serves the offline fallback and recovers after reconnecting', async ({ context, page }) => {
  235 |   await page.goto('/');
> 236 |   await expect.poll(() => page.evaluate(() => Boolean(navigator.serviceWorker?.controller))).toBe(true);
      |                ^
  237 |   await context.setOffline(true);
  238 |   try {
  239 |     await page.goto('/about/');
    at C:\Users\PC\Desktop\members_app\Memebers\e2e\specs\public-interactions.spec.cjs:236:16
```

</details>

### PUB-48 · webkit

[Screenshot](.e2e/public-media-confirmation-results/public-pages-PUB-48-Galler-b58fd--event-with-published-media-webkit/attachments/screenshot-2c54957c784731263ccd609d04f3e74e42718e2d.png) · [Trace](.e2e/public-media-confirmation-results/public-pages-PUB-48-Galler-b58fd--event-with-published-media-webkit/trace.zip)

<details>
<summary>Playwright assertion</summary>

```text
TimeoutError: page.waitForLoadState: Timeout 15000ms exceeded.
=========================== logs ===========================
  "networkidle" event fired
============================================================

  190 |   await expect(page.getByRole('heading', { name: 'Community gallery' })).toBeVisible();
  191 |   try {
> 192 |     await page.waitForLoadState('load', { timeout: 15_000 });
      |                ^
  193 |   } catch (error) {
  194 |     try {
  195 |       await page.evaluate(() => window.stop());
    at C:\Users\PC\Desktop\members_app\Memebers\e2e\specs\public-pages.spec.cjs:192:16
```

</details>

## Link, JavaScript and network audit

- **chromium** checked 40 page states and 92 distinct first-party links/fragments. Recorded 0 unexpected issues and 0 distinct canceled requests. The HTML report contains the JSON attachment for PUB-33.

- **firefox** checked 40 page states and 92 distinct first-party links/fragments. Recorded 0 unexpected issues and 0 distinct canceled requests. The HTML report contains the JSON attachment for PUB-33.

- **webkit** checked 40 page states and 92 distinct first-party links/fragments. Recorded 0 unexpected issues and 2 distinct canceled requests. The HTML report contains the JSON attachment for PUB-33.

The audit excludes intentional 4xx/503 scenarios and navigation cancellations from its clean-route assertion. Dedicated scenarios exercise CSP, failed media, offline navigation and redirect behavior.

## Blocked by the local-only scope

- Live third-party pages and real media/font hosts. Link targets and synthetic popup/media behavior were checked locally.
- Live email delivery and launching a desktop mail client. The in-memory mail outbox and rendered mailto targets were checked.
- Actual OS-level PWA install prompts and native-device behavior. Manifest, worker, offline fallback and desktop-engine mobile viewports were checked.

## Untested subcases

- Every English/French string, every CSS animation frame, and all physical device/browser combinations.
- Concurrent registration against a shared PostgreSQL database. The isolated SQLite server processes requests serially.
- Signed-in business workflows beyond the login, redirect and privilege entry points. These are outside anonymous public-site coverage.
- Server-side cases involving absent legal provider settings and local browser storage being disabled, along with every individual throttle and request boundary.

Reproduce the run with `npm run test:e2e:public`. Generate the combined Markdown report with `node e2e/write-public-report.cjs`, optionally passing the basenames of targeted JSON reruns in chronological order. Generated HTML, screenshots, traces and JSON are under the ignored `.e2e/` directory.

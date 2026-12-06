const { data, expect, fixtures, follow, test } = require('../public-support.cjs');

const navigationLinks = [
  ['About Orionex', '/about/'], ['Our team', '/team/'], ['Partners', '/partners/'],
  ['Project showcase', '/projects/showcase/'], ['Community gallery', '/gallery/'],
];
const mainNavigationLinks = [['Events', '/activities/'], ['Join Orionex', '/apply/'], ['Member sign in', '/login/']];
const legalLinks = [['Privacy Policy', '/privacy/'], ['Terms of Use', '/terms/'], ['Privacy requests and contact', '/privacy/request/']];
const invite = (digit) => `/invite/00000000-0000-0000-0000-00000000000${digit}/`;

test('PUB-28 Desktop Explore, header, footer, brand and keyboard skip links work', async ({ page }) => {
  test.setTimeout(90_000);
  await page.goto('/');
  const nav = page.getByRole('navigation', { name: 'Main navigation' });
  const explore = nav.locator('summary');
  await page.keyboard.press('Tab');
  const skip = page.getByRole('link', { name: 'Skip to main content' });
  await expect(skip).toBeFocused();
  await skip.press('Enter');
  await expect(page.locator('#main-content')).toBeFocused();
  await explore.focus();
  await explore.press('Enter');
  await expect(nav.getByRole('link', { name: 'About Orionex' })).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(explore).toBeFocused();
  await expect(nav.getByRole('link', { name: 'About Orionex' })).toBeHidden();
  await explore.click();
  await page.locator('h1').click();
  await expect(nav.getByRole('link', { name: 'About Orionex' })).toBeHidden();
  for (const [name, path] of navigationLinks) {
    await explore.click();
    await follow(page, nav.getByRole('link', { name, exact: true }), path);
  }
  for (const [name, path] of mainNavigationLinks) {
    await follow(page, nav.getByRole('link', { name, exact: true }), path);
  }
  for (const [name, path] of legalLinks) {
    await follow(page, page.locator('footer').getByRole('link', { name, exact: true }), path);
  }
  await follow(page, page.locator('header .brand'), '/');
});

test('PUB-29 Mobile navigation opens, closes, restores focus and follows every menu link', async ({ page }) => {
  test.setTimeout(90_000);
  await page.setViewportSize({ width: 390, height: 760 });
  await page.goto('/');
  const toggle = page.locator('.mobile-menu-toggle');
  const nav = page.locator('#public-navigation');
  await toggle.click();
  await expect(toggle).toHaveAttribute('aria-expanded', 'true');
  await expect(nav).toBeFocused();
  await nav.press('Escape');
  await expect(toggle).toBeFocused();
  await expect(toggle).toHaveAttribute('aria-expanded', 'false');
  await toggle.click();
  await page.locator('h1').click();
  await expect(toggle).toHaveAttribute('aria-expanded', 'false');
  for (const [name, path] of navigationLinks) {
    await toggle.click();
    await nav.locator('summary').click();
    await follow(page, nav.getByRole('link', { name, exact: true }), path);
    await expect(toggle).toHaveAttribute('aria-expanded', 'false');
  }
  for (const [name, path] of mainNavigationLinks) {
    await toggle.click();
    await follow(page, nav.getByRole('link', { name, exact: true }), path);
  }
});

test('PUB-30 English/French toggle and footer picker translate and persist across navigation', async ({ context, page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Switch the site to French' }).click();
  await expect(page.locator('html')).toHaveAttribute('lang', 'fr');
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(/Rencontrer\. Apprendre\.\s*Construire ensemble\./);
  await expect(page.locator('#site-language')).toHaveValue('fr');
  expect((await context.cookies()).find((cookie) => cookie.name === 'orionex-language')?.value).toBe('fr');
  await page.reload();
  await expect(page.locator('html')).toHaveAttribute('lang', 'fr');
  await page.goto('/privacy/request/');
  await expect(page.getByRole('heading', { name: 'Vie privée et contact' })).toBeVisible();
  await page.locator('#site-language').selectOption('en');
  await expect(page.getByRole('heading', { name: 'Privacy and contact' })).toBeVisible();
  await page.locator('#site-language').selectOption('fr');
  const toggle = page.locator('.language-quick-toggle');
  await expect.soft(toggle).toHaveAccessibleName('Passer le site en anglais');
  await toggle.click();
  await expect(page.locator('html')).toHaveAttribute('lang', 'en');
});

test('PUB-31 Theme respects device default and the device notice can be followed and dismissed', async ({ page }) => {
  await page.emulateMedia({ colorScheme: 'dark' });
  await page.goto('/');
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
  await page.getByRole('button', { name: 'Switch to light mode' }).click();
  await expect(page.locator('html')).not.toHaveAttribute('data-theme', 'dark');
  await page.reload();
  await expect(page.locator('html')).not.toHaveAttribute('data-theme', 'dark');
  await page.getByRole('button', { name: 'Switch to dark mode' }).click();
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
  const notice = page.locator('[data-device-notice]');
  await expect(notice).toBeVisible();
  await follow(page, notice.getByRole('link', { name: 'Learn how we use them' }), '/privacy/');
  await notice.getByRole('button', { name: 'Dismiss', exact: true }).click();
  await expect(notice).toBeHidden();
  await page.reload();
  await expect(notice).toBeHidden();
});

test('PUB-32 Hero parallax and stagger animate once and respect reduced motion', async ({ page }) => {
  await page.addInitScript(() => {
    window.publicAnimationCalls = [];
    const original = Element.prototype.animate;
    Element.prototype.animate = function (frames, options) {
      window.publicAnimationCalls.push({ card: this.matches('.card, .stat'), duration: options?.duration });
      return original.call(this, frames, options);
    };
  });
  await page.emulateMedia({ reducedMotion: 'no-preference' });
  await page.goto('/');
  const hero = page.locator('.landing-page .hero');
  const art = page.locator('.hero-visual');
  await hero.hover({ position: { x: 24, y: 25 } });
  await expect.poll(() => art.evaluate((element) => element.style.getPropertyValue('--hero-shift-x'))).not.toBe('');
  await page.locator('.site-header').hover();
  await expect.poll(() => art.evaluate((element) => element.style.getPropertyValue('--hero-shift-x'))).toBe('');
  await page.locator('.stat-strip').scrollIntoViewIfNeeded();
  await expect.poll(() => page.evaluate(() => window.publicAnimationCalls.filter((call) => call.card && call.duration > 0).length)).toBeGreaterThan(0);
  await page.goto('/about/');
  const cards = page.locator('main [data-stagger]');
  await cards.scrollIntoViewIfNeeded();
  await expect.poll(() => page.evaluate(() => window.publicAnimationCalls.length)).toBe(2);
  await page.evaluate(() => window.scrollTo(0, 0));
  await cards.scrollIntoViewIfNeeded();
  expect(await page.evaluate(() => window.publicAnimationCalls.length)).toBe(2);
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('/');
  await hero.hover({ position: { x: 24, y: 25 } });
  await page.locator('.stat-strip').scrollIntoViewIfNeeded();
  expect(await page.evaluate(() => window.publicAnimationCalls)).toHaveLength(0);
  expect(await art.evaluate((element) => element.style.getPropertyValue('--hero-shift-x'))).toBe('');
});

test('PUB-33 First-party public links, fragments, JavaScript and network are healthy', async ({ page, request }, info) => {
  test.setTimeout(120_000);
  const { events } = await data(request);
  const sources = [
    '/', '/about/', '/activities/', '/activities/?page=2', ...Object.values(events).map((id) => `/events/${id}/`),
    '/team/', '/partners/', '/gallery/', '/projects/showcase/', '/register/',
    `/register/?event=${events[fixtures.eventTitle]}`, invite(1), invite(2), invite(3),
    '/apply/', '/privacy/', '/terms/', '/privacy/request/', '/login/', '/password/reset/',
    '/password/reset/sent/', '/password/reset/bad-uid/invalid-token/', '/password/reset/complete/', '/offline/',
  ];
  const failures = [];
  const canceled = new Set();
  const external = new Set();
  const seen = new Map();
  page.on('pageerror', (error) => failures.push(`JavaScript on ${page.url()}: ${error.message}`));
  page.on('console', (message) => {
    if (message.type() === 'error') failures.push(`Console on ${page.url()}: ${message.text()}`);
  });
  page.on('response', (response) => {
    if (response.status() >= 400) failures.push(`HTTP ${response.status()} for ${response.url()}`);
  });
  page.on('requestfailed', (failed) => {
    const message = `${failed.url()}: ${failed.failure()?.errorText}`;
    if (/abort|cancel|interrupted|binding_aborted/i.test(message)) canceled.add(message);
    else failures.push(`Request failed: ${message}`);
  });

  for (const path of sources) {
    let response;
    try {
      response = await page.goto(path, { waitUntil: 'domcontentloaded', timeout: 12_000 });
    } catch (error) {
      failures.push(`Public page ${path}: ${error.message}`);
      continue;
    }
    if (!response?.ok()) failures.push(`Public page ${path} did not load successfully`);
    const links = await page.locator('a[href]').evaluateAll((anchors) => anchors.map((anchor) => anchor.href));
    for (const href of links) {
      const link = new URL(href);
      if (link.protocol === 'javascript:') continue;
      if (link.origin !== new URL(page.url()).origin) {
        external.add(link.href);
        continue;
      }
      if (!seen.has(link.href)) seen.set(link.href, path);
    }
  }
  for (const [href, source] of seen) {
    const url = new URL(href);
    const response = await request.get(href);
    if (!response.ok()) failures.push(`Broken link on ${source}: ${href} returned ${response.status()}`);
    if (url.hash && response.ok()) {
      const id = url.hash.slice(1);
      if (!(await response.text()).includes(`id="${id}"`)) failures.push(`Missing fragment on ${source}: ${href}`);
    }
  }
  await info.attach('public-link-and-network-audit', {
    body: JSON.stringify({ sources, internalLinks: Object.fromEntries(seen), externalLinks: [...external], canceledRequests: [...canceled], failures }, null, 2),
    contentType: 'application/json',
  });
  expect(failures).toEqual([]);
});

test('PUB-34 Manifest, favicon, local icons and worker headers resolve correctly', async ({ request }) => {
  const manifestResponse = await request.get('/manifest.webmanifest');
  expect(manifestResponse.headers()['content-type']).toContain('application/manifest+json');
  const manifest = await manifestResponse.json();
  expect(manifest).toMatchObject({ start_url: '/home/', scope: '/', display: 'standalone' });
  expect(manifest.shortcuts.map((shortcut) => shortcut.url)).toEqual(['/profile/', '/activities/', '/messages/']);
  for (const icon of manifest.icons) {
    const response = await request.get(icon.src);
    expect(response.ok()).toBe(true);
    expect(response.headers()['content-type']).toContain('image/png');
  }
  const favicon = await request.get('/favicon.ico', { maxRedirects: 0 });
  expect(favicon.status()).toBe(302);
  expect(favicon.headers().location).toBe('/static/core/orionex-mark.svg');
  expect((await request.get(favicon.headers().location)).ok()).toBe(true);
  const worker = await request.get('/sw.js');
  expect(worker.headers()['service-worker-allowed']).toBe('/');
  expect(worker.headers()['cache-control']).toContain('no-cache');
  expect(await worker.text()).toContain('addEventListener');
});

test('PUB-35 Offline page localizes and Try again reloads', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Switch the site to French' }).click();
  const response = await page.goto('/offline/');
  expect(response.headers()['content-security-policy']).toContain('sha256-');
  await expect(page.getByRole('heading', { name: 'Vous êtes hors ligne' })).toBeVisible();
  await expect(page.locator('#pass')).toBeHidden();
  const reloaded = page.waitForEvent('framenavigated');
  await page.getByRole('button', { name: 'Réessayer' }).click();
  await reloaded;
  await expect(page).toHaveURL(/\/offline\/$/);
});

test('PUB-36 Worker serves the offline fallback and recovers after reconnecting', async ({ context, page }) => {
  await page.goto('/');
  await expect.poll(() => page.evaluate(() => Boolean(navigator.serviceWorker?.controller))).toBe(true);
  await context.setOffline(true);
  try {
    await page.goto('/about/');
    await expect(page.getByRole('heading', { name: "You're offline" })).toBeVisible();
    await expect(page.locator('#pass')).toBeHidden();
  } finally {
    await context.setOffline(false);
  }
  await page.getByRole('button', { name: 'Try again' }).click();
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(/Curious people/);
});

test('PUB-37 Anonymous entry points enforce login and private data boundaries', async ({ request }) => {
  for (const path of ['/home/', '/settings/', '/profile/', '/messages/', '/resources/', '/resources/1/file/', '/projects/', '/manage/', '/applications/export.xlsx', '/password/', '/admin/core/privacyrequest/']) {
    const response = await request.get(path, { maxRedirects: 0 });
    expect(response.status(), path).toBe(302);
    expect(response.headers().location, path).toMatch(/^\/(?:admin\/)?login\//);
  }
  expect((await request.get('/qr/00000000-0000-0000-0000-000000000001/')).status()).toBe(404);
  expect((await request.get('/logout/')).status()).toBe(405);
});

test('PUB-38 Gallery handles a failed media request without breaking the rest of the page', async ({ page, request }) => {
  await page.goto('/gallery/', { waitUntil: 'domcontentloaded' });
  const video = page.locator('video');
  const failure = '/__e2e__/video/?failure=1';
  expect((await request.get(failure)).status()).toBe(503);
  await video.evaluate((element, url) => {
    element.src = url;
    element.muted = true;
    element.play().catch((error) => { element.dataset.playError = error.name; });
  }, failure);
  await expect.poll(() => video.evaluate((element) => Boolean(element.error || element.dataset.playError))).toBe(true);
  await expect(page.getByRole('heading', { name: 'Community gallery' })).toBeVisible();
  await expect(page.getByRole('link', { name: 'Report an unauthorized photo or video' })).toBeVisible();
});

test('PUB-39 Landing, activities and guest registration show empty states with no events', async ({ page }) => {
  test.skip(process.env.ORIONEX_E2E_EMPTY !== 'true', 'Run against the empty-event fixture mode');
  await page.goto('/');
  await expect(page.getByText('No open events right now. Check back soon.')).toBeVisible();
  await page.goto('/activities/');
  await expect(page.getByText('Events and activities will be listed here.')).toBeVisible();
  await page.goto('/register/');
  await expect(page.getByText('No events are open for registration right now. Please check back soon.')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Send request' })).toHaveCount(0);
});

test('PUB-40 Maintenance replaces the public site and submissions and serves a clearing worker', async ({ page, request }) => {
  test.skip(process.env.ORIONEX_E2E_MAINTENANCE !== 'true', 'Run against the maintenance fixture mode');
  const response = await page.goto('/');
  expect(response.status()).toBe(503);
  expect(response.headers()['retry-after']).toBe('3600');
  expect(response.headers()['cache-control']).toContain('no-store');
  await expect(page.getByRole('heading', { name: 'De retour bientôt' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'We’ll be back soon' })).toBeVisible();
  for (const path of ['/apply/', '/register/', '/privacy/request/']) {
    expect((await request.post(path, { form: {} })).status()).toBe(503);
  }
  const worker = await request.get('/sw.js');
  expect(worker.status()).toBe(200);
  expect(await worker.text()).toContain('caches.delete');
});

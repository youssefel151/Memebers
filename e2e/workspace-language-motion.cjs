// Run against a dedicated local instance with member, admin, and event fixtures.
// Uses the same ORIONEX_TEST_* environment variables as workspace-forms.cjs.
const assert = require('node:assert/strict');
const playwright = require('playwright');

const origin = new URL(process.env.ORIONEX_TEST_URL || 'http://127.0.0.1:8000');
const { ORIONEX_TEST_MEMBER: member, ORIONEX_TEST_ADMIN: admin, ORIONEX_TEST_PASSWORD: password } = process.env;
assert.ok(['127.0.0.1', 'localhost'].includes(origin.hostname) && member && admin && password);
const bridge = process.env.ORIONEX_BROWSER_BRIDGE && require(process.env.ORIONEX_BROWSER_BRIDGE)(Number(origin.port));
const engine = process.env.ORIONEX_BROWSER_ENGINE || 'chromium';

async function contextFor(browser, options) {
  const context = await browser.newContext({ serviceWorkers: 'block', ...options });
  const network = { slow: '', writes: [] };
  await context.route('**/*', async (route) => {
    const url = new URL(route.request().url());
    if (url.origin !== origin.origin) return route.abort();
    if (route.request().method() === 'POST') network.writes.push(url.pathname);
    if (url.pathname === network.slow && route.request().resourceType() === 'fetch') {
      await new Promise((resolve) => setTimeout(resolve, 1150));
    }
    try {
      if (bridge) await bridge.dispatch(context, route);
      else await route.continue();
    } catch {
      await route.abort().catch(() => {});
    }
  });
  return { context, network };
}

async function signIn(page, username) {
  await page.goto(new URL('/login/', origin).href);
  await page.locator('#id_username').fill(username);
  await page.locator('#id_password').fill(password);
  await Promise.all([page.waitForURL('**/home/'), page.locator('[data-workspace-login] button[type="submit"]').click()]);
  await page.locator('#workspace-content').waitFor();
}

const section = (page, path) => page.locator(`#workspace-sidebar nav a[href="${path}"]`);
const toggle = (page) => page.locator('.language-quick-toggle');
const sameShell = (page) => page.evaluate(() => window.fixtureShell === document.querySelector('.site-header'));
const visibleProgress = (page) => page.locator('[data-workspace-progress]:not([hidden])');

async function memberFlow(browser) {
  const { context, network } = await contextFor(browser, { reducedMotion: 'no-preference' });
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await page.addInitScript(() => {
    window.fixtureTransitions = 0;
    if (document.startViewTransition) {
      const start = document.startViewTransition.bind(document);
      document.startViewTransition = (...args) => { window.fixtureTransitions++; return start(...args); };
    }
  });
  await signIn(page, member);
  let documents = 0;
  page.on('request', (request) => { if (request.resourceType() === 'document') documents++; });
  await page.evaluate(() => { window.fixtureShell = document.querySelector('.site-header'); });
  const event = page.locator('.mc-event-feature a[data-workspace-shared], .mc-event-feature a:has([data-workspace-shared])').first();
  const eventTitle = await event.locator('h3').textContent();
  await event.click();
  await page.locator('h1[data-workspace-shared]').waitFor();
  if (await page.evaluate(() => Boolean(document.startViewTransition))) {
    assert.equal(await page.evaluate(() => window.fixtureTransitions), 1);
    await page.waitForFunction(() => !document.body.hasAttribute('data-workspace-transition'));
    assert.equal(await page.locator('[style*="view-transition-name"]').count(), 0);
  }
  await toggle(page).click();
  assert.equal(await page.locator('h1[data-workspace-shared]').textContent(), eventTitle);
  assert.equal(await page.title(), `${eventTitle} · Orionex`);
  await section(page, '/settings/').click();
  await page.locator('#first_name').fill('Keep this local edit');
  await page.locator('#phone').fill('123');
  await page.locator('.workspace-sidebar-toggle').click();
  await page.evaluate(() => window.scrollTo({ top: 220, behavior: 'instant' }));
  const scroll = await page.evaluate(() => scrollY);
  // Dispatch directly so Playwright's scroll-into-view does not change the starting point.
  await toggle(page).evaluate((button) => button.click());
  assert.equal(await page.evaluate(() => scrollY), scroll);
  assert.equal(await page.locator('#first_name').inputValue(), 'Keep this local edit');
  assert.equal(await page.locator('.workspace-sidebar-toggle').getAttribute('aria-expanded'), 'false');
  assert.equal(await page.locator('#workspace-sidebar').getAttribute('inert'), '');
  await page.locator('.workspace-sidebar-toggle').click();
  await page.locator('#phone').evaluate((field) => field.removeAttribute('maxlength'));
  await page.locator('#phone').fill('1'.repeat(31));
  network.slow = '/settings/';
  await page.locator('#workspace-content form button[type="submit"]').click();
  await toggle(page).evaluate((button) => { button.click(); button.click(); button.click(); });
  const error = page.locator('#phone_error li');
  await error.waitFor();
  const french = await error.getAttribute('data-i18n-fr');
  assert.ok(french);
  assert.equal(await error.textContent(), french);
  assert.equal(await page.locator('#first_name').inputValue(), 'Keep this local edit');
  assert.equal(await page.locator('#phone').getAttribute('aria-describedby'), 'phone_error');
  await toggle(page).click();
  assert.match(await error.textContent(), /Ensure this value has at most 30 characters/);

  network.slow = '/resources/';
  const skeleton = page.locator('.navigation-skeleton');
  const loadingOnClick = await section(page, '/resources/').evaluate((link) => {
    link.click();
    return document.querySelector('.navigation-skeleton').getClientRects().length > 0;
  });
  assert.ok(loadingOnClick);
  await visibleProgress(page).waitFor({ state: 'attached' });
  await skeleton.waitFor({ state: 'visible' });
  assert.equal(await page.locator('#workspace-content').evaluate((root) => root.inert), true);
  await toggle(page).evaluate((button) => { button.click(); button.click(); button.click(); });
  await page.waitForURL('**/resources/');
  await skeleton.waitFor({ state: 'hidden' });
  assert.equal(await page.evaluate(() => document.activeElement.id), 'main-content');
  assert.equal(await page.locator('#workspace-content').evaluate((root) => root.inert), false);
  assert.equal(await page.locator('html').getAttribute('lang'), 'fr');
  assert.match(await page.title(), /Bibliothèque/);
  await page.locator('form[role="search"] input').fill('guide');
  await page.locator('form[role="search"] button').click();
  await page.waitForURL('**/resources/?q=guide');
  await toggle(page).click();
  assert.equal(new URL(page.url()).search, '?q=guide');
  assert.equal(await page.locator('form[role="search"] input').inputValue(), 'guide');
  network.slow = '';
  await page.goBack();
  await page.waitForURL('**/resources/');
  await page.goForward();
  await page.waitForURL('**/resources/?q=guide');
  assert.equal(await page.locator('html').getAttribute('lang'), 'en');
  assert.ok(await sameShell(page));
  assert.equal(documents, 0);

  network.slow = '/directory/';
  await page.evaluate(() => {
    window.fixtureMounts = 0;
    document.addEventListener('workspace:mount', () => window.fixtureMounts++);
    const navigation = document.querySelector('#workspace-sidebar nav');
    navigation.querySelector('a[href="/directory/"]').click();
    navigation.querySelector('a[href="/profile/"]').click();
  });
  await page.waitForURL('**/profile/');
  await skeleton.waitFor({ state: 'hidden' });
  await page.locator('.profile-qr-panel button').click();
  assert.equal(await page.evaluate(() => window.fixtureMounts), 1);
  network.slow = '';
  await page.locator('dialog.qr-zoom[open]').waitFor();
  const peer = await context.newPage();
  await peer.goto(new URL('/home/', origin).href);
  await toggle(peer).click();
  await page.getByRole('dialog', { name: 'QR code du membre' }).waitFor();
  await page.locator('dialog').getByRole('button', { name: 'Fermer' }).click();
  await page.locator('dialog').waitFor({ state: 'detached' });
  assert.equal(await page.evaluate(() => document.activeElement.classList.contains('qr-frame')), true);
  await peer.close();
  await page.evaluate(() => localStorage.removeItem('orionex-language'));
  await page.reload();
  await page.waitForFunction(() => document.documentElement.lang === 'fr');
  assert.deepEqual(errors, []);
  await context.close();
  return { reversibleValidation: true, unsavedFields: true, delayedNavigation: true, sidebarAndScroll: true,
    modalLanguage: true, persistence: true, browserHistory: true, noDocumentRequestsOnSwitch: true, rapidNavigationMounts: 1 };
}

async function adminFlow(browser) {
  const { context, network } = await contextFor(browser, {
    viewport: { width: 390, height: 844 }, isMobile: engine !== 'firefox', hasTouch: true, reducedMotion: 'reduce',
  });
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await signIn(page, admin);
  const drawer = page.locator('.mobile-bottom-more');
  await drawer.click();
  await page.locator('#workspace-sidebar [data-workspace-language-toggle]').click();
  assert.equal(await drawer.getAttribute('aria-expanded'), 'true');
  assert.equal(await page.locator('#workspace-sidebar').getAttribute('aria-label'), 'Navigation de l’espace de travail');
  assert.equal(await section(page, '/members/').textContent(), 'Liste des membres');
  await section(page, '/members/').click();
  assert.equal(await drawer.getAttribute('aria-expanded'), 'false');
  const before = network.writes.length;
  await page.locator('form[data-confirm] button[type="submit"]').first().click();
  const dialog = page.getByRole('dialog', { name: 'Confirmer l’action' });
  await dialog.waitFor();
  await dialog.getByRole('button', { name: 'Annuler' }).click();
  await dialog.waitFor({ state: 'detached' });
  assert.equal(network.writes.length, before);
  assert.equal(await page.locator('#workspace-content').evaluate((root) => root.getAnimations().length), 0);
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth === innerWidth), true);
  network.slow = '/profile/';
  await page.locator('.mobile-bottom-nav a[href="/profile/"]').click();
  const progress = visibleProgress(page);
  const skeleton = page.locator('.navigation-skeleton');
  await progress.waitFor({ state: 'attached' });
  await skeleton.waitFor({ state: 'visible' });
  assert.equal(await skeleton.evaluate((node) => node.getAnimations({ subtree: true }).length), 0);
  assert.equal(await skeleton.evaluate((node) => node.scrollWidth <= node.clientWidth), true);
  assert.equal(await page.locator('#main-content').getAttribute('aria-busy'), 'true');
  const [line, bar] = await Promise.all([
    progress.boundingBox(),
    page.locator('.orbital-bar').boundingBox(),
  ]);
  assert.equal(line.height, 2);
  assert.ok(line.x > bar.x && line.x + line.width < bar.x + bar.width);
  assert.ok(line.y >= bar.y && line.y + line.height < bar.y + bar.height);
  await page.waitForURL('**/profile/');
  await progress.waitFor({ state: 'detached' });
  await skeleton.waitFor({ state: 'hidden' });
  assert.equal(await page.locator('#main-content').getAttribute('aria-busy'), 'false');
  assert.deepEqual(errors, []);
  await context.close();
  return { reducedMotion: true, localizedConfirmation: true, noWriteOnCancel: true, mobileDrawer: true };
}

(async () => {
  const browser = await playwright[engine].launch({ executablePath: process.env.ORIONEX_BROWSER_EXECUTABLE });
  try {
    console.log(JSON.stringify({ engine, version: browser.version(), member: await memberFlow(browser),
      admin: await adminFlow(browser) }, null, 2));
  } finally {
    await browser.close();
    bridge?.stop();
  }
})().catch((error) => { console.error(error); process.exitCode = 1; });

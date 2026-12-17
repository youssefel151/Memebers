// Run with Playwright against a dedicated local database with member and admin fixtures.
// Required environment variables: ORIONEX_TEST_MEMBER, ORIONEX_TEST_ADMIN, ORIONEX_TEST_PASSWORD.
const assert = require('node:assert/strict');
const playwright = require('playwright');
const engine = process.env.ORIONEX_BROWSER_ENGINE || 'chromium';

const origin = new URL(process.env.ORIONEX_TEST_URL || 'http://127.0.0.1:8000');
assert.ok(['127.0.0.1', 'localhost'].includes(origin.hostname), 'Use an isolated local test instance.');
const { ORIONEX_TEST_MEMBER: member, ORIONEX_TEST_ADMIN: admin, ORIONEX_TEST_PASSWORD: password } = process.env;
assert.ok(member && admin && password, 'Set the fixture account credentials.');
const bridge = process.env.ORIONEX_BROWSER_BRIDGE && require(process.env.ORIONEX_BROWSER_BRIDGE)(Number(origin.port));
const pause = (milliseconds) => new Promise((resolve) => setTimeout(resolve, milliseconds));

async function newPage(browser, options) {
  const context = await browser.newContext({ reducedMotion: 'reduce', serviceWorkers: 'block', ...options,
    ...(engine === 'firefox' && { isMobile: false }) });
  const network = { delay: 0, failSettings: false, loginPosts: 0, writes: [] };
  await context.route('**/*', async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    if (url.origin !== origin.origin) return route.abort();
    if (request.method() === 'POST') {
      network.writes.push(url.pathname);
      if (url.pathname === '/login/') network.loginPosts++;
      if (network.delay) await pause(network.delay);
      if (url.pathname === '/settings/' && network.failSettings) {
        network.failSettings = false;
        return route.abort();
      }
    }
    try {
      if (bridge) await bridge.dispatch(context, route);
      else await route.continue();
    } catch {
      await route.abort().catch(() => {});
    }
  });
  const page = await context.newPage();
  page.setDefaultTimeout(15000);
  const errors = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await page.goto(new URL('/login/', origin).href);
  return { context, page, network, errors };
}

async function credentials(page, username, value = password) {
  await page.locator('#id_username').fill(username);
  await page.locator('#id_password').fill(value);
}

const loginButton = (page) => page.locator('[data-workspace-login] button[type="submit"]');
const sidebar = (page, path) => page.locator(`#workspace-sidebar nav a[href="${path}"]`);
const saveSettings = (page) => page.getByRole('button', { name: 'Save changes' }).click();

async function signIn(page, username) {
  await credentials(page, username);
  await Promise.all([page.waitForURL('**/home/'), loginButton(page).click()]);
  await page.locator('#workspace-content').waitFor();
  await page.evaluate(() => { window.fixtureHeader = document.querySelector('.site-header'); });
}

async function memberFlow(browser) {
  const { context, page, network, errors } = await newPage(browser);
  const documents = [];
  page.on('request', (request) => {
    if (request.resourceType() === 'document') documents.push(new URL(request.url()).pathname);
  });
  network.delay = 500;
  await credentials(page, member, 'wrong fixture password');
  await loginButton(page).click();
  await page.locator('[data-workspace-login][aria-busy="true"]').waitFor();
  await page.locator('[data-workspace-login]').evaluate((form) => form.requestSubmit());
  await page.locator('#sign-in-error').waitFor();
  assert.equal(network.loginPosts, 1);
  assert.equal(await page.locator('#id_password').inputValue(), '');
  assert.deepEqual(documents, []);
  network.delay = 0;

  const csrf = page.locator('[data-workspace-login] [name="csrfmiddlewaretoken"]');
  const token = await csrf.inputValue();
  await csrf.evaluate((field) => { field.value = 'invalid'; });
  await credentials(page, member);
  await loginButton(page).click();
  await page.getByText('This request was denied.', { exact: false }).waitFor();
  await csrf.evaluate((field, value) => { field.value = value; }, token);

  const start = performance.now();
  await signIn(page, member);
  const loginMilliseconds = Math.round(performance.now() - start);
  assert.deepEqual(documents, ['/home/']);
  await sidebar(page, '/settings/').click();
  await page.locator('#first_name').fill('Workspace fixture');
  await page.locator('#phone').evaluate((field) => field.removeAttribute('maxlength'));
  await page.locator('#phone').fill('7'.repeat(31));
  await saveSettings(page);
  await page.locator('#phone[aria-invalid="true"]').waitFor();
  assert.equal(await page.locator('#first_name').inputValue(), 'Workspace fixture');
  const markup = '<b>Workspace fixture</b>';
  await page.locator('.language-quick-toggle').click();
  await page.locator('#first_name').fill(markup);
  await page.locator('#phone').fill('212123');
  await page.locator('#workspace-content form button[type="submit"]').click();
  await page.getByText('Paramètres enregistrés.', { exact: true }).waitFor();
  const summary = page.locator('.workspace-profile-menu summary');
  assert.equal(await summary.textContent(), markup);
  assert.equal(await summary.locator('b').count(), 0);
  await page.locator('.language-quick-toggle').click();
  await page.locator('#phone').fill('212124');
  network.failSettings = true;
  const writes = network.writes.length;
  await saveSettings(page);
  await page.getByText('The request could not be confirmed.', { exact: false }).waitFor();
  assert.equal(network.writes.length, writes + 1);
  assert.equal(await page.locator('#phone').inputValue(), '212124');
  network.delay = 500;
  const settingsResponse = page.waitForResponse((response) => response.request().method() === 'POST' && response.url().endsWith('/settings/'));
  await saveSettings(page);
  await sidebar(page, '/resources/').click();
  await page.waitForURL('**/resources/');
  await settingsResponse;
  await page.locator('form[role="search"] input').fill('guide');
  await page.getByRole('button', { name: 'Search', exact: true }).click();
  await page.waitForURL('**/resources/?q=guide');
  await sidebar(page, '/settings/').click();
  await page.locator('#phone').waitFor();
  assert.equal(await page.locator('#phone').inputValue(), '212124');
  assert.ok(await page.evaluate(() => window.fixtureHeader === document.querySelector('.site-header')));
  assert.deepEqual(documents, ['/home/']);

  await sidebar(page, '/profile/').click();
  await page.getByRole('button', { name: 'Sign out' }).click();
  await page.waitForURL('**/login/');
  assert.equal(await page.evaluate(() => localStorage.getItem('orionex-pass')), null);
  for (const traverse of ['goBack', 'goForward']) {
    await page[traverse]().catch(() => {});
    await page.waitForURL((url) => url.pathname === '/login/');
    assert.equal(await page.locator('#workspace-content').count(), 0);
  }
  assert.deepEqual(errors, []);
  await context.close();
  return { loginMilliseconds, loginDocuments: 1, duplicatesBlocked: true, invalidCsrf: true, fieldValidation: true,
    failedWritePreserved: true, navigationRace: true, logoutHistory: true, localizedFeedback: true, escapedMarkup: true };
}

async function permissionEdits(page) {
  await page.locator('.mobile-bottom-more').click();
  await sidebar(page, '/members/').click();
  const roster = page.locator('#member-1 .roster-access');
  const master = roster.locator('.roster-admin-grant input');
  const permissions = roster.locator('.roster-permission-grid input');
  const scanner = roster.locator('[name="can_scan"]');
  const selected = (inputs) => inputs.evaluateAll((boxes) => boxes.filter((box) => box.checked).map((box) => box.name));
  const other = page.locator('#member-3 .roster-permission-grid input');
  const save = async () => {
    await roster.locator('button[type="submit"]').click();
    await roster.locator('form').waitFor({ state: 'hidden' });
    await roster.locator('summary').click();
  };

  await roster.locator('summary').click();
  const original = await selected(permissions);
  const untouched = await selected(other);
  await master.check();
  assert.equal((await selected(permissions)).length, await permissions.count());
  assert.deepEqual(await selected(other), untouched);
  await save();
  assert.ok(await master.isChecked());
  await scanner.uncheck();
  assert.equal(await master.isChecked(), false);
  await save();
  assert.equal(await scanner.isChecked(), false);
  assert.equal((await selected(permissions)).length, await permissions.count() - 1);
  await scanner.check();
  assert.ok(await master.isChecked());
  await master.uncheck();
  assert.deepEqual(await selected(permissions), []);
  for (const name of original) await roster.locator(`[name="${name}"]`).check();
  await save();
  assert.deepEqual(await selected(permissions), original);
}

async function administratorFlow(browser) {
  const { context, page, network, errors } = await newPage(browser, {
    viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true,
  });
  await signIn(page, admin);
  await permissionEdits(page);
  network.delay = 500;
  await page.locator('.mobile-bottom-more').click();
  await sidebar(page, '/resources/').click();
  await page.locator('a[href="/resources/new/"]').click();
  const title = `Workspace test upload ${Date.now()}`;
  await page.locator('#id_title').fill(title);
  const file = page.locator('#id_file');
  const PDF = { name: 'fixture.pdf', mimeType: 'application/pdf' };
  await file.setInputFiles({ ...PDF, buffer: Buffer.from('invalid contents') });
  await page.getByRole('button', { name: 'Save resource' }).click();
  await page.getByText('Upload a valid PDF', { exact: false }).waitFor();
  assert.equal(await page.locator('#id_title').inputValue(), title);
  await file.setInputFiles({ ...PDF, buffer: Buffer.from('%PDF-1.7\n%%EOF') });
  await page.getByRole('button', { name: 'Save resource' }).click();
  await page.locator('button.is-submitting').waitFor();
  await page.getByText('Resource added to the library.', { exact: true }).waitFor();
  const resource = page.locator('article').filter({ hasText: title });
  const download = await resource.getByRole('link', { name: 'Download file' }).getAttribute('href');
  if (!bridge) {
    const fileResponse = await context.request.get(new URL(download, origin).href);
    assert.equal(fileResponse.status(), 200);
    assert.match(fileResponse.headers()['content-disposition'], /^attachment;/);
    assert.match(fileResponse.headers()['cache-control'], /no-store/);
    assert.equal((await fileResponse.body()).toString(), '%PDF-1.7\n%%EOF');
  }
  const deletion = await resource.locator('a[href$="/delete/"]').getAttribute('href');
  await resource.locator(`a[href="${deletion}"]`).click();
  await page.waitForURL(`**${deletion}`);
  const writes = network.writes.length;
  await page.getByRole('link', { name: 'Cancel' }).click();
  await page.waitForURL('**/resources/');
  assert.equal(network.writes.length, writes);
  await resource.locator(`a[href="${deletion}"]`).click();
  await page.locator('#workspace-content form button[type="submit"]').click();
  await page.getByText(title, { exact: true }).waitFor({ state: 'hidden' });
  await page.waitForURL('**/resources/');
  assert.ok(await page.evaluate(() => window.fixtureHeader === document.querySelector('.site-header')));
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth === innerWidth), true);

  await context.clearCookies({ name: 'sessionid' });
  await page.locator('.mobile-bottom-nav a[href="/profile/"]').click();
  await page.waitForURL('**/login/?expired=1');
  await page.getByText('Your session expired. Sign in again to continue.').waitFor();
  assert.equal(await page.locator('#workspace-content').count(), 0);
  assert.deepEqual(errors, []);
  await context.close();
  return { permissionEdits: true, multipartValidation: true, privateDownload: !bridge, confirmation: true, mobile: true, latencyMilliseconds: 500, expiredSession: true };
}

(async () => {
  const browser = await playwright[engine].launch({ executablePath: process.env.ORIONEX_BROWSER_EXECUTABLE || process.env.ORIONEX_CHROMIUM_PATH });
  try {
    const result = { engine, version: browser.version(), member: await memberFlow(browser), admin: await administratorFlow(browser) };
    console.log(JSON.stringify(result, null, 2));
  } finally {
    await browser.close();
    bridge?.stop();
  }
})().catch((error) => { console.error(error); process.exitCode = 1; });

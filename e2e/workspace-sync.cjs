// Use the fixture configuration documented in workspace-forms.cjs.
const assert = require('node:assert/strict');
const playwright = require('playwright');

const origin = new URL(process.env.ORIONEX_TEST_URL || 'http://127.0.0.1:8000');
const { ORIONEX_TEST_MEMBER: member, ORIONEX_TEST_ADMIN: admin, ORIONEX_TEST_PASSWORD: password } = process.env;
assert.ok(['127.0.0.1', 'localhost'].includes(origin.hostname) && member && admin && password);
const bridge = process.env.ORIONEX_BROWSER_BRIDGE && require(process.env.ORIONEX_BROWSER_BRIDGE)(Number(origin.port));
const engine = process.env.ORIONEX_BROWSER_ENGINE || 'chromium';
const pause = (time) => new Promise((resolve) => setTimeout(resolve, time));

async function signIn(browser, username) {
  const context = await browser.newContext({ reducedMotion: 'reduce', serviceWorkers: 'block' });
  const network = { requests: [], fail: false, hold: null };
  await context.route('**/*', async (route) => {
    const url = new URL(route.request().url());
    if (url.origin !== origin.origin) return route.abort();
    if (url.pathname === '/workspace/sync/') {
      network.requests.push(url.searchParams.get('topic'));
      if (network.fail) return route.abort();
      if (network.hold && url.searchParams.get('topic') === 'summary') await network.hold();
    }
    try {
      if (bridge) await bridge.dispatch(context, route);
      else await route.continue();
    } catch { await route.abort().catch(() => {}); }
  });
  const page = await context.newPage();
  page.setDefaultTimeout(45000);
  await page.goto(new URL('/login/', origin).href);
  await page.locator('#id_username').fill(username);
  await page.locator('#id_password').fill(password);
  await Promise.all([page.waitForURL('**/home/'), page.locator('button[type="submit"]').click()]);
  await page.waitForFunction(() => Boolean(document.body.dataset.workspaceShell));
  const id = await page.evaluate(() => document.body.dataset.workspaceShell.split(':')[0]);
  return { context, page, network, id };
}

function open(page, path) {
  return page.evaluate((href) => {
    const link = document.createElement('a');
    link.href = href;
    document.getElementById('workspace-content').append(link);
    link.click();
    link.remove();
  }, path);
}

function pulse(page) {
  return page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')));
}

function syncResponse(page, topic) {
  return page.waitForResponse((response) => {
    const url = new URL(response.url());
    return url.pathname === '/workspace/sync/' && url.searchParams.get('topic') === topic;
  });
}

(async () => {
  const browser = await playwright[engine].launch({ executablePath: process.env.ORIONEX_BROWSER_EXECUTABLE });
  try {
    const viewer = await signIn(browser, member);
    const author = await signIn(browser, admin);
    const { page, network } = viewer;
    const marker = `Sync fixture ${Date.now()}`;
    const errors = [];
    const documents = [];
    page.on('pageerror', (error) => errors.push(error.message));
    page.on('request', (request) => { if (request.resourceType() === 'document') documents.push(request.url()); });
    await page.evaluate(() => { window.originalHeader = document.querySelector('.site-header'); });
    await open(page, '/settings/');
    await page.locator('#first_name').fill('Unsaved fixture');
    const bell = page.locator('[data-sync-menu] summary');
    let releaseMenu;
    const menuPending = new Promise(resolve => { releaseMenu = resolve; });
    await page.route('**/workspace/sync/?topic=notification-menu', async route => {
      await menuPending;
      await route.fallback();
    }, { times: 1 });
    await bell.click();
    const loading = page.locator('[data-sync-menu] .notification-loading');
    await loading.waitFor({ state: 'visible' });
    assert.equal(await page.locator('.notification-preview-empty').count(), 0);
    releaseMenu();
    await page.waitForFunction(() => Boolean(document.querySelector('[data-sync-region="notification-menu"] [data-sync-key]')));
    assert.equal(await loading.count(), 0);

    await open(author.page, '/announcements/new/');
    await author.page.locator('#id_title').fill(marker);
    await author.page.locator('#id_message').fill('Fixture announcement body');
    await author.page.locator('#workspace-content form button[type="submit"]').click();
    await author.page.waitForURL('**/announcements/');
    await page.locator('.language-quick-toggle').click();
    assert.equal(await page.locator('[data-sync-menu]').getAttribute('open'), '');
    const item = page.locator('[data-sync-region="notification-menu"]').getByText(marker, { exact: false });
    await item.waitFor();
    assert.match(await item.textContent(), /Nouvelle annonce/);
    const preview = page.locator('.notification-preview.is-unread').filter({ hasText: marker });
    assert.ok(await preview.locator('time[datetime]').isVisible());
    const summary = syncResponse(page, 'summary');
    await pulse(page);
    await summary;
    await page.waitForFunction(() => Boolean(document.querySelector('.notification-nav-count')));
    const repeat = syncResponse(page, 'notification-menu');
    await pulse(page);
    const conditional = await repeat;
    const tag = await conditional.request().headerValue('If-None-Match');
    assert.ok(tag, 'The browser should revalidate with an ETag');
    // WebKit may surface a revalidated fetch as 200. An API request exposes
    // the wire response without the browser cache layer.
    assert.ok(conditional.status() === 304 || (engine === 'webkit' && conditional.status() === 200));
    if (!bridge) {
      const wireResponse = await viewer.context.request.get(conditional.url(), {
        headers: {
          'If-None-Match': tag,
          'X-Orionex-Request': 'workspace',
          'X-Orionex-Shell': await conditional.request().headerValue('X-Orionex-Shell'),
        },
      });
      assert.equal(wireResponse.status(), 304);
      assert.match(wireResponse.headers()['cache-control'], /no-store/);
      assert.equal((await wireResponse.body()).length, 0);
    }
    assert.equal(await item.count(), 1);
    assert.equal(await page.locator('#first_name').inputValue(), 'Unsaved fixture');

    const thread = `/messages/${author.id}/`;
    await open(page, thread);
    await page.locator('#body').fill('Unsent draft');
    await open(author.page, `/messages/${viewer.id}/`);
    await author.page.locator('#body').fill(marker);
    await author.page.locator('#workspace-content form:not([data-background-post]) button[type="submit"]').click();
    await page.locator('[data-sync-region="conversation"]').getByText(marker, { exact: true }).waitFor();
    assert.equal(await page.locator('[data-sync-new-messages]').count(), 0);
    assert.equal(await page.locator('#body').inputValue(), 'Unsent draft');
    assert.equal(await page.locator('[data-sync-region="conversation"]').getByText(marker, { exact: true }).count(), 1);

    await page.evaluate(() => {
      Object.defineProperty(document, 'hidden', { configurable: true, value: true });
      document.dispatchEvent(new Event('visibilitychange'));
    });
    const hiddenCount = network.requests.length;
    await pause(800);
    assert.equal(network.requests.length, hiddenCount);
    const visible = syncResponse(page, 'conversation');
    await page.evaluate(() => { delete document.hidden; document.dispatchEvent(new Event('visibilitychange')); });
    await visible;

    await page.evaluate(() => {
      Object.defineProperty(navigator, 'onLine', { configurable: true, value: false });
      dispatchEvent(new Event('offline'));
    });
    await page.getByText('Hors ligne', { exact: true }).waitFor();
    const offlineCount = network.requests.length;
    await pulse(page);
    await pause(500);
    assert.equal(network.requests.length, offlineCount);
    const online = syncResponse(page, 'summary');
    await page.evaluate(() => { delete navigator.onLine; dispatchEvent(new Event('online')); });
    await online;
    await page.locator('[data-sync-connection]').waitFor({ state: 'hidden' });

    let release;
    let started;
    const holding = new Promise((resolve) => { started = resolve; });
    network.hold = () => new Promise((resolve) => { release = resolve; started(); });
    await pulse(page);
    await holding;
    await open(page, '/profile/');
    await page.locator('.profile-page').waitFor();
    network.hold = null;
    release();
    assert.equal(await page.evaluate(() => window.originalHeader === document.querySelector('.site-header')), true);
    assert.deepEqual(documents, []);
    assert.deepEqual(errors, []);

    await viewer.context.clearCookies({ name: 'sessionid' });
    await pulse(page);
    await page.waitForURL('**/login/?expired=1');
    assert.equal(await page.locator('#workspace-content').count(), 0);
    await viewer.context.close();
    await author.context.close();
    console.log(JSON.stringify({ engine, automaticMessages: true, notificationMenu: true, conditional304: true,
      browserConditionalStatus: conditional.status(),
      unsavedFields: true, frenchUpdates: true, hiddenAndOffline: true, reconnection: true,
      navigationDuringHeldRequest: true, expiredSession: true, workspaceDocuments: 0 }, null, 2));
  } finally {
    await browser.close();
    bridge?.stop();
  }
})().catch((error) => { console.error(error); process.exitCode = 1; });

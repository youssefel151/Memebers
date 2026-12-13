const assert = require('node:assert/strict');
const playwright = require('playwright');

const origin = new URL(process.env.ORIONEX_TEST_URL || 'http://127.0.0.1:8000');
const { ORIONEX_TEST_MEMBER: member, ORIONEX_TEST_PASSWORD: password } = process.env;
const engine = process.env.ORIONEX_BROWSER_ENGINE || 'chromium';
const bridge = process.env.ORIONEX_BROWSER_BRIDGE && require(process.env.ORIONEX_BROWSER_BRIDGE)(Number(origin.port));
const conversation = process.env.ORIONEX_TEST_CONVERSATION || '/messages/3/';

async function route(page, pathname, selector) {
  await Promise.all([page.waitForURL((url) => url.pathname === pathname), page.locator(selector).tap()]);
  await page.waitForFunction(() => document.querySelector('#main-content').getAttribute('aria-busy') !== 'true');
}

async function check(browser, device, viewport) {
  const context = await browser.newContext({ ...playwright.devices[device], viewport, reducedMotion: 'reduce', serviceWorkers: 'block',
    ...(engine === 'firefox' && { isMobile: false }) });
  try {
    if (bridge) await context.route('**/*', (request) => new URL(request.request().url()).origin === origin.origin
      ? bridge.dispatch(context, request) : request.abort());
    const page = await context.newPage();
    await page.goto(new URL('/login/', origin).href);
    await page.locator('#id_username').fill(member);
    await page.locator('#id_password').fill(password);
    await Promise.all([page.waitForURL('**/home/'), page.locator('form[data-workspace-login] button[type=submit]').tap()]);
    await page.locator('.mission-page').waitFor();
    let documents = 0;
    page.on('request', (request) => { if (request.resourceType() === 'document') documents++; });

    const dimensions = () => page.evaluate(() => ({
      documentWidth: document.documentElement.scrollWidth,
      viewport: document.documentElement.clientWidth,
      notificationTarget: document.querySelector('.notification-nav-button').getBoundingClientRect().width,
    }));
    const measured = await dimensions();
    assert.equal(measured.documentWidth, measured.viewport);
    assert.equal(measured.viewport, viewport.width);
    assert.ok(measured.notificationTarget >= 44, `Notification target: ${JSON.stringify(measured)}`);
    const bell = page.locator('.notification-nav-button');
    const header = page.locator('.workspace-topbar');
    assert.ok(await header.locator('.brand-wordmark').isVisible());
    for (const selector of ['.theme-toggle', '.language-quick-toggle', '.mobile-menu-toggle']) {
      assert.equal(await header.locator(selector).isVisible(), false, selector);
    }
    await bell.tap();
    const panel = page.locator('.workspace-notification-panel');
    await panel.waitFor();
    const dock = page.getByRole('navigation', { name: 'Quick navigation' });
    const dockBounds = await dock.boundingBox();
    const panelBounds = await panel.boundingBox();
    assert.ok(panelBounds.x >= 0 && panelBounds.x + panelBounds.width <= viewport.width);
    assert.ok(panelBounds.y + panelBounds.height < dockBounds.y);
    assert.match(await panel.evaluate((node) => getComputedStyle(node).backgroundColor), /^rgb\(/);
    assert.ok(await panel.getByRole('link', { name: 'View all notifications' }).isVisible());
    await bell.tap();
    await panel.waitFor({ state: 'hidden' });
    assert.equal(await dock.getByRole('link', { name: 'Home' }).getAttribute('aria-current'), 'page');
    assert.ok(dockBounds.x > 0 && dockBounds.x + dockBounds.width < viewport.width);
    assert.ok(dockBounds.y + dockBounds.height < viewport.height);
    const inset = await dock.evaluate((nav) => {
      document.body.style.setProperty('--workspace-left', '18px');
      const left = nav.getBoundingClientRect().left;
      document.body.style.removeProperty('--workspace-left');
      return left;
    });
    assert.equal(inset, 18);
    await page.evaluate(() => {
      window.orionexSync.applyCounts({ messages: 0 });
      window.orionexSync.applyCounts({ messages: 2 });
    });
    const badge = dock.getByRole('link', { name: /^Messages/ }).locator('> .mobile-nav-badge');
    assert.equal(await badge.textContent(), '2');
    assert.ok(await badge.isVisible());
    const more = page.locator('.mobile-bottom-more');
    await more.tap();
    assert.equal(await more.getAttribute('aria-expanded'), 'true');
    const drawer = page.locator('#workspace-sidebar');
    assert.ok(await drawer.evaluate((node) =>
      node === document.activeElement && getComputedStyle(node).outlineStyle === 'none'));
    assert.equal(await page.locator('.workspace-main').evaluate((node) => node.inert), true);
    assert.equal(await page.evaluate(() => getComputedStyle(document.documentElement).overflow), 'hidden');
    assert.equal(await page.locator('.pref-theme').evaluate((node) => node.getBoundingClientRect().height), 44);
    const language = page.locator('#workspace-sidebar [data-workspace-language-toggle]');
    await language.tap();
    await page.waitForFunction(() => document.documentElement.lang === 'fr');
    await language.tap();
    await page.waitForFunction(() => document.documentElement.lang === 'en');
    await page.keyboard.press('Escape');
    assert.equal(await more.evaluate((node) => node === document.activeElement), true);
    await page.keyboard.press('Enter');
    const firstLink = drawer.locator('.workspace-nav a').first();
    assert.ok(await firstLink.evaluate((node) =>
      node === document.activeElement && node.matches(':focus-visible') && getComputedStyle(node).outlineStyle !== 'none'));
    await page.keyboard.press('Escape');
    assert.equal(await more.evaluate((node) => node === document.activeElement), true);

    await route(page, '/profile/', '.mobile-bottom-nav a[href="/profile/"]');
    const pass = page.locator('.profile-qr-panel button');
    await pass.tap();
    const dialog = page.locator('dialog.qr-zoom[open]');
    await dialog.waitFor();
    assert.equal(await dialog.evaluate((node) => node.contains(document.activeElement)), true);
    assert.equal(await page.evaluate(() => getComputedStyle(document.documentElement).overflow), 'hidden');
    await page.keyboard.press('Escape');
    await dialog.waitFor({ state: 'hidden' });
    assert.equal(await pass.evaluate((node) => document.activeElement === node), true);

    await page.evaluate(() => window.scrollTo({ top: document.documentElement.scrollHeight, behavior: 'instant' }));
    await header.locator('.orbital-bar').waitFor();
    await page.waitForFunction(() => window.scrollY > 28);
    const scrollPosition = await page.evaluate(() => window.scrollY);
    const bar = header.locator('.orbital-bar');
    const headerTop = (await bar.boundingBox()).y;
    await more.tap();
    assert.equal(await more.getAttribute('aria-expanded'), 'true');
    assert.ok(await bar.evaluate((node) => {
      const bounds = node.getBoundingClientRect();
      const backdrop = document.querySelector('.workspace-backdrop');
      return backdrop.getBoundingClientRect().top === 0 &&
        document.elementFromPoint(bounds.x + bounds.width / 2, bounds.y + bounds.height / 2) === backdrop;
    }));
    const theme = drawer.locator('.pref-theme');
    const wasDark = await page.evaluate(() => document.documentElement.dataset.theme === 'dark');
    for (const dark of [!wasDark, wasDark]) {
      await theme.tap();
      assert.equal(await page.evaluate(() => document.documentElement.dataset.theme === 'dark'), dark);
      assert.equal(await more.getAttribute('aria-expanded'), 'true');
      assert.equal((await bar.boundingBox()).y, headerTop);
    }
    await page.keyboard.press('Escape');
    assert.equal(await more.getAttribute('aria-expanded'), 'false');
    assert.equal((await bar.boundingBox()).y, headerTop);
    assert.equal(await page.evaluate(() => window.scrollY), scrollPosition);

    await route(page, '/messages/', '.mobile-bottom-nav a[href="/messages/"]');
    await route(page, conversation, `#workspace-content a[href="${conversation}"]`);
    const composer = page.locator('.conversation-composer textarea');
    await composer.fill('Draft kept in this tab');
    await page.evaluate(() => {
      const height = visualViewport.height;
      Object.defineProperty(visualViewport, 'height', { configurable: true, value: height - 260 });
      visualViewport.dispatchEvent(new Event('resize'));
    });
    await page.locator('[data-workspace-keyboard]').waitFor();
    assert.equal(await page.locator('.mobile-bottom-nav').evaluate((node) => getComputedStyle(node).visibility), 'hidden');
    assert.ok(Number.parseFloat(await composer.evaluate((node) => getComputedStyle(node).fontSize)) >= 16);
    await page.evaluate(() => {
      delete visualViewport.height;
      visualViewport.dispatchEvent(new Event('resize'));
    });
    await page.locator('[data-workspace-keyboard]').waitFor({ state: 'detached' });
    await route(page, '/profile/', '.mobile-bottom-nav a[href="/profile/"]');
    await route(page, '/messages/', '.mobile-bottom-nav a[href="/messages/"]');
    await route(page, conversation, `#workspace-content a[href="${conversation}"]`);
    assert.equal(await composer.inputValue(), 'Draft kept in this tab');
    assert.equal(await page.evaluate(() => JSON.stringify(localStorage).includes('Draft kept in this tab')), false);

    const rejected = await page.evaluate(() => {
      const fragment = document.createDocumentFragment();
      fragment.append(document.createElement('iframe'));
      try { window.orionexRequests.validateMarkup(fragment); return false; }
      catch { return true; }
    });
    assert.equal(rejected, true);
    assert.equal(documents, 0);
    return { device, viewport, documents, touch: true, mockedKeyboard: true, inMemoryDraft: true, drawerAndDialog: true, language: true };
  } finally {
    await context.close();
  }
}

async function main() {
  const browser = await playwright[engine].launch({ executablePath: process.env.ORIONEX_BROWSER_EXECUTABLE });
  try {
    const small = await check(browser, 'iPhone 13', { width: 320, height: 568 });
    const large = await check(browser, 'Pixel 7', { width: 412, height: 915 });
    console.log(JSON.stringify({ engine, version: browser.version(), small, large }, null, 2));
  } finally {
    await browser.close();
  }
}

main().catch((error) => { console.error(error); process.exitCode = 1; }).finally(() => bridge?.stop());

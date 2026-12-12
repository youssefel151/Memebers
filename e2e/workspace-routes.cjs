// Run against an isolated fixture server. See RELEASE_RUNBOOK.md.
const assert = require('node:assert/strict');
const playwright = require('playwright');

const origin = new URL(process.env.ORIONEX_TEST_URL || 'http://127.0.0.1:8000');
const engine = process.env.ORIONEX_BROWSER_ENGINE || 'chromium';
const { ORIONEX_TEST_MEMBER: member, ORIONEX_TEST_ADMIN: admin, ORIONEX_TEST_PASSWORD: password } = process.env;
assert.ok(['127.0.0.1', 'localhost'].includes(origin.hostname) && member && admin && password);

const shared = [
  '/home/', '/profile/', '/settings/', '/password/', '/directory/', '/messages/', '/messages/3/',
  '/activities/', '/events/1/', '/events/2/feedback/', '/projects/', '/projects/1/', '/tasks/',
  '/calendar/', '/notifications/', '/resources/',
];
const management = [
  '/manage/', '/events/', '/events/new/', '/events/1/edit/', '/events/1/delete/', '/events/1/report/',
  '/event-feedback/', '/members/', '/members/add/', '/members/1/remove/', '/responsibilities/',
  '/responsibilities/1/delete/', '/guests/', '/announcements/', '/announcements/new/',
  '/announcements/1/edit/', '/announcements/1/delete/', '/scan/', '/resources/new/',
  '/resources/1/edit/', '/resources/1/delete/', '/applications/', '/analytics/', '/budget/', '/projects/1/edit/',
];
const profiles = [
  [320, 568], [375, 667], [390, 844], [412, 915], [768, 1024], [834, 1194],
  [1024, 768], [1280, 900], [1440, 900], [667, 375],
];

async function openPage(context) {
  await context.route('**/*', (route) => new URL(route.request().url()).origin === origin.origin
    ? route.continue() : route.abort());
  return context.newPage();
}

async function signIn(browser, username) {
  const context = await browser.newContext({ serviceWorkers: 'block' });
  try {
    const page = await openPage(context);
    await page.goto(new URL('/login/', origin).href);
    await page.locator('#id_username').fill(username);
    await page.locator('#id_password').fill(password);
    await Promise.all([page.waitForURL('**/home/'), page.locator('[data-workspace-login] button[type=submit]').click()]);
    await page.locator('.mission-page').waitFor();
    return await context.storageState();
  } finally {
    await context.close();
  }
}

async function openRoute(page, pathname) {
  await page.evaluate((path) => {
    const link = document.createElement('a');
    link.href = path;
    document.querySelector('#workspace-content').append(link);
    link.click();
    link.remove();
  }, pathname);
  await page.waitForURL((url) => url.pathname + url.search === pathname);
  await page.waitForFunction(() => document.querySelector('#main-content').getAttribute('aria-busy') === 'false');
}

async function sweep(browser, storageState, role, width, height) {
  const context = await browser.newContext({
    storageState, viewport: { width, height }, hasTouch: width <= 834, reducedMotion: 'reduce', serviceWorkers: 'block',
    isMobile: engine !== 'firefox' && width <= 834,
  });
  try {
    const page = await openPage(context);
    await page.goto(new URL('/home/', origin).href);
    const header = await page.locator('.site-header').elementHandle();
    const errors = [];
    let documents = 0;
    page.on('pageerror', (error) => errors.push(error.message));
    page.on('request', (request) => { if (request.resourceType() === 'document') documents++; });
    if (width === 375) {
      await page.locator('.mobile-bottom-more').click();
      await page.locator('#workspace-sidebar [data-workspace-language-toggle]').click();
      await page.keyboard.press('Escape');
    } else if (width === 667) {
      await page.locator('.language-quick-toggle').click();
    }
    if (width === 375 || width === 667) {
      assert.equal(await page.locator('html').getAttribute('lang'), 'fr');
    }
    const routes = role === 'admin' ? [...shared, ...management] : shared;
    for (const path of routes) {
      if (path !== '/home/') await openRoute(page, path);
      const state = await page.evaluate((initialHeader) => ({
        shell: initialHeader.isSameNode(document.querySelector('.site-header')),
        width: document.documentElement.scrollWidth,
        viewport: document.documentElement.clientWidth,
      }), header);
      assert.ok(state.shell, `${role} ${width}px ${path} replaced the shell`);
      assert.ok(state.width <= state.viewport + 1, `${role} ${width}px ${path} overflows by ${state.width - state.viewport}px`);
    }
    if (width === 1280) {
      for (const path of ['/directory/?q=Amal', '/activities/?page=2', '/resources/?q=guide']) {
        await openRoute(page, path);
        assert.equal(await page.locator('h1').count(), 1);
      }
      await page.goBack();
      await page.waitForURL('**/activities/?page=2');
      await page.goForward();
      await page.waitForURL('**/resources/?q=guide');
    }
    assert.equal(documents, 0);
    assert.deepEqual(errors, []);
    return { width, height, role, routes: routes.length, documents, overflow: false };
  } finally {
    await context.close();
  }
}

async function main() {
  const browser = await playwright[engine].launch({ executablePath: process.env.ORIONEX_BROWSER_EXECUTABLE });
  try {
    console.log(JSON.stringify({ engine, version: browser.version() }));
    const selected = process.env.ORIONEX_TEST_WIDTHS?.split(',').map(Number);
    for (const [role, account] of [['member', member], ['admin', admin]]) {
      const state = await signIn(browser, account);
      for (const [width, height] of profiles) {
        if (!selected || selected.includes(width)) console.log(JSON.stringify(await sweep(browser, state, role, width, height)));
      }
    }
  } finally {
    await browser.close();
  }
}

main().catch((error) => { console.error(error); process.exitCode = 1; });

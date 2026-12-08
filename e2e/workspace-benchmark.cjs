// Chromium benchmark for a local fixture instance. See workspace-forms.cjs for the fixture variables.
const assert = require('node:assert/strict');
const { chromium } = require('playwright');

const origin = new URL(process.env.ORIONEX_TEST_URL || 'http://127.0.0.1:8000');
const { ORIONEX_TEST_MEMBER: username, ORIONEX_TEST_PASSWORD: password } = process.env;
assert.ok(['127.0.0.1', 'localhost'].includes(origin.hostname) && username && password);
const bridge = process.env.ORIONEX_BROWSER_BRIDGE && require(process.env.ORIONEX_BROWSER_BRIDGE)(Number(origin.port));
const median = (values) => [...values].sort((a, b) => a - b)[Math.floor(values.length / 2)];

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.ORIONEX_BROWSER_EXECUTABLE });
  try {
    const context = await browser.newContext({ reducedMotion: 'no-preference', serviceWorkers: 'block' });
    await context.route('**/*', async (route) => {
      if (new URL(route.request().url()).origin !== origin.origin) return route.abort();
      try {
        if (bridge) await bridge.dispatch(context, route);
        else await route.continue();
      } catch { await route.abort().catch(() => {}); }
    });
    const page = await context.newPage();
    const cdp = await context.newCDPSession(page);
    await cdp.send('Performance.enable');
    const requests = { initial: 0, login: 0, navigation: 0, form: 0, memory: 0, background: 0, workspaceDocuments: 0 };
    let stage = 'initial';
    page.on('request', (request) => {
      const url = new URL(request.url());
      if (url.origin !== origin.origin) return;
      if (url.pathname === '/workspace/sync/') requests.background++;
      else requests[stage]++;
      if (['navigation', 'form', 'memory'].includes(stage) && request.resourceType() === 'document') requests.workspaceDocuments++;
    });
    const login = [], initial = [], navigation = [], form = [];
    for (let index = 0; index < 3; index++) {
      await context.clearCookies();
      stage = 'initial';
      await page.goto(new URL('/login/', origin).href);
      initial.push(await page.evaluate(() => Math.round(performance.getEntriesByType('navigation')[0].domContentLoadedEventEnd)));
      await page.locator('#id_username').fill(username);
      await page.locator('#id_password').fill(password);
      stage = 'login';
      const start = performance.now();
      await Promise.all([page.waitForURL('**/home/'), page.locator('button[type="submit"]').click()]);
      await page.locator('.mission-page').waitFor();
      login.push(Math.round(performance.now() - start));
      stage = 'navigation';
      await page.locator('#workspace-sidebar nav a[href="/settings/"]').click();
      await page.locator('#phone').fill('21212' + index);
      const old = await page.locator('#phone').elementHandle();
      stage = 'form';
      const save = performance.now();
      await page.locator('#workspace-content form button[type="submit"]').click();
      await page.waitForFunction((field) => !field.isConnected, old);
      await old.dispose();
      assert.equal(await page.locator('#phone').inputValue(), '21212' + index);
      form.push(Math.round(performance.now() - save));
    }

    const scriptTime = async () => (await cdp.send('Performance.getMetrics')).metrics.find(({ name }) => name === 'ScriptDuration').value;
    const dom = async () => {
      await cdp.send('HeapProfiler.collectGarbage');
      return cdp.send('Memory.getDOMCounters');
    };
    const open = async (path, selector) => {
      await page.locator(`#workspace-sidebar nav a[href="${path}"]`).click();
      await page.locator(selector).waitFor();
    };
    stage = 'navigation';
    await open('/home/', '.mission-page');
    const scriptBefore = await scriptTime();
    for (let index = 0; index < 9; index++) {
      const start = performance.now();
      await open('/profile/', '.profile-page');
      navigation.push(Math.round(performance.now() - start));
      await open('/home/', '.mission-page');
    }
    const navigationScriptMs = Math.round((await scriptTime() - scriptBefore) * 1000);
    const memoryBefore = await dom();
    stage = 'memory';
    for (let index = 0; index < 25; index++) {
      await open('/profile/', '.profile-page');
      await open('/home/', '.mission-page');
    }
    const memoryAfter = await dom();
    assert.equal(requests.workspaceDocuments, 0);
    console.log(JSON.stringify({ initial, login, navigation, form, medians_ms: {
      initial: median(initial), login: median(login), navigation: median(navigation), form: median(form),
    }, navigationScriptMs, requests, memoryBefore, memoryAfter, memoryNavigations: 50 }, null, 2));
  } finally {
    await browser.close();
    bridge?.stop();
  }
})().catch((error) => { console.error(error); process.exitCode = 1; });

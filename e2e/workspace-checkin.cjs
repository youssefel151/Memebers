// Browser scanner UI with a stubbed decoder and real Django attendance writes.
const assert = require('node:assert/strict');
const { chromium } = require('playwright');

const origin = new URL(process.env.ORIONEX_TEST_URL || 'http://127.0.0.1:8000');
const { ORIONEX_TEST_ADMIN: admin, ORIONEX_TEST_PASSWORD: password } = process.env;
assert.ok(['127.0.0.1', 'localhost'].includes(origin.hostname) && admin && password);

async function main() {
  const browser = await chromium.launch({ executablePath: process.env.ORIONEX_BROWSER_EXECUTABLE });
  try {
    const context = await browser.newContext({ serviceWorkers: 'block' });
    let fail = false;
    let requests = 0;
    await context.route('**/*', (route) => {
      const url = new URL(route.request().url());
      if (url.origin !== origin.origin) return route.abort();
      if (url.pathname === '/scan/mark/') {
        requests++;
        if (fail) return route.abort('internetdisconnected');
      }
      return route.continue();
    });
    await context.addInitScript(() => {
      const append = HTMLHeadElement.prototype.append;
      HTMLHeadElement.prototype.append = function (...nodes) {
        const script = nodes.find((node) => node instanceof HTMLScriptElement && node.src.includes('html5-qrcode@'));
        if (!script) return append.apply(this, nodes);
        window.Html5QrcodeScanner = class {
          render(onScan) { window.fixtureScan = onScan; }
          async clear() { delete window.fixtureScan; }
        };
        queueMicrotask(() => script.onload());
      };
    });
    const page = await context.newPage();
    await page.goto(new URL('/login/', origin).href);
    await page.locator('#id_username').fill(admin);
    await page.locator('#id_password').fill(password);
    await Promise.all([page.waitForURL('**/home/'), page.locator('[data-workspace-login] button[type=submit]').click()]);
    await page.locator('#workspace-sidebar nav a[href="/profile/"]').click();
    const src = await page.locator('.profile-qr-panel img').getAttribute('src');
    const token = src.split('/')[2];
    await page.locator('#workspace-sidebar nav a[href="/scan/"]').click();
    await page.waitForFunction(() => typeof window.fixtureScan === 'function');
    const decode = (value) => page.evaluate((code) => window.fixtureScan(code), value);
    const status = page.locator('#result');
    fail = true;
    await decode(token);
    await status.filter({ hasText: 'Connection error' }).waitFor();
    await page.waitForTimeout(2300);
    assert.equal(requests, 1);
    fail = false;
    await decode('invalid');
    await status.filter({ hasText: 'Unknown QR code or event' }).waitFor();
    await page.waitForTimeout(2300);
    await decode(token);
    await page.locator('#result.status-ok').waitFor();
    await page.waitForTimeout(2300);
    await decode(token);
    await page.locator('#result.status-already').waitFor();
    assert.equal(requests, 4);
    await page.locator('#workspace-sidebar nav a[href="/home/"]').click();
    await page.waitForFunction(() => typeof window.fixtureScan === 'undefined');
    console.log(JSON.stringify({ decoder: 'stub', postedRequests: requests, interrupted: true, invalid: true,
      confirmed: true, duplicatePrevented: true, scannerDisposed: true }));
  } finally {
    await browser.close();
  }
}

main().catch((error) => { console.error(error); process.exitCode = 1; });

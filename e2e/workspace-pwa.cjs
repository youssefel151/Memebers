// Real service worker on loopback. Camera decoding is exercised elsewhere.
const assert = require('node:assert/strict');
const http = require('node:http');
const playwright = require('playwright');

const upstream = new URL(process.env.ORIONEX_TEST_URL || 'http://127.0.0.1:8000');
const engine = process.env.ORIONEX_BROWSER_ENGINE || 'chromium';
const { ORIONEX_TEST_MEMBER: member, ORIONEX_TEST_PASSWORD: password } = process.env;
assert.ok(upstream.protocol === 'http:' && ['127.0.0.1', 'localhost'].includes(upstream.hostname) && member && password);

async function main() {
  const browser = await playwright[engine].launch({ executablePath: process.env.ORIONEX_BROWSER_EXECUTABLE });
  let offline = false;
  // Firefox's emulated offline flag can reject a reload before its worker
  // receives the event. A reset on a loopback TCP connection exercises fetch.
  const proxy = engine === 'firefox' && http.createServer((request, response) => {
    if (offline) { request.socket.destroy(); return; }
    const target = http.request({
      hostname: upstream.hostname, port: upstream.port, path: request.url,
      headers: request.headers, method: request.method,
    }, (incoming) => {
      response.writeHead(incoming.statusCode, incoming.headers);
      incoming.pipe(response);
    });
    target.on('error', () => response.destroy());
    request.pipe(target);
  });
  try {
    if (proxy) {
      await new Promise((resolve, reject) => {
        proxy.once('error', reject);
        proxy.listen(0, '127.0.0.1', resolve);
      });
    }
    const origin = proxy ? new URL(`http://127.0.0.1:${proxy.address().port}`) : upstream;
    const context = await browser.newContext();
    const page = await context.newPage();
    page.setDefaultTimeout(12000);
    await context.route('**/*', (route) => new URL(route.request().url()).origin === origin.origin
      ? route.continue() : route.abort());
    await page.goto(new URL('/offline/', origin).href);
    await page.evaluate(async () => {
      await caches.open('orionex-v2-pass');
      await caches.open('orionex-v3-static');
    });
    await page.goto(new URL('/login/', origin).href);
    await page.waitForFunction(() => navigator.serviceWorker.controller !== null);
    const manifest = await (await context.request.get(new URL('/manifest.webmanifest', origin).href)).json();
    assert.equal(manifest.short_name, 'Orionex');
    assert.equal(manifest.id, '/home/');
    assert.equal(manifest.start_url, '/home/');
    assert.equal(manifest.scope, '/');
    assert.equal(manifest.display, 'standalone');
    assert.ok(/^#[a-f\d]{6}$/i.test(manifest.theme_color));
    for (const icon of manifest.icons) {
      assert.match(icon.type, /image\/png/);
      const size = await page.evaluate(async (url) => {
        const image = new Image();
        image.src = url;
        await image.decode();
        return `${image.naturalWidth}x${image.naturalHeight}`;
      }, icon.src);
      assert.equal(size, icon.sizes);
    }
    const appleIcon = await page.locator('link[rel="apple-touch-icon"]').getAttribute('href');
    assert.ok((await context.request.get(new URL(appleIcon, origin).href)).ok());
    let installability;
    if (engine === 'chromium') {
      const cdp = await context.newCDPSession(page);
      installability = (await cdp.send('Page.getInstallabilityErrors')).installabilityErrors;
      await cdp.detach();
    }
    assert.deepEqual(await page.evaluate(() => caches.keys()), ['orionex-v4-static']);
    await page.locator('#id_username').fill(member);
    await page.locator('#id_password').fill(password);
    await Promise.all([page.waitForURL('**/home/'), page.locator('[data-workspace-login] button[type=submit]').click()]);
    await page.locator('#workspace-sidebar nav a[href="/profile/"]').click();
    const image = page.locator('.profile-qr-panel img');
    await image.evaluate((node) => node.decode());
    assert.deepEqual(await page.evaluate(async () => (await (await caches.open('orionex-v4-static')).keys())
      .map((request) => new URL(request.url).pathname).filter((path) => !path.startsWith('/static/'))), ['/offline/']);
    offline = true;
    if (!proxy) await context.setOffline(true);
    await page.reload({ waitUntil: 'domcontentloaded' });
    assert.match(await page.locator('h1').textContent(), /offline/i);
    assert.equal(await page.locator('#workspace-content, .profile-qr-panel').count(), 0);
    offline = false;
    if (!proxy) await context.setOffline(false);
    await page.locator('#retry').click();
    await page.locator('.profile-page').waitFor();
    console.log(JSON.stringify({ engine, version: browser.version(), installability, worker: true,
      network: proxy ? 'loopback TCP reset' : 'browser offline emulation',
      legacyCachesRemoved: true, protectedPassUncached: true, reconnect: true }));
  } finally {
    await browser.close();
    if (proxy) proxy.close();
  }
}

main().catch((error) => { console.error(error); process.exitCode = 1; });

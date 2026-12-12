// Screen structure and optional axe-core QA on an isolated local fixture.
const assert = require('node:assert/strict');
const { resolve } = require('node:path');
const { chromium } = require('playwright');

const origin = new URL(process.env.ORIONEX_TEST_URL || 'http://127.0.0.1:8000');
const { ORIONEX_TEST_MEMBER: member, ORIONEX_TEST_ADMIN: admin, ORIONEX_TEST_PASSWORD: password, ORIONEX_AXE_PATH: axe } = process.env;
assert.ok(['127.0.0.1', 'localhost'].includes(origin.hostname) && member && admin && password);

async function main() {
  const browser = await chromium.launch({ executablePath: process.env.ORIONEX_BROWSER_EXECUTABLE });
  try {
    const context = await browser.newContext({ serviceWorkers: 'block', reducedMotion: 'reduce', bypassCSP: Boolean(axe) });
    await context.route('**/*', (route) => new URL(route.request().url()).origin === origin.origin
      ? route.continue() : route.abort());
    const page = await context.newPage();
    const go = async (path) => {
      const response = await page.goto(new URL(path, origin).href);
      assert.ok(response.ok(), `${path} returned ${response.status()}`);
    };
    const scan = async (label) => {
      assert.equal(await page.getByRole('heading', { level: 1 }).count(), 1, label);
      if (axe) {
        await page.addScriptTag({ path: resolve(axe) });
        const violations = await page.evaluate(async () => (await window.axe.run('#workspace-content', {
          runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'] },
        })).violations.map(({ id, impact, nodes }) => ({ id, impact, targets: nodes.map((node) => node.target) })));
        console.log(JSON.stringify({ label, violations }));
      }
    };
    const signIn = async (account) => {
      await context.clearCookies();
      await go('/login/');
      await page.getByLabel('Email', { exact: true }).fill(account);
      await page.locator('#id_password').fill(password);
      await Promise.all([page.waitForURL('**/home/'), page.locator('[data-workspace-login] button[type=submit]').click()]);
    };
    for (const path of ['/', '/apply/', '/privacy/', '/admin/login/']) {
      await go(path);
      assert.equal(await page.locator('#workspace-content').count(), 0);
    }
    await signIn(member);
    await scan('member dashboard');
    await go('/profile/');
    await scan('member profile');
    const pass = page.getByRole('button', { name: 'Enlarge member QR code' });
    await pass.focus();
    await page.keyboard.press('Enter');
    const dialog = page.getByRole('dialog');
    await dialog.waitFor();
    await page.keyboard.press('Tab');
    assert.equal(await dialog.evaluate((node) => node.contains(document.activeElement) || document.activeElement === document.body), true);
    await page.keyboard.press('Escape');
    await dialog.waitFor({ state: 'hidden' });
    assert.equal(await pass.evaluate((node) => document.activeElement === node), true);
    await go('/settings/');
    await scan('member settings');
    await page.locator('.language-quick-toggle').click();
    assert.match(await page.locator('h1').textContent(), /Paramètres/i);
    await page.locator('.language-quick-toggle').click();
    await page.setViewportSize({ width: 640, height: 480 });
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth === document.documentElement.clientWidth), true);
    await page.setViewportSize({ width: 1280, height: 900 });
    await signIn(admin);
    await go('/members/');
    await scan('administrator roster');
    await go('/analytics/');
    await scan('administrator analytics');
    await go('/manage/live/');
    assert.equal(await page.locator('#workspace-content').count(), 0);
    await go('/admin/');
    assert.equal(await page.locator('#workspace-content').count(), 0);
    console.log(JSON.stringify({ keyboardDialog: true, french: true, narrowReflow: true,
      publicWebsite: true, liveManagement: true, djangoAdmin: true, axe: Boolean(axe) }));
  } finally {
    await browser.close();
  }
}

main().catch((error) => { console.error(error); process.exitCode = 1; });

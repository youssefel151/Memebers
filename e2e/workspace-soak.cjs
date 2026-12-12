// Quiet-conversation soak over actual loopback HTTP with Chromium.
const assert = require('node:assert/strict');
const { chromium } = require('playwright');

const origin = new URL(process.env.ORIONEX_TEST_URL || 'http://127.0.0.1:8000');
const { ORIONEX_TEST_MEMBER: member, ORIONEX_TEST_PASSWORD: password } = process.env;
const seconds = Number(process.env.ORIONEX_TEST_SOAK_SECONDS || 90);
assert.ok(['127.0.0.1', 'localhost'].includes(origin.hostname) && member && password && seconds >= 45);

async function main() {
  const browser = await chromium.launch({ executablePath: process.env.ORIONEX_BROWSER_EXECUTABLE });
  try {
    const context = await browser.newContext({ serviceWorkers: 'block' });
    await context.route('**/*', (route) => new URL(route.request().url()).origin === origin.origin
      ? route.continue() : route.abort());
    const page = await context.newPage();
    await page.goto(new URL('/login/', origin).href);
    await page.locator('#id_username').fill(member);
    await page.locator('#id_password').fill(password);
    await Promise.all([page.waitForURL('**/home/'), page.locator('[data-workspace-login] button[type=submit]').click()]);
    await page.locator('#workspace-sidebar nav a[href="/messages/"]').click();
    await page.locator('#workspace-content a[href="/messages/3/"]').click();
    await page.locator('.conversation-composer textarea').fill('Synthetic soak draft');
    const pending = new Set();
    const counts = {};
    const conversationTimes = [];
    let maxConcurrent = 0;
    page.on('request', (request) => {
      const url = new URL(request.url());
      if (url.pathname !== '/workspace/sync/') return;
      const topic = url.searchParams.get('topic');
      counts[topic] = (counts[topic] || 0) + 1;
      if (topic === 'conversation') conversationTimes.push(performance.now());
      pending.add(request);
      maxConcurrent = Math.max(maxConcurrent, pending.size);
    });
    page.on('requestfinished', (request) => pending.delete(request));
    page.on('requestfailed', (request) => pending.delete(request));
    await page.waitForTimeout(seconds * 1000);
    assert.equal(maxConcurrent, 1);
    assert.ok(counts.summary >= 1 && conversationTimes.length >= 4);
    const intervals = conversationTimes.slice(1).map((start, index) => Math.round(start - conversationTimes[index]));
    assert.ok(intervals.some((interval) => interval >= 7500), 'Quiet conversation cadence did not back off');
    assert.equal(await page.locator('.conversation-composer textarea').inputValue(), 'Synthetic soak draft');
    await page.locator('#workspace-sidebar nav a[href="/profile/"]').click();
    await page.locator('#workspace-content form[action="/logout/"] button').click();
    await page.waitForURL('**/login/');
    const before = JSON.stringify(counts);
    await page.waitForTimeout(1000);
    assert.equal(JSON.stringify(counts), before);
    assert.equal(await page.locator('#workspace-content').count(), 0);
    console.log(JSON.stringify({ seconds, counts, maxConcurrent, intervals, retainedDraft: true, logoutClean: true }));
  } finally {
    await browser.close();
  }
}

main().catch((error) => { console.error(error); process.exitCode = 1; });

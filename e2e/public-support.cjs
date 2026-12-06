const { createHash } = require('node:crypto');
const { test: base, expect } = require('@playwright/test');

const test = base.extend({
  publicSetup: [async ({ context }, use, info) => {
    const id = createHash('sha256').update(info.testId).digest();
    await context.setExtraHTTPHeaders({ 'X-Orionex-E2E-Client': `10.${id[0]}.${id[1]}.${id[2]}` });
    await context.route('https://fonts.googleapis.com/**', (route) => route.fulfill({
      contentType: 'text/css',
      body: '/* Synthetic browser test font response */',
    }));
    await use();
  }, { auto: true }],
});

const fixtures = require('./fixtures.json');
const member = fixtures.accounts.find((account) => !account.admin);

async function data(request, email = '') {
  const response = await request.get('/__e2e__/observations/', { params: { email } });
  expect(response.ok()).toBe(true);
  return response.json();
}

async function submit(page, label) {
  await page.getByRole('button', { name: label, exact: true }).click();
}

async function follow(page, link, destination) {
  const finalURL = new URL(destination, page.url()).href;
  await link.click();
  await expect(page).toHaveURL(finalURL);
}

async function login(page, credentials = member) {
  await page.getByLabel('Email', { exact: true }).fill(credentials.email);
  await page.getByLabel('Password', { exact: true }).fill(credentials.password);
  await submit(page, 'Sign in');
}

module.exports = { data, expect, fixtures, follow, login, member, submit, test };

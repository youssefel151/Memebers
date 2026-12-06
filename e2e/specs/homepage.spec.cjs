const { test, expect } = require('@playwright/test');
const fixtures = require('../fixtures.json');

test('public homepage loads and shows the synthetic event', async ({ page }) => {
  const response = await page.goto('/');
  expect(response.status()).toBe(200);
  await expect(page).toHaveTitle(/Orionex community/i);
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(/Meet\. Learn\.\s*Build together\./);
  await expect(page.getByRole('link', { name: 'Apply to join' })).toHaveAttribute('href', '/apply/');
  await expect(page.getByRole('heading', { name: fixtures.eventTitle })).toBeVisible();
});

test('synthetic member can sign in to the local workspace', async ({ page }) => {
  const member = fixtures.accounts.find((account) => !account.admin);
  await page.goto('/login/');
  await page.getByLabel('Email', { exact: true }).fill(member.email);
  await page.getByLabel('Password', { exact: true }).fill(member.password);
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(page).toHaveURL(/\/home\/$/);

  await page.goto('/profile/');
  await expect(page.getByRole('heading', { name: `${member.firstName} ${member.lastName}` })).toBeVisible();
});

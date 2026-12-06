const { data, expect, fixtures, login, member, submit, test } = require('../public-support.cjs');

test('PUB-41 Expired reset token is rejected before the password form is shown', async ({ browserName, page, request }) => {
  const response = await request.get('/__e2e__/expired-reset/', { params: { email: `reset-${browserName}@orionex.example.test` } });
  expect(response.ok()).toBe(true);
  const { path } = await response.json();
  await page.goto(path);
  await expect(page.getByText(/password link is invalid or expired/)).toBeVisible();
  await expect(page.getByRole('button', { name: 'Save password' })).toHaveCount(0);
});

test('PUB-42 Public admin sign-in and safe Admin next respect account permissions', async ({ page }) => {
  const admin = fixtures.accounts.find((account) => account.admin);
  await page.goto('/admin/login/?next=/admin/');
  await page.locator('[name=username]').fill(member.email);
  await page.locator('[name=password]').fill(member.password);
  await page.locator('form input[type=submit]').click();
  await expect(page.locator('.errornote')).toBeVisible();
  await page.goto('/login/?next=/admin/');
  await login(page, admin);
  await expect(page).toHaveURL(/\/admin\/$/);
  await expect(page.getByRole('heading', { name: /Good to see you/ })).toBeVisible();
});

test('PUB-43 French validation text appears after a rejected submission and survives a page reload', async ({ page }) => {
  await page.goto('/apply/');
  await page.getByRole('button', { name: 'Switch the site to French' }).click();
  await page.locator('main form').evaluate((form) => { form.noValidate = true; });
  await page.locator('main form button').click();
  await expect(page.locator('html')).toHaveAttribute('lang', 'fr');
  await expect(page.getByRole('alert')).not.toContainText('Check the fields below and try again');
  await expect(page.getByRole('alert')).toContainText(/réessayez|vérifiez/i);
  await page.goto('/apply/');
  await expect(page.locator('html')).toHaveAttribute('lang', 'fr');
});

test('PUB-44 Guest form agreement links and server-side missing name work', async ({ page, request }) => {
  const { events } = await data(request);
  for (const [label, target] of [['Privacy Policy', '/privacy/'], ['Terms of Use', '/terms/']]) {
    await page.goto(`/register/?event=${events[fixtures.eventTitle]}`);
    await page.locator('fieldset').getByRole('link', { name: label }).click();
    await expect(page).toHaveURL(new URL(target, page.url()).href);
  }
  await page.goto(`/register/?event=${events[fixtures.eventTitle]}`);
  await page.locator('#email').fill('missing-name@orionex.example.test');
  await page.locator('main form').evaluate((form) => { form.noValidate = true; });
  await submit(page, 'Send request');
  await expect(page.getByRole('alert')).toContainText('Please enter your name.');
});

test('PUB-45 Privacy request field limits reject oversized details and malformed email', async ({ browserName, page, request }) => {
  const email = `privacy-invalid-${browserName}@orionex.example.test`;
  await page.goto('/privacy/request/');
  await page.locator('[name=kind]').selectOption('other');
  await page.locator('[name=email]').fill('bad-email');
  await page.locator('[name=details]').fill('Test details');
  await page.locator('[name=processing_consent]').check();
  await page.locator('main form').evaluate((form) => { form.noValidate = true; });
  await submit(page, 'Send request');
  await expect(page.getByText('Enter a valid email address.')).toBeVisible();
  await page.locator('[name=email]').fill(email);
  await page.locator('[name=details]').evaluate((field) => {
    field.value = 'a'.repeat(2001);
    field.form.noValidate = true;
  });
  await submit(page, 'Send request');
  await expect(page.getByText(/at most 2000 characters/)).toBeVisible();
  expect((await data(request, email)).privacy).toEqual([]);
});

test('PUB-46 A single open event is selected automatically and empty public lists have placeholders', async ({ page, request }) => {
  test.skip(process.env.ORIONEX_E2E_EMPTY !== 'single', 'Run against the single-event fixture mode');
  const { events } = await data(request);
  await page.goto('/register/');
  await expect(page.getByRole('heading', { name: fixtures.eventTitle })).toBeVisible();
  await expect(page.locator('select[name=event]')).toHaveCount(0);
  await expect(page.locator('input[name=event]')).toHaveValue(String(events[fixtures.eventTitle]));
  for (const [path, placeholder] of [
    ['/team/', /No team members are listed publicly/],
    ['/projects/showcase/', /Completed projects will appear here/],
    ['/gallery/', /Photos and videos will be added here/],
    ['/partners/', /Partner organizations will be listed here/],
  ]) {
    await page.goto(path);
    await expect(page.getByText(placeholder)).toBeVisible();
  }
});

test('PUB-47 Submission feedback appears and a second submit is blocked while pending', async ({ browserName, page, request }) => {
  const email = `pending-${browserName}@orionex.example.test`;
  await page.goto('/apply/');
  const form = page.locator('main form');
  await form.locator('[name=first_name]').fill('Synthetic');
  await form.locator('[name=email]').fill(email);
  await form.locator('[name=motivation]').fill('Synthetic duplicate-submit check');
  await form.locator('[name=terms_accepted]').check();
  await form.locator('[name=processing_consent]').check();
  let unblock;
  const waiting = new Promise((resolve) => { unblock = resolve; });
  await page.route('**/apply/', async (route) => {
    if (route.request().method() === 'POST') await waiting;
    await route.continue();
  });
  try {
    const pending = await form.evaluate((element) => {
      const button = element.querySelector('button');
      element.requestSubmit(button);
      return {
        busy: element.getAttribute('aria-busy'),
        disabled: button.getAttribute('aria-disabled'),
        feedback: document.querySelector('#form-feedback').textContent,
        allowed: element.dispatchEvent(new SubmitEvent('submit', { bubbles: true, cancelable: true, submitter: button })),
      };
    });
    expect(pending).toEqual({ busy: 'true', disabled: 'true', feedback: 'Submitting…', allowed: false });
  } finally {
    unblock();
  }
  await expect(page.getByText('Your application has been received.')).toBeVisible();
  expect((await data(request, email)).application).toHaveLength(1);
});

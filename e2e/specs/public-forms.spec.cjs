const { data, expect, fixtures, follow, login, member, submit, test } = require('../public-support.cjs');

function emailFor(browser, scenario) {
  return `${scenario}-${browser}@orionex.example.test`;
}

async function agree(page) {
  await page.locator('[name=terms_accepted]').check();
  await page.locator('[name=processing_consent]').check();
}

async function guestFields(page, email) {
  await page.getByLabel('Full name').fill('Synthetic Guest');
  await page.getByLabel('Email address').fill(email);
}

async function applicationFields(page, email) {
  await page.locator('[name=first_name]').fill('Synthetic');
  await page.locator('[name=email]').fill(email);
  await page.locator('[name=motivation]').fill('I would like to join the synthetic club.');
}

async function allowInvalidSubmit(page) {
  await page.locator('main form').evaluate((form) => { form.noValidate = true; });
}

test('PUB-14 Guest picker filters choices, supports keyboard use and preselects deep links', async ({ page, request }) => {
  const { events } = await data(request);
  await page.goto('/register/?event=not-an-id');
  const search = page.locator('.choice-search-input');
  const event = page.locator('#event');
  await expect(event.locator('option')).toHaveCount(12);
  await expect(search).toHaveAccessibleName('Search choices');
  await expect(event).not.toContainText('Playwright Past Event');
  await expect(event).not.toContainText('Playwright Workshop 14');
  await search.fill('workshop 03');
  await expect(event.locator('option')).toHaveCount(2);
  await expect(page.getByText('1 matching choices')).toBeVisible();
  await search.press('Escape');
  await expect(event.locator('option')).toHaveCount(12);
  await search.fill('synthetic no matches');
  await expect(page.getByText('0 matching choices')).toBeVisible();
  await search.press('Enter');
  await expect(event).toBeFocused();
  await page.goto(`/register/?event=${events[fixtures.eventTitle]}`);
  await expect(page.getByRole('heading', { name: fixtures.eventTitle })).toBeVisible();
  await expect(page.locator('input[type=hidden][name=event]')).toHaveValue(String(events[fixtures.eventTitle]));
});

test('PUB-15 Guest registration saves consent and normalized details and suppresses duplicates', async ({ browserName, page, request }) => {
  const email = emailFor(browserName, 'guest');
  const { events } = await data(request);
  const path = `/register/?event=${events[fixtures.eventTitle]}`;
  await page.goto('/register/?done=1');
  await expect(page.locator('.confirmation-badge.is-confirmed')).toHaveCount(0);
  await page.goto(path);
  await guestFields(page, email.toUpperCase());
  await page.locator('[name=phone]').fill('0100000000');
  await agree(page);
  await submit(page, 'Send request');
  await expect(page).toHaveURL(/\/register\/\?done=1$/);
  await expect(page.getByRole('heading', { name: 'Request received.' })).toBeVisible();
  await expect(page.locator('.confirmation-badge.is-confirmed')).toBeVisible();
  await follow(page, page.getByRole('link', { name: 'Back to Orionex' }), '/');
  await page.goto(path);
  await guestFields(page, email);
  await agree(page);
  await submit(page, 'Send request');
  await expect(page).toHaveURL(/\/register\/\?done=1$/);
  await expect(page.locator('.confirmation-badge.is-confirmed')).toHaveCount(0);
  expect((await data(request, email)).guest).toEqual([
    { email, status: 'pending', terms_version: '2026-12-02', privacy_version: '2026-12-02' },
  ]);
});

test('PUB-16 Guest registration validates required fields, email and both agreements', async ({ browserName, page, request }) => {
  const email = emailFor(browserName, 'guest-invalid');
  const { events } = await data(request);
  const path = `/register/?event=${events[fixtures.eventTitle]}`;
  await page.goto(path);
  await submit(page, 'Send request');
  expect(await page.locator('#name').evaluate((input) => input.validity.valueMissing)).toBe(true);
  await guestFields(page, 'bad-email');
  expect(await page.locator('#email').evaluate((input) => input.validity.typeMismatch)).toBe(true);
  await allowInvalidSubmit(page);
  await submit(page, 'Send request');
  await expect(page.getByRole('alert')).toContainText('Please enter a valid email address.');
  await guestFields(page, email);
  await page.locator('[name=terms_accepted]').check();
  await allowInvalidSubmit(page);
  await submit(page, 'Send request');
  await expect(page.getByText('Confirm the stated use of your data before submitting.')).toBeVisible();
  await page.locator('[name=terms_accepted]').uncheck();
  await page.locator('[name=processing_consent]').check();
  await allowInvalidSubmit(page);
  await submit(page, 'Send request');
  await expect(page.getByText('Accept the Terms of Use before submitting.')).toBeVisible();
  expect((await data(request, email)).guest).toEqual([]);
});

test('PUB-17 Guest registration rejects full, closed, past and malformed events and ignores honeypot', async ({ browserName, page, request }) => {
  test.setTimeout(90_000);
  const email = emailFor(browserName, 'guest-rejected');
  const { events } = await data(request);
  const path = `/register/?event=${events[fixtures.eventTitle]}`;
  for (const [id, message] of [
    [events['Playwright Full Event'], 'This event has reached capacity.'],
    [events['Playwright Workshop 14'], 'Please choose an event that is open for registration.'],
    [events['Playwright Past Event'], 'Please choose an event that is open for registration.'],
    ['not-an-id', 'Please choose an event that is open for registration.'],
  ]) {
    await page.goto(path);
    await guestFields(page, email);
    await agree(page);
    await page.locator('input[name=event]').evaluate((input, value) => { input.value = value; }, String(id));
    await submit(page, 'Send request');
    await expect(page.getByRole('alert')).toContainText(message);
  }
  await page.goto(path);
  await guestFields(page, email);
  await agree(page);
  await page.locator('[name=website]').evaluate((input) => { input.value = 'synthetic honeypot'; });
  await submit(page, 'Send request');
  await expect(page).toHaveURL(/\/register\/\?done=1$/);
  await expect(page.locator('.confirmation-badge.is-confirmed')).toHaveCount(0);
  expect((await data(request, email)).guest).toEqual([]);
});

test('PUB-18 Application agreement links, submit, one-time receipt and repeat application work', async ({ browserName, page, request }) => {
  const email = emailFor(browserName, 'application');
  await page.goto('/apply/?received=1');
  await expect(page.getByText('Your application has been received.')).toHaveCount(0);
  await follow(page, page.locator('fieldset').getByRole('link', { name: 'Terms of Use' }), '/terms/');
  await page.goto('/apply/');
  await follow(page, page.locator('fieldset').getByRole('link', { name: 'Privacy Policy' }), '/privacy/');
  for (let number = 0; number < 2; number += 1) {
    await page.goto('/apply/');
    await applicationFields(page, email.toUpperCase());
    if (number === 1) {
      await page.locator('[name=last_name]').fill('Applicant');
      await page.locator('[name=phone]').fill('0100000001');
      await page.locator('[name=department]').fill('Synthetic Testing');
    }
    await agree(page);
    await submit(page, 'Send application');
    await expect(page).toHaveURL(/\/apply\/\?received=1$/);
    await expect(page.getByText('Your application has been received.')).toBeVisible();
    if (number === 0) await follow(page, page.getByRole('link', { name: 'Back to Orionex' }), '/');
  }
  await page.reload();
  await expect(page.getByRole('button', { name: 'Send application' })).toBeVisible();
  expect((await data(request, email)).application).toEqual(Array(2).fill(
    { email, status: 'pending', terms_version: '2026-12-02', privacy_version: '2026-12-02' },
  ));
});

test('PUB-19 Application validates required fields, malformed/long email and missing consent', async ({ browserName, page, request }) => {
  const email = emailFor(browserName, 'application-invalid');
  await page.goto('/apply/');
  await submit(page, 'Send application');
  expect(await page.locator('[name=first_name]').evaluate((input) => input.validity.valueMissing)).toBe(true);
  await applicationFields(page, 'malformed');
  await agree(page);
  await allowInvalidSubmit(page);
  await submit(page, 'Send application');
  await expect(page.getByText('Enter a valid email address.')).toBeVisible();
  await page.locator('[name=email]').fill(`test@${'a'.repeat(56)}.${'b'.repeat(54)}.${'c'.repeat(54)}.test`);
  await submit(page, 'Send application');
  await expect(page.getByText('Email addresses must be 150 characters or fewer.')).toBeVisible();
  await applicationFields(page, email);
  await page.locator('[name=processing_consent]').uncheck();
  await allowInvalidSubmit(page);
  await submit(page, 'Send application');
  await expect(page.getByText('Confirm the stated use of your data before submitting.')).toBeVisible();
  expect((await data(request, email)).application).toEqual([]);
});

test('PUB-20 Privacy request validates and stores each kind without accepting a forged status', async ({ browserName, page, request }) => {
  test.setTimeout(90_000);
  const email = emailFor(browserName, 'privacy');
  await page.goto('/privacy/request/?received=1');
  await expect(page.getByText('Your request has been received.')).toHaveCount(0);
  for (const kind of ['access', 'correction', 'deletion', 'objection', 'copyright', 'other']) {
    await page.goto('/privacy/request/');
    await page.locator('[name=kind]').selectOption(kind);
    await page.locator('[name=email]').fill(email);
    await page.locator('[name=details]').fill('Synthetic privacy request');
    if (kind === 'access') {
      await allowInvalidSubmit(page);
      await submit(page, 'Send request');
      await expect(page.getByRole('alert')).toContainText('Check the fields below and try again.');
      expect((await data(request, email)).privacy).toEqual([]);
    }
    await page.locator('[name=processing_consent]').check();
    await page.locator('main form').evaluate((form) => {
      const field = document.createElement('input');
      Object.assign(field, { type: 'hidden', name: 'status', value: 'closed' });
      form.append(field);
    });
    await submit(page, 'Send request');
    await expect(page.getByText('Your request has been received.')).toBeVisible();
  }
  await follow(page, page.getByRole('link', { name: 'Read the Privacy Policy' }), '/privacy/');
  const rows = (await data(request, email)).privacy;
  expect(rows.map((item) => item.kind).sort()).toEqual(['access', 'copyright', 'correction', 'deletion', 'objection', 'other']);
  expect(rows.every((item) => item.status === 'open' && item.privacy_version === '2026-12-02')).toBe(true);
  await page.goto('/privacy/request/?received=1');
  await expect(page.getByRole('button', { name: 'Send request' })).toBeVisible();
});

test('PUB-21 Public POSTs require CSRF and application and privacy throttles return Retry-After', async ({ page }) => {
  for (const path of ['/register/', '/apply/', '/privacy/request/']) {
    expect((await page.request.post(path, { form: {} })).status()).toBe(403);
  }
  for (const path of ['/apply/', '/privacy/request/']) {
    await page.goto(path);
    const csrf = await page.locator('[name=csrfmiddlewaretoken]').inputValue();
    const form = { csrfmiddlewaretoken: csrf };
    for (let attempt = 0; attempt < 10; attempt += 1) {
      expect((await page.request.post(path, { form })).status(), path).toBe(200);
    }
    const limited = await page.request.post(path, { form });
    expect.soft(limited.status(), `${path} should throttle the eleventh submission`).toBe(429);
    if (limited.status() === 429) {
      expect(Number(limited.headers()['retry-after'])).toBeGreaterThan(0);
      expect(limited.headers()['cache-control']).toContain('no-store');
    }
  }
});

test('PUB-22 Login toggles password visibility, keeps invalid identifier and links to reset', async ({ page }) => {
  await page.goto('/login/');
  const password = page.getByLabel('Password', { exact: true });
  const toggle = page.locator('.password-toggle');
  await password.fill('synthetic incorrect password');
  await submit(page, 'Show password');
  await expect(password).toHaveAttribute('type', 'text');
  await expect.soft(toggle).toHaveAccessibleName('Hide password');
  await toggle.click();
  await expect(password).toHaveAttribute('type', 'password');
  await page.getByLabel('Email', { exact: true }).fill('unknown@orionex.example.test');
  await submit(page, 'Sign in');
  await expect(page.getByRole('alert')).toContainText(/correct|match/i);
  await expect(page.getByLabel('Email', { exact: true })).toHaveValue('unknown@orionex.example.test');
  await expect(page.getByLabel('Password', { exact: true })).toHaveValue('');
  await follow(page, page.getByRole('link', { name: 'Forgot password?' }), '/password/reset/');
});

test('PUB-23 Login ignores an external next and redirects signed-in visitors to the workspace', async ({ page }) => {
  await page.goto('/login/?next=https://external.example.test/');
  await login(page);
  await expect(page).toHaveURL(/\/home\/$/);
  for (const path of ['/', '/login/']) {
    await page.goto(path);
    await expect(page).toHaveURL(/\/home\/$/);
  }
});

test('PUB-24 Disabled login shows feedback after the correct password only', async ({ page }) => {
  const email = 'disabled@orionex.example.test';
  await page.goto('/login/');
  await login(page, { email, password: 'wrong-synthetic-password' });
  await expect(page.getByRole('alert')).not.toContainText('disabled');
  await login(page, { email, password: member.password });
  await expect(page.getByRole('alert')).toContainText('Your account is disabled.');
});

test('PUB-25 Reset email is private, localized, multipart and supports password replacement and one-time use', async ({ browserName, page, request }) => {
  const email = emailFor(browserName, 'reset');
  const unknown = emailFor(browserName, 'reset-unknown');
  await page.goto('/password/reset/');
  await page.locator('[name=email]').fill(unknown);
  await submit(page, 'Send reset link');
  await expect(page).toHaveURL(/\/password\/reset\/sent\/$/);
  const unknownReceipt = await page.locator('main').innerText();
  expect((await data(request, unknown)).mail).toEqual([]);
  await page.goto('/password/reset/');
  await page.locator('[name=email]').fill(email);
  await submit(page, 'Send reset link');
  await expect(page).toHaveURL(/\/password\/reset\/sent\/$/);
  expect(await page.locator('main').innerText()).toBe(unknownReceipt);
  const [mail] = (await data(request, email)).mail;
  expect(mail).toMatchObject({ html: 1, french: false });
  expect(mail.links).toHaveLength(1);
  expect(new URL(mail.links[0]).origin).toBe(new URL(page.url()).origin);
  await page.goto(mail.links[0]);
  await expect(page).toHaveURL(/\/set-password\/$/);
  const first = page.locator('[name=new_password1]');
  const second = page.locator('[name=new_password2]');
  const replacement = 'Replacement-OnlyForLocalPlaywright9!';
  await first.fill(replacement);
  await second.fill('Mismatched synthetic password');
  await submit(page, 'Save password');
  await expect(page.getByText(/password.*match/i)).toBeVisible();
  await first.fill(replacement);
  await second.fill(replacement);
  await submit(page, 'Save password');
  await expect(page).toHaveURL(/\/password\/reset\/complete\/$/);
  await follow(page, page.locator('main').getByRole('link', { name: 'Sign in' }), '/login/');
  await login(page, { email, password: replacement });
  await expect(page).toHaveURL(/\/home\/$/);
  await page.goto(mail.links[0]);
  await expect(page.getByText(/password link is invalid or expired/)).toBeVisible();
  await follow(page, page.getByRole('link', { name: 'Request new link' }), '/password/reset/');
});

test('PUB-26 Reset validates malformed email and rejects invalid tokens', async ({ page }) => {
  await page.goto('/password/reset/');
  await page.locator('[name=email]').fill('bad-email');
  await allowInvalidSubmit(page);
  await submit(page, 'Send reset link');
  await expect.soft(page.getByText('Enter a valid email address.')).toBeVisible();
  await page.goto('/password/reset/bad-uid/invalid-token/');
  await expect(page.getByText(/password link is invalid or expired/)).toBeVisible();
  await follow(page, page.getByRole('link', { name: 'Request new link' }), '/password/reset/');
});

test('PUB-27 French reset email and disabled-email silence use the synthetic outbox', async ({ browserName, page, request }) => {
  const email = emailFor(browserName, 'reset');
  const disabled = 'disabled@orionex.example.test';
  await page.goto('/password/reset/');
  const previous = (await data(request, email)).mail.length;
  await page.getByRole('button', { name: 'Switch the site to French' }).click();
  await expect(page.locator('html')).toHaveAttribute('lang', 'fr');
  await page.locator('[name=email]').fill(email);
  await page.locator('main form button').click();
  await expect(page).toHaveURL(/\/sent\/$/);
  expect((await data(request, email)).mail.slice(previous)).toEqual([
    expect.objectContaining({ french: true, html: 1 }),
  ]);
  await page.goto('/password/reset/');
  await page.locator('[name=email]').fill(disabled);
  await page.locator('main form button').click();
  await expect(page).toHaveURL(/\/sent\/$/);
  expect((await data(request, disabled)).mail).toEqual([]);
});

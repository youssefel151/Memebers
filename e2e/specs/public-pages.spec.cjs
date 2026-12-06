const { data, expect, fixtures, follow, login, test } = require('../public-support.cjs');

test('PUB-01 Landing shows the next three open events and all primary links work', async ({ page }) => {
  const response = await page.goto('/');
  expect(response.status()).toBe(200);
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(/Meet\. Learn\.\s*Build together\./);
  await expect(page.locator('#events a.event-card h3')).toHaveText([fixtures.eventTitle, 'Playwright Workshop 01', 'Playwright Workshop 02']);
  await expect(page.locator('.stat-strip .stat strong')).toHaveText(['4', '16', '11']);
  await follow(page, page.getByRole('link', { name: 'Browse open events' }), '/#events');
  await page.getByRole('link', { name: new RegExp(fixtures.eventTitle) }).click();
  await expect(page.getByRole('heading', { name: fixtures.eventTitle })).toBeVisible();
  await follow(page, page.getByRole('link', { name: 'All events' }), '/#events');
  await follow(page, page.getByRole('link', { name: 'All events' }), '/activities/');
  await page.goto('/');
  await follow(page, page.getByRole('link', { name: 'See our projects' }), '/projects/showcase/');
  await page.goto('/');
  await follow(page, page.getByRole('link', { name: 'Apply to join' }), '/apply/');
});

test('PUB-02 About and showcase CTAs work and private projects stay hidden', async ({ page }) => {
  await page.goto('/about/');
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(/Curious people\.\s*Practical impact\./);
  await follow(page, page.getByRole('link', { name: 'Become a member' }), '/apply/');
  await page.goto('/about/');
  await follow(page, page.getByRole('link', { name: 'See our projects' }), '/projects/showcase/');
  await expect(page.getByRole('heading', { name: 'Synthetic Published Project' })).toBeVisible();
  await expect(page.getByText('Team: Playwright Member')).toBeVisible();
  for (const hidden of ['Synthetic Private Project', 'Synthetic Unfinished Project', 'Playwright Admin', 'Synthetic Moderated', 'Synthetic Disabled']) {
    await expect(page.getByText(hidden)).toHaveCount(0);
  }
  await follow(page, page.getByRole('link', { name: 'About the club' }), '/about/');
});

test('PUB-03 Team shows only opted-in active public members and responsibilities', async ({ page }) => {
  const response = await page.goto('/team/');
  expect(response.headers()['cache-control']).toContain('no-store');
  await expect(page.getByRole('heading', { name: 'Our team' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Playwright Member' })).toBeVisible();
  await expect(page.getByText('Synthetic Organizer')).toBeVisible();
  await expect(page.locator('.team-member-card')).toHaveCount(1);
  await expect(page.locator('main')).not.toContainText('@orionex.example.test');
  await follow(page, page.getByRole('link', { name: 'Join the team' }), '/apply/');
});

test('PUB-04 Activities pagination, event dates and links work', async ({ page }) => {
  await page.goto('/activities/');
  await expect(page.getByRole('heading', { name: 'Activities & events' })).toBeVisible();
  await expect(page.locator('main a.event-card')).toHaveCount(12);
  await expect(page.locator('main a.event-card').first()).toContainText('Playwright Full Event');
  await expect(page.getByText('Coming up', { exact: true }).first()).toBeVisible();
  await follow(page, page.getByRole('link', { name: 'Next' }), '/activities/?page=2');
  await expect(page.locator('main a.event-card')).toHaveCount(5);
  await expect(page.getByText('Past event', { exact: true })).toBeVisible();
  await follow(page, page.getByRole('link', { name: 'Previous' }), '/activities/?page=1');
  await page.goto('/activities/?page=not-a-page');
  await expect(page.getByText('Page 1 of 2')).toBeVisible();
  await page.getByRole('link', { name: /Playwright Full Event/ }).click();
  await expect(page.getByText('Event full', { exact: true })).toBeVisible();
});

test('PUB-05 Public event detail switches actions for open, closed, past and full events', async ({ page, request }) => {
  const { events } = await data(request);
  await page.goto(`/events/${events[fixtures.eventTitle]}/`);
  await expect(page.getByRole('heading', { name: fixtures.eventTitle })).toBeVisible();
  await follow(page, page.getByRole('link', { name: 'Sign in to RSVP' }), `/login/?next=/events/${events[fixtures.eventTitle]}/`);
  await page.goto(`/events/${events[fixtures.eventTitle]}/`);
  await follow(page, page.getByRole('link', { name: 'Request a guest place' }), `/register/?event=${events[fixtures.eventTitle]}`);
  for (const [title, status] of [
    ['Playwright Workshop 14', 'Registration closed'], ['Playwright Past Event', 'Registration closed'],
    ['Playwright Full Event', 'Event full'],
  ]) {
    expect((await page.goto(`/events/${events[title]}/`)).status()).toBe(200);
    await expect(page.getByText(status, { exact: true })).toBeVisible();
    await expect(page.getByRole('link', { name: 'Request a guest place' })).toHaveCount(0);
    await expect(page.getByRole('link', { name: 'Sign in to RSVP' })).toHaveCount(0);
  }
  expect((await page.goto('/events/999999/')).status()).toBe(404);
});

test('PUB-06 Partners honor visibility and logo permissions and open the outbound link', async ({ context, page }) => {
  await context.route('https://partner.example.test/', (route) => route.fulfill({ body: 'Synthetic partner destination' }));
  await page.goto('/partners/');
  await expect(page.getByRole('heading', { name: 'Our partners' })).toBeVisible();
  const logo = page.getByRole('img', { name: 'Synthetic Partner logo' });
  await expect(logo).toBeVisible();
  await expect.poll(() => logo.evaluate((image) => image.naturalWidth)).toBeGreaterThan(0);
  await expect(page.getByRole('heading', { name: 'Synthetic Unlicensed Partner' })).toBeVisible();
  await expect(page.getByRole('img', { name: 'Synthetic Unlicensed Partner logo' })).toHaveCount(0);
  await expect(page.getByText('Synthetic Inactive Partner')).toHaveCount(0);
  const link = page.getByRole('link', { name: /Visit website/ });
  await expect(link).toHaveAttribute('rel', /noopener/);
  const popup = context.waitForEvent('page');
  await link.click();
  const destination = await popup;
  await expect(destination).toHaveURL('https://partner.example.test/');
  await expect(destination.locator('body')).toContainText('Synthetic partner destination');
  await destination.close();
});

test('PUB-07 Gallery filters publication and exposes a contact link and playable media', async ({ page }) => {
  await page.goto('/gallery/', { waitUntil: 'domcontentloaded' });
  await expect(page.getByRole('heading', { name: 'Community gallery' })).toBeVisible();
  await expect(page.getByRole('img', { name: 'Synthetic orbit illustration' })).toHaveAttribute('loading', 'lazy');
  await expect(page.getByText('Synthetic Unlicensed Image')).toHaveCount(0);
  await expect(page.getByText('Synthetic Unpublished Image')).toHaveCount(0);
  await expect(page.locator('main')).not.toContainText('Synthetic permission');
  await expect(page.locator('video')).toHaveAttribute('controls', '');
  await follow(page, page.getByRole('link', { name: 'Report an unauthorized photo or video' }), '/privacy/request/');
});

test('PUB-08 Native gallery video plays, pauses and can seek', async ({ page }) => {
  await page.goto('/gallery/', { waitUntil: 'domcontentloaded' });
  const video = page.locator('video');
  await video.scrollIntoViewIfNeeded();
  await video.evaluate((element) => {
    element.muted = true;
    element.play().catch((error) => { element.dataset.playError = error.message; });
  });
  await expect.poll(() => video.evaluate((element) => element.currentTime)).toBeGreaterThan(0);
  await video.evaluate((element) => {
    element.pause();
    element.currentTime = 1;
  });
  await expect.poll(() => video.evaluate((element) => ({ paused: element.paused, seeked: Math.abs(element.currentTime - 1) < 0.15 })))
    .toEqual({ paused: true, seeked: true });
});

test('PUB-09 Guest invites and PNGs enforce token status and no-store', async ({ page, request }) => {
  for (const [digit, state] of [[1, 'approved'], [2, 'pending'], [3, 'rejected'], [4, 'missing']]) {
    const token = `00000000-0000-0000-0000-00000000000${digit}`;
    const invite = await page.goto(`/invite/${token}/`);
    expect(invite.status()).toBe(state === 'missing' ? 404 : 200);
    if (state !== 'missing') expect(invite.headers()['cache-control']).toContain('no-store');
    const png = await request.get(`/guest-qr/${token}/`);
    expect(png.status()).toBe(state === 'approved' ? 200 : 404);
    if (state === 'approved') {
      await expect(page.getByRole('heading', { name: /You're invited/ })).toBeVisible();
      await expect(page.getByRole('img', { name: 'Your invitation QR code' })).toBeVisible();
      expect(png.headers()['cache-control']).toContain('no-store');
      expect(png.headers()['content-type']).toBe('image/png');
      expect((await png.body()).subarray(0, 8).toString('hex')).toBe('89504e470d0a1a0a');
    } else if (state !== 'missing') {
      await expect(page.getByRole('heading', { name: 'This invitation is inactive.' })).toBeVisible();
      await expect(page.getByRole('img', { name: 'Your invitation QR code' })).toHaveCount(0);
    }
  }
});

test('PUB-10 Legal pages render versions, retention and configured contact links', async ({ page, request }) => {
  await page.goto('/privacy/');
  await expect(page.getByRole('heading', { name: 'Privacy Policy' })).toBeVisible();
  await expect(page.getByText('Version 2026-12-02')).toBeVisible();
  await expect(page.getByText(/CNDP reference SYNTHETIC-001/)).toBeVisible();
  await expect(page.getByText(/eligible for scheduled deletion after 30 days/)).toBeVisible();
  await expect(page.getByRole('link', { name: 'CNDP', exact: true })).toHaveAttribute('href', 'https://www.cndp.ma/');
  await expect(page.getByRole('link', { name: 'privacy@orionex.example.test' })).toHaveAttribute('href', 'mailto:privacy@orionex.example.test');
  await follow(page, page.getByRole('link', { name: 'privacy and contact form' }).first(), '/privacy/request/');
  await follow(page, page.getByRole('link', { name: 'Read the Privacy Policy' }), '/privacy/');
  await follow(page, page.locator('footer').getByRole('link', { name: 'Terms of Use' }), '/terms/');
  await expect(page.getByRole('heading', { name: 'Terms of Use' })).toBeVisible();
  await expect(page.getByText('Version 2026-12-02')).toBeVisible();
  await follow(page, page.locator('main').getByRole('link', { name: 'contact form' }).first(), '/privacy/request/');
  for (const path of ['/privacy/', '/terms/']) expect((await request.head(path)).status()).toBe(200);
});

test('PUB-11 Unknown page shows the custom 404 and homepage recovery works', async ({ page }) => {
  expect((await page.goto('/missing-public-page/')).status()).toBe(404);
  await expect(page.getByRole('heading', { name: 'This page is out of reach.' })).toBeVisible();
  await follow(page, page.getByRole('link', { name: 'Go to homepage' }), '/');
});

test('PUB-12 Custom 404 Go back returns to browser history under CSP', async ({ page }) => {
  await page.goto('/about/');
  await page.goto('/missing-public-page/');
  await follow(page, page.getByRole('link', { name: 'Go back' }), '/about/');
});

test('PUB-13 Signing in from the event RSVP link returns to that event', async ({ page, request }) => {
  const { events } = await data(request);
  const path = `/events/${events[fixtures.eventTitle]}/`;
  await page.goto(path);
  await page.getByRole('link', { name: 'Sign in to RSVP' }).click();
  await login(page);
  await expect(page).toHaveURL(new URL(path, page.url()).href);
});

test('PUB-48 Gallery reaches the browser load event with published media', async ({ page }, info) => {
  const response = await page.goto('/gallery/', { waitUntil: 'domcontentloaded' });
  expect(response.status()).toBe(200);
  await expect(page.getByRole('heading', { name: 'Community gallery' })).toBeVisible();
  try {
    await page.waitForLoadState('load', { timeout: 15_000 });
  } catch (error) {
    try {
      await page.evaluate(() => window.stop());
      const path = info.outputPath('gallery-load-failure.png');
      await page.screenshot({ path, timeout: 5000 });
      await info.attach('screenshot', { path, contentType: 'image/png' });
    } catch (captureError) {
      await info.attach('screenshot capture error', { body: captureError.message, contentType: 'text/plain' });
    }
    throw error;
  }
});

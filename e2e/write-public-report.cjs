const { existsSync, readFileSync, writeFileSync } = require('node:fs');
const { relative, sep } = require('node:path');

const browsers = ['chromium', 'firefox', 'webkit'];
const groups = ['public', 'public-empty', 'public-single', 'public-maintenance', ...process.argv.slice(2)];
const scenarios = new Map();
const audits = new Map();
const clean = (text) => text.replace(/\x1b\[[0-9;]*m/g, '').replace(/\r/g, '');
const link = (label, path) => `[${label}](${relative(process.cwd(), path).split(sep).join('/')})`;

function collect(suites) {
  for (const suite of suites) {
    collect(suite.suites || []);
    for (const spec of suite.specs || []) {
      const match = /^(PUB-\d+) (.+)$/.exec(spec.title);
      if (!match) continue;
      const [, id, title] = match;
      if (!scenarios.has(id)) scenarios.set(id, { title, results: new Map() });
      for (const test of spec.tests) {
        const result = test.results.at(-1);
        const results = scenarios.get(id).results;
        if (!result || (result.status === 'skipped' && results.has(test.projectName))) continue;
        results.set(test.projectName, result);
        const audit = result.attachments.find(({ name }) => name === 'public-link-and-network-audit');
        if (audit) {
          const body = audit.path ? readFileSync(audit.path, 'utf8') : Buffer.from(audit.body, 'base64').toString();
          audits.set(test.projectName, JSON.parse(body));
        }
      }
    }
  }
}

for (const group of groups) {
  const json = JSON.parse(readFileSync(`.e2e/${group}.json`, 'utf8'));
  collect(json.suites);
}

const outcomes = { Passed: 0, Failed: 0, Blocked: 0, Untested: 0 };
function outcome(result) {
  if (!result) return 'Untested';
  if (result.status === 'skipped' || result.status === 'interrupted') return 'Blocked';
  return result.status === 'passed' ? 'Passed' : 'Failed';
}

const rows = [];
const failed = [];
for (const [id, { title, results }] of [...scenarios].sort()) {
  const statuses = browsers.map((browser) => {
    const result = results.get(browser);
    const status = outcome(result);
    outcomes[status] += 1;
    if (status === 'Failed') {
      const screenshot = result.attachments.find(({ name }) => name === 'screenshot');
      const trace = result.attachments.find(({ name }) => name === 'trace');
      const evidence = [
        screenshot?.path && link('Screenshot', screenshot.path),
        trace?.path && link('Trace', trace.path),
      ].filter(Boolean).join(' · ');
      const error = clean(result.errors.map(({ message }) => message).join('\n\n')).trim();
      failed.push(`### ${id} · ${browser}\n\n${evidence}\n\n<details>\n<summary>Playwright assertion</summary>\n\n\`\`\`text\n${error}\n\`\`\`\n\n</details>`);
      return status + (screenshot?.path ? ` (${link('screenshot', screenshot.path)})` : '');
    }
    return status;
  });
  rows.push(`| ${id} | ${title} | ${statuses.join(' | ')} |`);
}

const findings = [
  ['PUB-12', 'The custom 404 page’s Go back link uses a JavaScript URL. With the site CSP active, clicking it leaves the visitor on the 404 page.'],
  ['PUB-13', 'Sign in to RSVP carries the event in its next parameter, but a successful sign-in opens the workspace. The event route is discarded by the existing login redirect rules.'],
  ['PUB-21', 'The application endpoint returned HTTP 200 on the eleventh same-client POST. The configured throttle covers an apply_to_join scope, while the route name is apply. The privacy-form control check uses the same harness.'],
  ['PUB-22', 'The password field changes visibility, but the toggle can keep announcing Show password while the visible button says Hide.'],
  ['PUB-26', 'The reset request rejects an invalid email on the server, then renders the form without a visible validation message.'],
  ['PUB-28', 'The first Tab key did not focus the skip link in this WebKit configuration. Chromium and Firefox completed the desktop navigation scenario. The mobile navigation check is separate.'],
  ['PUB-30', 'Language switching changes the displayed content, but the quick switch can retain its English Switch the site to French accessible name after switching to French.'],
  ['PUB-36', 'In the failing browser run, offline navigation reached the browser’s own network error before Orionex displayed its cached fallback. The report describes the Playwright environment.'],
  ['PUB-48', 'WebKit renders the gallery and plays the synthetic video, but its browser load event did not arrive within 15 seconds in the published-media test. Chromium and Firefox completed it.'],
].filter(([id]) => [...(scenarios.get(id)?.results.values() || [])].some((result) => outcome(result) === 'Failed'));

const report = [
  '# ORIONEX public functionality test report',
  'Suite derived from [FUNCTIONALITY_INVENTORY.md](FUNCTIONALITY_INVENTORY.md). Playwright executed locally against fresh, seeded in-memory SQLite databases. The public suite uses synthetic records, email, and media, and a simulated external font response.',
  '## Browser results',
  `${scenarios.size} public scenarios across Chromium, Firefox and WebKit. **${outcomes.Passed} passed, ${outcomes.Failed} failed, ${outcomes.Blocked} blocked and ${outcomes.Untested} untested browser cases.** Fixture-specific runs replace the corresponding conditional skips. When a targeted verification run exists, its results replace that browser and scenario's initial result. External prerequisites and untested subcases are listed below.`,
  groups.filter((group) => existsSync(`.e2e/${group}-report/index.html`))
    .map((group) => `[${group} HTML report](.e2e/${group}-report/index.html)`).join(' · '),
  ['| ID | Functionality | Chromium | Firefox | WebKit |', '| --- | --- | --- | --- | --- |', ...rows].join('\n'),
  '## Confirmed findings',
  findings.map(([id, finding]) => `- **${id}** ${finding}`).join('\n'),
  '## Failure screenshots and traces',
  ...failed,
  '## Link, JavaScript and network audit',
  ...[...audits].map(([browser, audit]) => `- **${browser}** checked ${audit.sources.length} page states and ${Object.keys(audit.internalLinks).length} distinct first-party links/fragments. Recorded ${audit.failures.length} unexpected issues and ${audit.canceledRequests.length} distinct canceled requests. The HTML report contains the JSON attachment for PUB-33.`),
  'The audit excludes intentional 4xx/503 scenarios and navigation cancellations from its clean-route assertion. Dedicated scenarios exercise CSP, failed media, offline navigation and redirect behavior.',
  '## Blocked by the local-only scope',
  '- Live third-party pages and real media/font hosts. Link targets and synthetic popup/media behavior were checked locally.\n- Live email delivery and launching a desktop mail client. The in-memory mail outbox and rendered mailto targets were checked.\n- Actual OS-level PWA install prompts and native-device behavior. Manifest, worker, offline fallback and desktop-engine mobile viewports were checked.',
  '## Untested subcases',
  '- Every English/French string, every CSS animation frame, and all physical device/browser combinations.\n- Concurrent registration against a shared PostgreSQL database. The isolated SQLite server processes requests serially.\n- Signed-in business workflows beyond the login, redirect and privilege entry points. These are outside anonymous public-site coverage.\n- Server-side cases involving absent legal provider settings and local browser storage being disabled, along with every individual throttle and request boundary.',
  'Reproduce the run with `npm run test:e2e:public`. Generate the combined Markdown report with `node e2e/write-public-report.cjs`, optionally passing the basenames of targeted JSON reruns in chronological order. Generated HTML, screenshots, traces and JSON are under the ignored `.e2e/` directory.',
].join('\n\n');

writeFileSync('PUBLIC_FUNCTIONALITY_TEST_REPORT.md', report + '\n', 'utf8');
console.log({ scenarios: scenarios.size, ...outcomes });

const { spawnSync } = require('node:child_process');

const modes = [
  { name: 'public', grep: 'PUB-', empty: 'false', maintenance: 'false' },
  { name: 'public-empty', grep: 'PUB-39', empty: 'true', maintenance: 'false' },
  { name: 'public-single', grep: 'PUB-46', empty: 'single', maintenance: 'false' },
  { name: 'public-maintenance', grep: 'PUB-40', empty: 'false', maintenance: 'true' },
];

for (const mode of modes) {
  const directory = `.e2e/${mode.name}`;
  const result = spawnSync(process.execPath, [
    require.resolve('./playwright.cjs'), 'test', '--grep', mode.grep,
    '--workers=3', `--output=${directory}-results`,
  ], {
    stdio: 'inherit',
    env: {
      ...process.env,
      ORIONEX_E2E_EMPTY: mode.empty,
      ORIONEX_E2E_MAINTENANCE: mode.maintenance,
      ORIONEX_E2E_JSON: `${directory}.json`,
      PLAYWRIGHT_HTML_OUTPUT_DIR: `${directory}-report`,
      // Capture the rendered state even when an engine is still waiting on fonts.
      PW_TEST_SCREENSHOT_NO_FONTS_READY: '1',
    },
  });
  if (result.error) throw result.error;
  if (result.status !== 0) process.exitCode = 1;
}

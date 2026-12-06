const { spawn } = require('node:child_process');
const { existsSync } = require('node:fs');
const { resolve } = require('node:path');

const root = resolve(__dirname, '..');
const shorthand = process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python';
const localPython = ['.venv', 'venv'].map((name) => resolve(root, name, shorthand)).find(existsSync);
const python = process.env.ORIONEX_E2E_PYTHON || localPython || (process.platform === 'win32' ? 'python' : 'python3');
const django = spawn(python, ['-m', 'e2e.serve'], { cwd: root, stdio: 'inherit' });

django.on('error', (error) => {
  console.error(`Could not launch test Django with "${python}": ${error.message}`);
  process.exitCode = 1;
});
django.on('exit', (code) => { process.exitCode = code ?? 1; });

const { spawn } = require('node:child_process');
const { existsSync } = require('node:fs');
const electron = require('electron');
const local = process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python';
const python = existsSync(local) ? local : 'python';
const live = process.env.MUTHIS_STAGE_URL !== undefined || process.env.MUTHIS_STAGE_FEED!==undefined;
const child = live ? spawn(electron, ['.'], { stdio: 'inherit' })
  : spawn(python, ['dev/fake_core.py', electron], { stdio: 'inherit' });
child.on('error', () => {
  console.error('Stage could not start. See stage/test/README.md for setup.');
  process.exitCode = 1;
});
child.on('exit', code => { process.exitCode = code ?? 1; });

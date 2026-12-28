// The check scripts refuse a command they cannot make sense of. One that drove nothing and ended
// well would read as "all clear" in a release. No browser starts here.
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { readdirSync, readFileSync } from 'node:fs';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

const NO_SERVER = 'http://127.0.0.1:9/';

const run = (script, ...args) => {
  const path = fileURLToPath(new URL(`../scripts/${script}`, import.meta.url));
  const { status, stdout, stderr } = spawnSync(process.execPath, [path, ...args], { encoding: 'utf8', timeout: 20_000, env: { ...process.env, SIM_URL: NO_SERVER } });
  return { status, said: stdout + stderr };
};

for (const [script, args, message] of [
  ['line-smoke.mjs', ['red', 'south', '60500', '400'], /nothing to drive/],
  ['line-smoke.mjs', ['red', 'north', 'start', 'end'], /nothing to drive/],
  ['line-smoke.mjs', ['--help'], /usage/i],
  ['line-smoke.mjs', ['red', 'east'], /usage/i],
  ['route-check.mjs', ['--port', '9'], /usage/i],
  ['route-check.mjs', ['--port', '9', 'ten'], /usage/i],
  ['red-line-check.mjs', ['99'], /usage/i],
  ['red-line-check.mjs', ['--fersh'], /usage/i],
  ['build-site.mjs', ['--pubic'], /Unknown option/],
]) {
  test(`${script} ${args.join(' ')} stops and says why`, () => {
    const { status, said } = run(script, ...args);
    assert.match(said, message);
    assert.equal(status, 1);
  });
}

test('no check script can play the game aloud', () => {
  const folder = new URL('../scripts/', import.meta.url);
  // files only: a run of a Python check leaves a __pycache__ folder here
  const scripts = readdirSync(folder, { withFileTypes: true }).filter((entry) => entry.isFile()).map((entry) => entry.name);
  const loud = scripts.filter((name) => {
    const code = readFileSync(new URL(name, folder), 'utf8');
    return /chromium\.launch/.test(code) && !code.includes('--mute-audio');
  });
  assert.deepEqual(loud, []);
});

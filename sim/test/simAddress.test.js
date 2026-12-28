// The browser checks look at today's game and never at the play copy (scripts/sim-address.mjs). No browser starts here.
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { readdirSync, readFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { outdatedFiles, simAddress } from '../scripts/sim-address.mjs';

const SCRIPTS = new URL('../scripts/', import.meta.url);

test('a server that hands out an older file is found out', async (t) => {
  const files = { 'run.js': readFileSync(new URL('../src/run.js', import.meta.url), 'utf8'), 'config.js': '// an older one\n' };
  const server = createServer(({ url }, response) => {
    const text = files[url.match(/^\/src\/(.*)\?raw$/)?.[1]];
    response.writeHead(text === undefined ? 404 : 200).end(`export default ${JSON.stringify(text ?? '')}\n//# sourceMappingURL=x`);
  });
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  t.after(() => server.close());
  const url = `http://127.0.0.1:${server.address().port}/`;
  assert.deepEqual(await outdatedFiles(url, ['run.js']), []);
  assert.deepEqual(await outdatedFiles(url, ['run.js', 'config.js', 'track.js']), ['config.js', 'track.js']);
});

test('a named server is taken as it is, with a slash at its end', async () => {
  assert.equal(await simAddress('http://127.0.0.1:5190/bartsim'), 'http://127.0.0.1:5190/bartsim/');
  assert.equal(await simAddress('http://localhost:5174/'), 'http://localhost:5174/');
});

test('no check script opens the play copy', () => {
  const env = { ...process.env, SIM_URL: 'http://localhost:5173/' };
  const { status, stderr } = spawnSync(process.execPath, [fileURLToPath(new URL('drive-auto.mjs', SCRIPTS))], { encoding: 'utf8', timeout: 20_000, env });
  assert.equal(status, 2);
  assert.match(stderr, /copy for playing/);
  const named = readdirSync(SCRIPTS).filter((name) => /^[^.].*\.mjs$/.test(name) && name !== 'sim-address.mjs' && readFileSync(new URL(name, SCRIPTS), 'utf8').includes('5173'));
  assert.deepEqual(named, []);
});

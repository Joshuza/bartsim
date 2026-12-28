// Every file of the sim is valid JavaScript. The tests import only what runs without a page, so a name declared twice in
// ui/menus.js by two edits passed them all while the game could not start.
import assert from 'node:assert/strict';
import { execFile } from 'node:child_process';
import { readdirSync } from 'node:fs';
import { availableParallelism } from 'node:os';
import { fileURLToPath } from 'node:url';
import { test } from 'node:test';

test('every source file parses', async () => {
  const src = fileURLToPath(new URL('../src/', import.meta.url));
  const files = readdirSync(src, { recursive: true }).filter((name) => name.endsWith('.js'));
  assert.ok(files.includes('ui/menus.js'));
  const broken = [];
  const next = async () => {
    for (let name = files.pop(); name; name = files.pop()) {
      const said = await new Promise((done) => execFile(process.execPath, ['--check', src + name], (error, out, err) => done(error && err)));
      if (said) broken.push(`${name}: ${said.split('\n').find((line) => line.includes('Error'))}`);
    }
  };
  await Promise.all(Array.from({ length: Math.min(4, availableParallelism()) }, next));
  assert.deepEqual(broken, []);
});

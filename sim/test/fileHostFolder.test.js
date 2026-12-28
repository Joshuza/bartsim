// The folder for the heavy files' second host (scripts/file-host.mjs): what src/fileHost.js asks for, and nothing of the page.
import assert from 'node:assert/strict';
import { mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, statSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { test } from 'node:test';
import { gunzipSync } from 'node:zlib';
import { makeHostFolder } from '../scripts/file-host.mjs';

test('the host gets the heavy files, the models gzipped, with the version and headers, and stops at a file too large', async () => {
  const folder = mkdtempSync(join(tmpdir(), 'host-'));
  const [site, out] = [join(folder, 'site'), join(folder, 'out')];
  const put = (name, content = name) => (mkdirSync(dirname(join(site, name)), { recursive: true }), writeFileSync(join(site, name), content));
  try {
    await assert.rejects(makeHostFolder(site, out), /not a built site/);
    for (const name of ['index.html', 'assets/a.js', 'sf/models.json', 'sf/a.glb', 'sf/lamps.bin', 'textures/x.avif', 'audio/a.m4a', 'audio/manifest.json', 'ui/reel_av1.mp4']) put(name);
    put('version.txt', '42');
    await makeHostFolder(site, out);
    const files = readdirSync(out, { recursive: true }).filter((name) => statSync(join(out, name)).isFile()).sort();
    assert.deepEqual(files, ['404.html', '_headers', 'audio/a.m4a', 'sf/a.glb.gz', 'sf/lamps.bin.gz', 'textures/x.avif', 'ui/reel_av1.mp4', 'ui/sizes.json', 'version.txt']);
    assert.deepEqual(JSON.parse(readFileSync(join(out, 'ui/sizes.json'), 'utf8')), { '/ui/reel_av1.mp4': 'ui/reel_av1.mp4'.length });
    assert.equal(gunzipSync(readFileSync(join(out, 'sf/a.glb.gz'))).toString(), 'sf/a.glb');
    assert.equal(readFileSync(join(out, 'version.txt'), 'utf8'), '42');
    assert.match(readFileSync(join(out, '_headers'), 'utf8'), /Access-Control-Allow-Origin: \*/);
    put('textures/huge.avif', Buffer.alloc(26 * 1024 ** 2));
    await assert.rejects(makeHostFolder(site, out), /25 MiB a file: textures\/huge\.avif/);
  } finally {
    rmSync(folder, { recursive: true });
  }
});

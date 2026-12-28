// The models' geometry is decoded in workers only where the browser lets a page start one (src/scene.js).
import assert from 'node:assert/strict';
import { test } from 'node:test';

let probe;
globalThis.window = { location: { search: '' } };
globalThis.Worker = class { constructor() { throw new Error('refused by the page\'s policy'); } };
const { MeshoptDecoder } = await import('three/addons/libs/meshopt_decoder.module.js');
const { startDecoderWorkers } = await import('../src/scene.js'); // must load though every worker is refused

test('workers are used once one has answered, and not before', () => {
  const used = [];
  const real = MeshoptDecoder.useWorkers;
  MeshoptDecoder.useWorkers = (count) => used.push(count);
  globalThis.Worker = class { constructor() { probe = this; } terminate() { this.gone = true; } };
  try {
    startDecoderWorkers();
    assert.deepEqual(used, []);
    probe.onerror?.({ preventDefault() {} }); // blocked, told later
    assert.deepEqual(used, []);
    startDecoderWorkers();
    probe.onmessage();
    assert.deepEqual(used, [2]);
    assert.ok(probe.gone);
  } finally {
    MeshoptDecoder.useWorkers = real;
  }
});

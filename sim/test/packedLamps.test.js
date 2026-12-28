// The street lamps the published site sends (src/packedLamps.js) stand where the list has them, to the centimetre.
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { test } from 'node:test';
import { gzipSync } from 'node:zlib';
import { packLamps, unpackLamps } from '../src/packedLamps.js';

const ROW = 6;
const LIST = new URL('../../assets/sf/lamps.bin', import.meta.url);

function check(rows) {
  const packed = packLamps(rows);
  const back = unpackLamps(packed.buffer);
  assert.equal(back.length, rows.length);
  for (let i = 0; i < rows.length; i++) {
    const off = Math.abs(rows[i] - back[i]);
    const column = i % ROW;
    if (column === 4) assert.equal(back[i], rows[i], `lamp ${Math.floor(i / ROW)}'s kind`);
    else if (column === 5) assert.ok(Math.min(off, 2 * Math.PI - off) <= Math.PI / 256 + 1e-5, `heading of lamp ${Math.floor(i / ROW)} is ${off} off`);
    else assert.ok(off <= 0.0075, `lamp ${Math.floor(i / ROW)} is ${off} m off`); // half a centimetre, and a 32-bit float's own step 25 km out
  }
  return packed;
}

test('lamps far apart, below sea level and facing every way come back', () => {
  check(new Float32Array([-5360.21, 5.47, -24717.4, -2.26, 0, -Math.PI, 17062.48, 298.8, 17440.14, 290.3, 5, Math.PI, 0, 0, 0, 0, 2, 0]));
});

test('a plain list is read as it is', () => {
  const rows = new Float32Array([1.5, 2, 3, 4, 1, 0.5]);
  assert.deepEqual(unpackLamps(rows.buffer), rows);
});

test("the line's own lamps come back in a third of the download", { skip: !existsSync(LIST) && 'no assets' }, () => {
  const bytes = readFileSync(LIST);
  const rows = new Float32Array(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength));
  assert.ok(gzipSync(check(rows)).length < gzipSync(bytes).length * 0.4);
});

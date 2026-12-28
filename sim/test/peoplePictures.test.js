import test from 'node:test';
import assert from 'node:assert/strict';
import { meanDifference, withPicture } from '../scripts/people-pictures.mjs';

test('only the picture of a people model changes', () => {
  const webp = 'EXT_texture_webp';
  const json = {
    buffers: [{ byteLength: 12 }],
    bufferViews: [{ buffer: 0, byteOffset: 0, byteLength: 4 }, { buffer: 0, byteOffset: 4, byteLength: 4 }, { buffer: 0, byteOffset: 8, byteLength: 4 }],
    images: [{ bufferView: 1, mimeType: 'image/webp', name: 'people_atlas' }],
    textures: [{ extensions: { [webp]: { source: 0 } } }],
    extensionsUsed: [webp],
  };
  const out = withPicture({ json, bin: Buffer.from('mesh....clip') }, Buffer.from('avif!'));
  const part = (i) => out.bin.subarray(out.json.bufferViews[i].byteOffset, out.json.bufferViews[i].byteOffset + out.json.bufferViews[i].byteLength).toString();
  assert.deepEqual([part(0), part(1), part(2)], ['mesh', 'avif!', 'clip']);
  assert.equal(out.json.bufferViews[2].byteOffset % 4, 0);
  assert.equal(out.json.buffers[0].byteLength, out.bin.length);
  assert.equal(out.json.images[0].mimeType, 'image/avif');
  assert.deepEqual(out.json.textures[0].extensions, { EXT_texture_avif: { source: 0 } });
  assert.deepEqual(out.json.extensionsUsed, ['EXT_texture_avif']);
  assert.equal(json.images[0].mimeType, 'image/webp', 'the model given is left as it was');
});

test('a picture of another build is told apart', () => {
  const picture = (value, alpha, width = 1) => ({ data: Buffer.from([value, value, value, alpha]), info: { width, height: 1 } });
  assert.equal(meanDifference(picture(10, 255), picture(14, 255)), 4);
  assert.equal(meanDifference(picture(10, 0), picture(200, 255)), 0, 'the see-through part does not count');
  assert.equal(meanDifference(picture(10, 255), picture(10, 255, 2)), Infinity);
});

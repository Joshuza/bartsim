// Nothing the sim draws stands inside the train's path. scripts/intrusions.mjs sweeps
// the car outline plus 5 cm along every centerline the player drives (both directions of the
// Yellow and Red routes) through every non-station model in assets/sf/models.json, and reports each
// intrusion with its line, s, model and mesh. Station models are clearance.test.js's. Takes about
// 40 s.
//
// Faults already logged are listed in KNOWN, so they show as TODO with the details
// rather than failing the suite while their models are rebuilt; anything else fails, which
// includes the whole SFO, Millbrae and San Bruno area. Take an entry off once its
// model is fixed.
import assert from 'node:assert/strict';
import { existsSync } from 'node:fs';
import { test } from 'node:test';
import { checkIntrusions, describe, tracksBeside } from '../scripts/intrusions.mjs';

const ASSETS = new URL('../../assets/', import.meta.url);
const haveAssets = ['sf/models.json', 'sf/centerline_red.json', 'train/fotf_d_car.glb'].every((f) => existsSync(new URL(f, ASSETS)));

const KNOWN = []; // { what, url: /file/, mesh: /name/ }
const knownOf = (i) => KNOWN.find((k) => k.url.test(i.url) && k.mesh.test(i.mesh));

if (haveAssets) {
  test('a line or a pattern that matches nothing is an error, not a clean result', async () => {
    await assert.rejects(checkIntrusions({ only: ['purple'] }), /no line called purple/);
    await assert.rejects(checkIntrusions({ models: /no such model/ }), /no model matches/);
  });
  const found = await checkIntrusions();
  for (const k of KNOWN) {
    const mine = found.filter((i) => knownOf(i) === k);
    test(`known fault: ${k.what}`, { todo: mine.length > 0 && `known fault: ${k.what}` }, () => {
      assert.deepEqual(mine.map(describe), []);
    });
  }
  test('nothing else stands inside the train outline on any line', () => {
    assert.deepEqual(found.filter((i) => !knownOf(i)).map(describe), []);
  });
  // Tracks beside ours that no train of ours runs on yet: the trains we meet will.
  const beside = await checkIntrusions({ beside: true });
  const standsOn = (track, before = Infinity) => beside.filter((i) => i.centerline.startsWith(track) && i.sFrom < before).map(describe);
  test('nothing stands on the second track to Millbrae', () => {
    const END_WALL_S = 1082; // the rails stop at s 1082.4, where a wall closes the tunnel (300 m in)
    assert.deepEqual(standsOn('track_leg2', END_WALL_S), []);
  });
  test('nothing stands on Millbrae station\'s second track into the tunnel to its switch', () => {
    assert.deepEqual(standsOn('track_mb_station'), []); // the box is widened over it, with no plate or face across it
  });
  test('nothing stands on the Oakland wye\'s four tracks to Lake Merritt', () => {
    const legs = tracksBeside().filter(({ name }) => name.startsWith('track_wye_'));
    assert.equal(legs.length, 4);
    for (const { name, track } of legs) {
      const inside = beside.filter((i) => i.centerline === name && i.sTo > track.start + 1 && i.sFrom < track.length - 1); // a black wall closes the far end
      assert.deepEqual(inside.map(describe), []);
    }
  });
} else {
  test('intrusion check', { skip: 'no assets' }, () => {});
}

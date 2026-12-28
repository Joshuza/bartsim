// No car of a passing or standing train comes within 5 cm of a station model (walls, canopies,
// columns, stairs), or within 1 cm of the top of the platform's own edge, beside either track
// (scripts/clearance.mjs sweeps the train through every station in assets/sf/models.json in 0.5 m
// steps). A shut door at rest stands no more than 3 in from a straight platform edge (49 CFR
// 38.53(d)(1)); the tracks over that today are in fixtures/door_gaps.json and may not get wider.
// Takes about a minute.
// A station that has nothing near the swept track fails too: swept on the wrong tracks it would
// find nothing and pass.
//
// A station listed in MODEL_FAULTS shows its failures as TODO with the details rather than failing
// the suite while its model is rebuilt; a station not listed must pass. Take a station off the list
// once its model is fixed.
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { test } from 'node:test';
import { CLEAR_M, DOOR_GAP_MAX_M, EDGE_CLEAR_M, bandHalfWidths, carOutline, checkStations, doorVerdict, platformEdges, verdict } from '../scripts/clearance.mjs';

const ASSETS = new URL('../../assets/', import.meta.url);
const haveAssets = ['sf/models.json', 'sf/centerline.json', 'sf/centerline_other.json', 'sf/centerline_red_millbrae.json', 'sf/centerline_red_toward_millbrae.json', 'train/fotf_d_car.glb', 'train/fotf_e_car.glb'].every((f) => existsSync(new URL(f, ASSETS)));
const MODEL_FAULTS = new Map([ // station, and a short name for its fault
]);
const DOOR_WIDE = JSON.parse(readFileSync(new URL('../fixtures/door_gaps.json', import.meta.url))).wide; // cm today
const DOOR_SLACK_CM = 0.5; // a track on the list may move this much before the test counts it as wider

test('the car model is as wide as the real car', { skip: !haveAssets && 'no car models' }, () => {
  // 126 in at the carbody, 130 in across the closed doors, which open "less than an inch outward":
  // bart.gov "System Facts" and bart.gov/node/22131 (docs/car-differences.md).
  const { halfWidth, doorPush, bodyHalfWidth } = carOutline();
  const acrossDoors = Math.max(...halfWidth) - doorPush;
  assert.ok(Math.abs(bodyHalfWidth - (126 * 0.0254) / 2) < 0.01, `body half width ${bodyHalfWidth.toFixed(3)} m`);
  assert.ok(Math.abs(acrossDoors - (130 * 0.0254) / 2) < 0.01, `half width across the doors ${acrossDoors.toFixed(3)} m`);
  assert.ok(doorPush < 0.0254, `doors push out ${doorPush.toFixed(3)} m`);
});

test('a station that no track passes is not cleared', () => {
  assert.equal(verdict({ gap: Infinity }), 'NOT SEEN');
  assert.equal(verdict({ gap: CLEAR_M - 0.001 }), 'TOO CLOSE');
  assert.equal(verdict({ gap: CLEAR_M }), 'ok');
  assert.equal(verdict({ gap: EDGE_CLEAR_M, clear: EDGE_CLEAR_M }), 'ok');
  assert.equal(verdict({ gap: EDGE_CLEAR_M - 0.001, clear: EDGE_CLEAR_M }), 'TOO CLOSE');
});

test('a slanted triangle gives each height band its own width, not only its corners', () => {
  // one triangle from 1 cm to 14 cm up: bands 0 to 5, 5 to 10 and 10 to 15 cm; its long edge leans out 0.6 m over 13 cm
  const widths = bandHalfWidths([[[1.0, 0.01, 0], [1.6, 0.14, 0], [1.0, 0.14, 0]]]);
  assert.deepEqual(widths.map((w) => Math.round(w * 1e4) / 1e4), [1.1846, 1.4154, 1.6]);
});

test('a wall ledge 7 cm deep is not taken for a platform, a platform half a metre deep is', () => {
  // left: a platform top at 1.00 m from 1.66 m out; right: a ledge at 0.95 m from 1.81 to 1.88 m out (Montgomery's dado)
  const across = (side, top, from, to) => Array.from({ length: 61 * 8 }, (_, i) => ({ s: Math.floor(i / 8), l: side * (from + ((to - from) * (i % 8)) / 7), h: top, flatUp: true }));
  const edges = platformEdges([...across(1, 1.0, 1.66, 2.19), ...across(-1, 0.95, 1.81, 1.88)]);
  assert.deepEqual(edges.map((e) => [e.side, e.top]), [[1, 1.0]]);
  assert.ok(Math.abs(edges[0].line[0].l - 1.66) < 1e-9);
});

test('a shut door more than 3 in from a straight platform is too wide (49 CFR 38.53(d)(1))', () => {
  assert.equal(doorVerdict({ straight: null }), 'no straight platform');
  assert.equal(doorVerdict({ straight: { gap: DOOR_GAP_MAX_M } }), 'ok');
  assert.equal(doorVerdict({ straight: { gap: DOOR_GAP_MAX_M + 0.001 } }), 'TOO WIDE');
});

if (haveAssets) {
  const { results } = await checkStations();
  test('every station model is swept on both Red Line tracks, the elevated ones too', () => {
    const stations = JSON.parse(readFileSync(new URL('sf/models.json', ASSETS))).models.filter((m) => m.url.startsWith('sf/stations/'));
    const names = new Set(stations.map((m) => m.name)); // SFO's terminal end is a model of its own
    assert.equal(names.size, 24);
    for (const name of names) {
      const red = results.filter((r) => r.station === name && r.track.startsWith('red'));
      assert.deepEqual(red.map((r) => r.track), ['red north', 'red toward Millbrae'], name);
    }
  });
  test('a station name that is not in the list is an error', () => assert.rejects(checkStations(['No Such Station']), /no station/));
  for (const r of results) {
    const known = MODEL_FAULTS.has(r.station);
    test(`${r.station}, ${r.track} track: cars stay ${CLEAR_M * 100} cm clear, ${EDGE_CLEAR_M * 100} cm at the platform edge`, { todo: known && `known station model fault: ${MODEL_FAULTS.get(r.station)}` }, () => {
      const detail = r.hits.slice(0, 6).map((h) => `${h.gap.toFixed(3)} m at s ${h.sFrom.toFixed(0)} to ${h.sTo.toFixed(0)}, ${h.l.toFixed(2)} m left, ${h.name}`).join('; ');
      assert.equal(verdict(r), 'ok', `closest ${r.gap.toFixed(3)} m: ${detail}`);
    });
    test(`${r.station}, ${r.track} track: a platform edge is found beside the track`, () => {
      assert.ok(r.platforms.length > 0, 'no platform top found 1.45 to 1.85 m from the track');
    });
    const key = `${r.station} | ${r.track}`;
    const listed = DOOR_WIDE[key];
    const gapCm = (r.door.straight?.gap ?? 0) * 100;
    const where = r.door.straight ? ` at s ${r.door.straight.s.toFixed(0)}` : '';
    if (listed !== undefined) {
      test(`${key}: a shut door stands no farther from a straight platform than the ${listed} cm listed (3 in wanted)`, () => {
        assert.ok(gapCm <= listed + DOOR_SLACK_CM, `${gapCm.toFixed(1)} cm${where}`);
      });
    } else {
      test(`${key}: a shut door stands within 3 in of a straight platform edge`, () => {
        assert.equal(doorVerdict(r.door) === 'TOO WIDE' ? `${gapCm.toFixed(1)} cm${where}` : 'ok', 'ok');
      });
    }
  }
}

// The cab turns into curves evenly (src/consist.js noseDirection). The centerline is a point every
// 2 m, so its direction changes in small corners. A cab aimed along one 2 m piece of it twitched at every
// corner, by up to 2 degrees on the southbound flyover at SFO.
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { test } from 'node:test';
import { CAR } from '../src/config.js';
import { noseDirection } from '../src/consist.js';
import { chainCenterlines, createTrack } from '../src/track.js';

const SF = new URL('../../assets/sf/', import.meta.url);
const read = (name) => JSON.parse(readFileSync(new URL(name, SF)));
const DEG = 180 / Math.PI;

function headingAt(track, s) {
  const [x, , z] = noseDirection(track, s, CAR.headingSpanM);
  return Math.atan2(x, z) * DEG;
}

const turn = (a, b) => ((b - a + 540) % 360) - 180;

/** A straight line that bends 2 degrees at one point, 200 m along. */
function bentLine() {
  const points = [];
  for (let s = 0; s <= 400; s += 2) {
    const past = Math.max(s - 200, 0);
    points.push([s, Math.min(s, 200) + past * Math.cos(2 / DEG), past * Math.sin(2 / DEG), 0]);
  }
  return createTrack({ points, stations: [{ name: 'A', s_center: 0 }, { name: 'B', s_center: 400 }] });
}

test('the cab takes a corner in the track gradually, starting before the nose reaches it', () => {
  const track = bentLine();
  let most = 0;
  for (let s = 150; s < 250; s += 0.5) most = Math.max(most, Math.abs(turn(headingAt(track, s), headingAt(track, s + 0.5))));
  assert.ok(most < 0.2, `turned ${most.toFixed(2)} degrees within half a metre`);
  const halfway = Math.abs(turn(headingAt(track, 150), headingAt(track, 200)));
  assert.ok(Math.abs(halfway - 1) < 0.1, `half of the 2 degrees should be turned at the corner, not ${halfway.toFixed(2)}`);
});

test('the cab stays pointed along the track at the buffers of a line that folds back', { skip: !existsSync(new URL('centerline_red.json', SF)) }, () => {
  const track = createTrack(chainCenterlines(read('centerline_red_millbrae.json'), read('centerline_red.json')));
  const end = track.endAhead(track.start + 10);
  for (let s = end - 30; s <= end; s += 1) {
    assert.ok(Math.abs(turn(headingAt(track, end - 40), headingAt(track, s))) < 10, `swung round ${(end - s).toFixed(0)} m short of the buffers`);
  }
});

test('no jerk in the cab on either way over the Red Line', { skip: !existsSync(new URL('centerline_red.json', SF)) }, () => {
  for (const name of ['centerline_red.json', 'centerline_red_toward_millbrae.json']) {
    const track = createTrack(read(name));
    let worst = [0, 0];
    let last = headingAt(track, track.start + 20);
    let lastTurn = 0;
    for (let s = track.start + 21; s < track.length - 20; s += 1) {
      const now = headingAt(track, s);
      const turned = turn(last, now);
      if (Math.abs(turned - lastTurn) > worst[0]) worst = [Math.abs(turned - lastTurn), s];
      [last, lastTurn] = [now, turned];
    }
    assert.ok(worst[0] < 0.35, `${name}: the turn changes by ${worst[0].toFixed(2)} degrees in a metre at s ${worst[1].toFixed(0)}`);
  }
});

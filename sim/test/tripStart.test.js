// What a trip's first view waits for (src/tripStart.js).
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { openInPicture, opensInView, opensSoon, skyCanWait, skyWanted, tripModels } from '../src/tripStart.js';

const track = {
  start: 0, length: 20000, modelS: (s) => s,
  stations: [{ s_platform_start: 2000, s_platform_end: 2200 }, { s_platform_start: 9000, s_platform_end: 9200 }],
};
const open = [[0, 1400], [12000, 20000]]; // open air behind, then not again for 10 km
const list = [
  { url: 'station', kind: 'station', s0: 1990, s1: 2210 },
  { url: 'next_tunnel', kind: 'tunnel', s0: 2210, s1: 4000 },
  { url: 'far_tunnel', kind: 'tunnel', s0: 4000, s1: 6000 },
  { url: 'hills', kind: 'terrain', s0: -1e6, s1: 1e6 },
  { url: 'other_line', kind: 'track', s0: 2000, s1: 3000, route: 'yellow' },
  { url: 'past_the_end', kind: 'station', s0: 12000, s1: 12200 },
];
const urls = (models) => models.map((m) => m.url);

test('a trip fetches only what it passes, on its own line', () => {
  assert.deepEqual(urls(tripModels(list, track, 'red')), ['station', 'next_tunnel', 'far_tunnel', 'hills']);
});

test('the tracks in view past the end of the line are fetched, though no train of the trip runs on them', () => {
  const shorter = { ...track, length: 9210 }; // the line ends at its last platform, as at Richmond
  const beyond = [{ url: 'yard_lead', kind: 'track', s0: 9211, s1: 9600 }, { url: 'far_yard', kind: 'track', s0: 9900, s1: 10000 }];
  assert.deepEqual(urls(tripModels(beyond, shorter, 'red')), ['yard_lead']);
});

test('what stands in the open air is fetched before the train comes out into it, not behind it', () => {
  assert.equal(opensInView(open, 2200), false);
  assert.equal(opensSoon(open, 2200), false);
  assert.equal(opensSoon(open, 9500), true);
  assert.equal(opensSoon(open, 15000), true);
});

test('deep enough in a tunnel, the open air is drawn only while a mouth near by is in the picture', () => {
  const at = (s) => [s, 0, 0]; // the track runs along x
  const lookingAhead = (camX) => (x, y, z, r) => x + r > camX; // the picture holds what lies ahead of the camera
  const lookingBack = (camX) => (x, y, z, r) => x - r < camX;
  assert.equal(openInPicture(open, 1500, at, lookingAhead(1500)), false, 'the mouth 100 m behind the cab');
  assert.equal(openInPicture(open, 1500, at, lookingBack(1500)), true, 'turned round toward it');
  assert.equal(openInPicture(open, 1430, at, lookingAhead(1430)), true, 'within the 40 m round the mouth that daylight and its shadows reach');
  assert.equal(openInPicture(open, 11500, at, lookingAhead(11500)), true, 'the next mouth ahead');
  assert.equal(openInPicture(open, 800, at, () => false), true, 'out in the open');
  assert.equal(openInPicture(open, 2100, at, lookingBack(2100)), false, 'a mouth 700 m off is past what can be seen');
});

test('the sky waits for the first stop only where no daylight comes near before it', () => {
  const line = (...ends) => ({ stations: ends.map((s_platform_end) => ({ s_platform_end })) });
  const far = [[0, 1400], [12000, 20000]];
  assert.equal(skyCanWait(far, line(3000, 5000, 7000), 3000), true, 'the start and the first stop are deep in the tunnel');
  assert.equal(skyCanWait(far, line(2200, 5000), 2200), false, 'a mouth 800 m behind the start, where an outside camera may look');
  assert.equal(skyCanWait(far, line(8000, 9500), 8000), false, 'the first stop is 2.5 km before the open air');
  assert.equal(skyCanWait(far, line(5000, 13000), 5000), false, 'the first stop is in the open');
});

test('a sky that waited is asked for at the first stop, and before that when open air comes near', () => {
  const far = [[0, 1400], [12000, 20000]];
  assert.equal(skyWanted(far, { s: 3000, v: 0 }, 3000, 3000), false, 'still standing at the start');
  assert.equal(skyWanted(far, { s: 4000, v: 20 }, 3000, 4000), false, 'under way');
  assert.equal(skyWanted(far, { s: 5000, v: 0 }, 3000, 5000), true, 'at the first stop');
  assert.equal(skyWanted(far, { s: 9001, v: 30 }, 3000, 9001), true, 'run through the stop, with the open air 3 km ahead');
  assert.equal(skyWanted(far, { s: 4000, v: 20 }, 3000, 1900), true, 'a camera that sees the mouth behind');
});

// The far side of an island platform is for trains only where trains the other way stop at it. At MacArthur they stop at the
// next platform over, and at SFO on the player's own track; there riders waited, boarded and got off over an empty track.
// The real line each way, with the other way's centre line as the game loads it. Run with: npm test
import assert from 'node:assert/strict';
import test from 'node:test';
import * as THREE from 'three';
import { CAR, OTHER_TRAINS, STOP } from '../src/config.js';
import { stopsBeside } from '../src/otherTrainsSchedule.js';
import { LOWER_LEVEL, PLATFORMS } from '../src/peoplePlacement.js';
import { asset, createPeople, floorOf, routeOf } from './peopleStage.js';

const [OPENS_S, SHUTS_S, SECONDS, FPS] = [6, 26, 40, 10];

/** One stop at every station of the route, a train at each track; what is wrong, a line for each station and kind. */
async function stopsOf(way) {
  const track = routeOf(way);
  const otherTrack = asset(OTHER_TRAINS[way].centerlineUrl);
  const scene = new THREE.Scene();
  const floor = Object.assign(new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1)), { name: 'station_floor' });
  Object.assign(floor.userData, { s0: -1e6, s1: 1e6 });
  scene.add(floor);
  const people = await createPeople(scene, track, { enabled: () => true, timeOfDay: () => '17:30', otherTrack });
  const camera = new THREE.PerspectiveCamera();
  const faults = new Set();
  const far = {}; // the stations with somebody on the far side
  let clock = 0;
  for (const [i, station] of track.stations.entries()) {
    const { name } = station;
    const place = way === 'south' && name + LOWER_LEVEL in PLATFORMS ? name + LOWER_LEVEL : name;
    const { platform } = floorOf(place);
    const farEdge = 2 * platform.centre - platform.edge;
    const flip = station.platform_side === 'right' ? -1 : 1;
    /** The point l metres across from the player's track, on the platform's side. */
    const across = (s, l) => {
      const [a, b] = [track.at(s, [0, 0, 0]), track.at(s + 1, [0, 0, 0])];
      const run = Math.hypot(b[0] - a[0], b[2] - a[2]);
      return [a[0] + (flip * l * (b[2] - a[2])) / run, a[1], a[2] - (flip * l * (b[0] - a[0])) / run];
    };
    const farTrack = platform.kind !== 'side' && stopsBeside(otherTrack, name, across(station.s_center, 2 * platform.centre));
    const front = track.stopPoint(station);
    const run = { target: i + 1, service: { line: 'Red' }, train: { s: front, v: 0 } };
    for (let k = 0; k < SECONDS * FPS; k++) {
      const t = k / FPS;
      const open = t >= OPENS_S && t < SHUTS_S;
      Object.assign(run, { clock: clock + t, phase: open ? 'dwell' : 'running', doors: open ? 'open' : 'closed' });
      const other = { id: `other ${name}`, stationName: name, standing: true, stoodS: t - OPENS_S + 5, standLeftS: SHUTS_S - t + 5, cars: CAR.count, model: CAR, destination: 'elsewhere', sMainFront: front - CAR.count * CAR.pitchM, doorTimes: STOP };
      people.update(run, open ? [other] : [], camera);
      for (const p of people.where()) {
        if (p.station !== name) continue;
        if (p.side === 'far') far[name] = true;
        if (p.side === 'far' && !farTrack) faults.add(`${place}: somebody is there for a train on the far side, where none stops`);
        if (platform.kind !== 'side' && p.l > farEdge + 0.1 && Math.abs(p.u - platform.top) < 0.05 && !farTrack) faults.add(`${place}: somebody ${p.state} stands past the far edge, over no train's track`);
      }
    }
    clock += SECONDS + 10;
  }
  return { faults: [...faults], far, names: track.stations.map((st) => st.name) };
}

for (const way of ['north', 'south']) {
  test(`going ${way}, everyone who waits, boards or gets off is beside a track where a train stops`, async () => {
    const { faults, far, names } = await stopsOf(way);
    assert.deepEqual(faults, []);
    const without = names.filter((name) => !far[name]).sort();
    assert.deepEqual(without, ['12th Street / Oakland City Center', '19th Street Oakland', 'El Cerrito Del Norte', 'El Cerrito Plaza', 'MacArthur', 'Millbrae', 'San Francisco International Airport', 'West Oakland'],
      'every other platform has riders for the trains the other way');
  });
}

test('without the other track the platforms are as they were: no other trains run then', async () => {
  const people = await createPeople(new THREE.Scene(), routeOf('north'), { enabled: () => true, timeOfDay: () => '17:30' });
  assert.equal(people.count, 0);
});

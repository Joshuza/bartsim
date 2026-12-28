// Passengers on the seats of the trains (src/riders.js).
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { STAND_CLEAR_M, aisleSpot, carLoad, chooseSeats, clearIn, leastTwinned, legLoad, legState, offTheWall, onwardPlace, roomiestSpot, perCarLoad, wayClearIn, seatsInPairs, showOutOfSight, sightClock, takeInto, tripLoad } from '../src/riderChoice.js';
import { looksApart, seededRandom } from '../src/peoplePlacement.js';

const asset = (path) => JSON.parse(readFileSync(new URL(`../../assets/${path}`, import.meta.url), 'utf8'));
const load = asset('people/rider_load.json');
const standing = asset('people/standing.json');

test('a car fills to the share asked for, one rider to a seat', () => {
  const seats = chooseSeats(56, 0.25, seededRandom(1));
  assert.equal(new Set(seats).size, 14);
  assert.ok(seats.every((seat) => seat >= 0 && seat < 56));
});

test('an empty car and a car without seats have no riders', () => {
  assert.deepEqual(chooseSeats(56, 0, seededRandom(1)), []);
  assert.deepEqual(chooseSeats(0, 1, seededRandom(1)), []);
});

test('a car with an odd number of seats only seats riders on real seats', () => {
  for (const seed of [1, 2, 3, 4, 5, 6, 7, 8]) {
    for (const share of [0.35, 1]) {
      const seats = chooseSeats(43, share, seededRandom(seed));
      assert.ok(seats.every((s) => Number.isInteger(s) && s >= 0 && s < 43), `seed ${seed}, share ${share}: ${seats}`);
      assert.equal(new Set(seats).size, seats.length);
    }
  }
});

test('seats come in the pairs they stand in, side by side and facing the same way, along the car, with lone seats last', () => {
  // as in the D car: a pair, a lone sideways seat, then a sideways pair along the wall [x, y, z, yaw]
  const row = [1.21, 0.99, -2.83, 3.14, 0.79, 0.99, -2.83, 3.14, 1.34, 0.99, -4.1, -1.57, 1.34, 0.99, -16.92, -1.57, 1.34, 0.99, -17.4, -1.57];
  const z = (r) => Array.from({ length: r.length / 4 }, (_, i) => r[4 * i + 2]);
  assert.deepEqual(z(seatsInPairs(row)), [-16.92, -17.4, -2.83, -2.83, -4.1]);
  assert.deepEqual([...seatsInPairs(row)].sort(), [...row].sort());
});

test('look-alikes in a car sit and stand apart, most of all while it is not full', () => {
  const looks = Array.from({ length: 13 }, (_, i) => i);
  for (const car of ['d', 'e']) {
    const glb = readFileSync(new URL(`../../assets/train/fotf_${car}_car.glb`, import.meta.url));
    const row = seatsInPairs(JSON.parse(glb.subarray(20, 20 + glb.readUInt32LE(12))).nodes.find((n) => n.extras?.riders).extras.riders);
    const stands = standing.cars[row.length / 4].places;
    const at = (list, i) => ({ s: list[4 * i + 2], l: list[4 * i], looks });
    for (const seed of [1, 2, 3, 4]) {
      const random = seededRandom(seed);
      const places = [...chooseSeats(row.length / 4, 1, random).map((seat) => at(row, seat)), ...Array.from({ length: stands.length / 4 }, (_, i) => at(stands, i))];
      const dealt = looksApart(places, random);
      // the sitting and the standing one of a look were 0.7 m apart in a full car
      places.forEach((a, i) => places.slice(0, i).forEach((b, j) => {
        if (dealt[i] === dealt[j]) assert.ok(Math.hypot(a.s - b.s, a.l - b.l) > (i < 13 ? 12 : 1.5), `${car} car, seed ${seed}: riders ${j} and ${i}`);
      }));
    }
  }
});

test('the riders of a car come in the order it fills, one to a pair first, so a capped draw shows a car evenly', () => {
  const pairs = chooseSeats(52, 1, seededRandom(7)).map((seat) => Math.floor(seat / 2));
  assert.equal(new Set(pairs.slice(0, 26)).size, 26);
});

test('nobody sits beside a stranger while another pair of seats is empty', () => {
  const pairs = (share) => chooseSeats(56, share, seededRandom(5)).map((seat) => Math.floor(seat / 2));
  assert.equal(new Set(pairs(0.5)).size, 28);
  assert.equal(new Set(chooseSeats(56, 1, seededRandom(5))).size, 56);
});

test('a trip through downtown is fullest in the rush hour and nearly empty at night (BART load per car)', () => {
  const north = load.stations; // Millbrae to Richmond
  const at = (hours, way = 'north', stations = north) => tripLoad(load, stations, way, hours);
  const day = Array.from({ length: 24 }, (_, h) => at(h));
  assert.ok([16, 17].includes(day.indexOf(Math.max(...day))), `busiest at ${day.indexOf(Math.max(...day))}:00`);
  assert.ok(at(17.5) > 40 && at(17.5) < 80, `17:30: ${at(17.5)}`); // BART's Red line averages 45.5 a car at 17:00
  assert.ok(at(2) < 10 && at(12.5) > at(22));
  assert.ok(at(17.5, 'north', ['Montgomery Street', 'Embarcadero', 'West Oakland']) > at(17.5, 'north', ['North Berkeley', 'El Cerrito Plaza', 'Richmond']));
  assert.equal(tripLoad(load, ['Nowhere', 'Else'], 'north', 8), 0);
});

test('a car carries the riders of the stretch it is on: downtown at 17:30 is full and the Richmond end is not', () => {
  // BART's 2025 load at peak crossings is 74.5 riders a car; rider_load.json
  // puts the Red line's busiest stretches, leaving Montgomery St and Embarcadero toward Richmond, at about that.
  const downtown = legLoad(load, 'Montgomery Street', 'north', 17.5);
  assert.ok(downtown > 70 && downtown < 120, `leaving Montgomery St at 17:30: ${downtown}`);
  assert.ok(downtown > 1.5 * tripLoad(load, load.stations, 'north', 17.5), 'fuller than the whole trip on average');
  assert.ok(legLoad(load, 'El Cerrito Del Norte', 'north', 17.5) < downtown / 2);
  assert.equal(legLoad(load, 'Richmond', 'north', 17.5), 0, 'nobody rides on past the end');
  assert.equal(legLoad(load, 'Nowhere', 'north', 17.5), 0);
  const hourly = load.north['Montgomery Street'];
  assert.equal(legLoad(load, 'Montgomery Street', 'north', 17.5), hourly[17], 'at the middle of an hour, that hour as counted');
  assert.equal(legLoad(load, 'Montgomery Street', 'north', 18), (hourly[17] + hourly[18]) / 2, 'between two middles, both');
});

test('riders step off when the doors open and on when they shut, and keep the stretch behind until then', () => {
  const per = [10, 60, 30]; // riders per car on the stretch from each station
  const ahead = (i) => per[i];
  let leg = legState(null, { at: 0, doors: 'closed', moving: true }, ahead);
  assert.equal(leg.base, 10);
  leg = legState(leg, { at: 1, doors: 'closed', moving: false }, ahead);
  assert.equal(leg.base, 10, 'arrived, doors still shut: the stretch behind');
  leg = legState(leg, { at: 1, doors: 'open', moving: false }, ahead);
  assert.equal(leg.base, 10, 'open: the fewer of the two');
  leg = legState(leg, { at: 1, doors: 'closing', moving: false }, ahead);
  leg = legState(leg, { at: 1, doors: 'closed', moving: false }, ahead);
  assert.equal(leg.base, 60, 'shut: the stretch ahead');
  leg = legState(leg, { at: 2, doors: 'open', moving: false }, ahead);
  assert.equal(leg.base, 30, 'getting off before anyone gets on');
  leg = legState(leg, { at: 2, doors: 'closed', moving: true }, ahead);
  assert.equal(leg.base, 30);
  const passed = legState(legState(null, { at: 0, doors: 'closed', moving: true }, ahead), { at: 1, doors: 'closed', moving: true }, ahead);
  assert.equal(passed.base, 60, 'run through without the doors open: the stretch ahead');
});

test('the cars of one train carry different loads around its average', () => {
  const cars = Array.from({ length: 200 }, (_, i) => carLoad(40, seededRandom(i + 1)));
  assert.ok(Math.min(...cars) >= 30 && Math.max(...cars) <= 50 && new Set(cars).size > 5);
});

/** The seats of a car model, from its saloon node in the GLB's JSON chunk. */
function seatsOf(name) {
  const glb = readFileSync(new URL(`../../assets/train/${name}`, import.meta.url));
  const nodes = JSON.parse(glb.subarray(20, 20 + glb.readUInt32LE(12)).toString('utf8')).nodes;
  return nodes.find((n) => n.name === 'saloon').extras.riders;
}

test('every standing place is clear of the seats and of the other standers, in both cars', () => {
  for (const name of ['fotf_d_car.glb', 'fotf_e_car.glb']) {
    const seats = seatsOf(name);
    const { places, holds } = standing.cars[seats.length / 4];
    assert.ok(places.length >= 4 * 20, `${name}: ${places.length / 4} standing places`);
    assert.equal(holds.length, places.length / 4);
    assert.ok(holds.every((h) => ['', 'pole', 'up'].includes(h)) && holds.includes('pole') && holds.includes('up'));
    for (let i = 0; i < places.length; i += 4) {
      const [x, , z] = places.slice(i, i + 4);
      for (let k = 0; k < seats.length; k += 4) assert.ok(Math.hypot(x - seats[k], z - seats[k + 2]) > 0.3, `${name}: place ${i / 4} on seat ${k / 4}`);
      for (let k = 0; k < i; k += 4) assert.ok(Math.hypot(x - places[k], z - places[k + 2]) >= 0.5, `${name}: places ${k / 4} and ${i / 4}`);
      assert.ok(Math.abs(x) < 1.35, `${name}: place ${i / 4} in the wall`);
    }
  }
});

test('someone with their back to the wall stands off it by as much as their backpack needs, and hands free only there', () => {
  assert.equal(offTheWall([0, 1, 0.2, 0, 1.4, -0.1]), 0, 'a flat back stays where it is');
  const pack = [0, 1.4, -0.4];
  const moved = offTheWall(pack);
  assert.ok(moved > 0.17 && moved < 0.2, `${moved} m`);
  assert.ok(offTheWall([0, 1.4, -0.4 + moved]) < 1e-9);
  for (const [car, { places, holds }] of Object.entries(standing.cars))
    holds.forEach((hold, i) => hold || assert.ok(Math.abs(places[4 * i]) > 1 && Math.abs(places[4 * i]) < 1.194 && Math.abs(places[4 * i + 3] + Math.sign(places[4 * i]) * (Math.PI / 2)) < 0.01, `${car}: place ${i}`));
});

test('the same people ride a shorter or longer train than BART ran, so each car holds more or fewer', () => {
  // BART's load per car was counted on its own trains: 5 cars off peak, 10 at the peaks.
  assert.equal(perCarLoad(20, 10, 10), 20);
  assert.equal(perCarLoad(20, 10, 5), 40, 'half the cars, twice as full');
  assert.equal(perCarLoad(12, 5, 8), 7.5, 'off peak in an 8-car train');
  assert.equal(perCarLoad(12, undefined, 8), 12, 'with no length known, as counted');
});

test('the saloon\'s pictures in its windows measure riders from the eye of the frame just drawn, so the glass shows the same people', async () => {
  const THREE = await import('three');
  const { seenFrom } = await import('../src/carBatch.js');
  const eye = new THREE.Vector3();
  const seat = new THREE.PerspectiveCamera();
  seat.position.set(3, 2, 1);
  seat.updateMatrixWorld();
  assert.deepEqual(seenFrom(seat, eye).toArray(), [3, 2, 1]);
  const photo = new THREE.CubeCamera(0.1, 50, new THREE.WebGLCubeRenderTarget(4));
  photo.position.set(9, 9, 9);
  photo.updateMatrixWorld();
  assert.deepEqual(seenFrom(photo.children[0], eye).toArray(), [3, 2, 1], 'a side of the picture keeps the seat\'s eye');
  // A window's mirror is drawn before the frame, when the train has moved on since the last one.
  const mirrored = Object.assign(new THREE.PerspectiveCamera(), { userData: { mirror: new THREE.Vector3(3, 2, 1.5) } });
  mirrored.position.set(-7, 2, 1);
  mirrored.updateMatrixWorld();
  assert.deepEqual(seenFrom(mirrored, eye).toArray(), [3, 2, 1.5], 'a window\'s mirror measures from the seat as it is now');
});

/** The JSON chunk of a GLB file under assets/. */
const glbJson = (path) => {
  const glb = readFileSync(new URL(`../../assets/${path}`, import.meta.url));
  return JSON.parse(glb.subarray(20, 20 + glb.readUInt32LE(12)).toString('utf8'));
};

test('nobody rides in a cab: every seat and standing place keeps its rider behind the cab\'s back wall', () => {
  const people = glbJson('people/riders.glb');
  // how far each kind of body reaches from where it stands, x and z in its own frame, facing +z
  const box = (prefix) => {
    const reach = [Infinity, -Infinity, Infinity, -Infinity];
    for (const node of people.nodes.filter((n) => n.mesh !== undefined && n.name.startsWith(prefix))) {
      for (const { attributes } of people.meshes[node.mesh].primitives) {
        const { min, max } = people.accessors[attributes.POSITION];
        reach.splice(0, 4, Math.min(reach[0], min[0]), Math.max(reach[1], max[0]), Math.min(reach[2], min[2]), Math.max(reach[3], max[2]));
      }
    }
    return reach;
  };
  const seated = box('rider'), standingUp = box('stander');
  const frontOf = ([x, , z, turn], [x0, x1, z0, z1]) => Math.max(...[[x0, z0], [x0, z1], [x1, z0], [x1, z1]].map(([bx, bz]) => z - bx * Math.sin(turn) + bz * Math.cos(turn)));
  for (const name of ['fotf_d_car.glb', 'legacy_a_car.glb', 'legacy_c_car.glb']) {
    const json = glbJson(`train/${name}`);
    const cab = json.nodes.find((n) => n.name === 'cab_body');
    const back = Math.min(...json.meshes[cab.mesh].primitives.map(({ attributes }) => json.accessors[attributes.POSITION].min[2]));
    const saloon = json.nodes.find((n) => n.name === 'saloon');
    const seats = saloon.extras.riders;
    const { places } = standing.cars[saloon.extras.car ?? seats.length / 4];
    for (const [row, body, what] of [[seats, seated, 'seat'], [places, standingUp, 'standing place']]) {
      for (let i = 0; i < row.length; i += 4) {
        const front = frontOf(row.slice(i, i + 4), body);
        assert.ok(front < back, `${name}: ${what} ${i / 4} reaches ${front.toFixed(3)}, the cab's back wall stands at ${back.toFixed(3)}`);
      }
    }
  }
});

test('a car\'s riders step on and off one at a time, and only where no picture has had them in sight', () => {
  const car = {};
  assert.equal(showOutOfSight(car, 10, 0, () => false), 10, 'a car is filled the first time without waiting');
  // who is truly in sight, in the picture and in a window's mirror, at time t
  const truly = (i, t) => (i === 12 && t < 2) || (i === 30 && t > 1) || (i === 15 && t < 0.5);
  const seenWithin = (i, t) => { for (let past = t; past > t - 0.25; past -= 1 / 120) if (truly(i, past)) return true; return false; };
  let shown = 10;
  const ride = (want, from, to) => {
    for (let t = from; t < to; t += 1 / 60) {
      for (const pass of [(i) => truly(i, t) && i !== 15, (i) => i === 15 && truly(i, t)]) {
        const now = showOutOfSight(car, want, t, pass);
        assert.ok(Math.abs(now - shown) <= 24, 'a few at a time');
        for (let i = Math.min(shown, now); i < Math.max(shown, now); i++) assert.ok(!seenWithin(i, t), `rider ${i} came or went in sight at ${t.toFixed(2)} s`);
        shown = now;
      }
    }
  };
  ride(40, 0, 4);
  assert.equal(shown, 30, 'up to the first rider still in sight, who keeps the car as it is');
  ride(5, 4, 5);
  assert.equal(shown, 5, 'and off again once nobody sees them');
});

test('a boarder in sight becomes a rider where nobody stands, takes that place for good, and steps off only out of sight', () => {
  const at = (x, z) => ({ elements: [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, x, 0, z, 1] });
  // shown: a sitter and a stander in the aisle; not shown yet: a stander beside the boarder's spot, and two further on
  const car = { riders: [{ at: at(-0.9, -3), kind: 'sitting' }, { at: at(0, -5), kind: '' }, { at: at(0.1, -6.3), kind: '' }, { at: at(0, -7.2), kind: 'pole' }, { at: at(0.9, -7.5), kind: 'sitting' }, { at: at(0, -9.5), kind: 'up' }], shown: 2, want: 2, since: new Map() };
  showOutOfSight(car, 2, 0, () => false);
  assert.equal(clearIn(car, 0, -5.3), false, 'on top of the stander');
  assert.equal(clearIn(car, 0, -6.2), true);
  assert.equal(onwardPlace(car, 0, -5.3), 2, 'the nearest place clear of everyone shown, never a seat');
  assert.equal(onwardPlace(car, 0, -5.3, (x, z) => z < -7), 3, 'one the eye is too near is passed over');
  assert.equal(onwardPlace(car, 0, -1), -1, 'no standing place within reach');
  assert.ok(Math.abs(aisleSpot(car, 0, -5, () => true, [-10, 0]) + 5) >= STAND_CLEAR_M, 'then a spot along the aisle clear of the one there');
  assert.equal(aisleSpot(car, 0, -5, () => false), null, 'or none: let go as before');

  takeInto(car, { at: at(0, -6.2), kind: '', person: 4 });
  assert.equal(car.shown, 3, 'shown at once');
  assert.equal(car.riders[2].person, 4);
  assert.ok(car.riders.slice(car.shown).every(({ at: { elements: e } }) => Math.hypot(e[12], e[14] + 6.2) >= STAND_CLEAR_M), 'nobody steps on into where they stand');
  assert.equal(car.riders.length, 6 - 1 + 1, 'the place beside them is theirs now, the others stay');

  // the doors still open, the car keeps the two it had: the boarder steps off again, but only once out of sight
  let t = 0;
  for (; t < 3; t += 1 / 60) assert.equal(showOutOfSight(car, 2, t, (i) => i === 2), 3, 'in sight they stay');
  for (; t < 3.5; t += 1 / 60) showOutOfSight(car, 2, t, () => false);
  assert.equal(car.shown, 2);
});

// After a hitch the first picture drawn is often a window's or a mirror's, which does not have in sight a rider whom the
// player's picture does. Timed by the wall clock, that picture found them out of sight for long enough and changed them
// before the player's came (one just taken on lost their full body). A hitch moves the sight clock on a little only.
test('out of sight is timed by frames, so a hitch and a picture that misses a rider do not change them', () => {
  const tick = sightClock();
  assert.equal(tick(10), 0);
  assert.ok(Math.abs(tick(10.016) - 0.016) < 1e-9, 'it runs with the frames');
  assert.ok(tick(10.716) - 0.016 <= 0.1 + 1e-9, 'a hitch of 0.7 s counts as 0.1 s at most');
  const at = (x, z) => ({ elements: [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, x, 0, z, 1] });
  const car = { riders: [{ at: at(0, -5), kind: '' }, { at: at(0, -7), kind: '' }], shown: 2, want: 2, since: new Map() };
  const clock = sightClock();
  let t = 0;
  for (; t < 2; t += 1 / 60) showOutOfSight(car, 1, clock(t), (i) => i === 1); // the player sees the last one
  t += 0.6; // a hitch, and then a mirror's picture, which does not have them in sight
  assert.equal(showOutOfSight(car, 1, clock(t), () => false), 2, 'still there for the player');
  for (let k = 0; k < 30; k++) showOutOfSight(car, 1, clock((t += 1 / 60)), () => false);
  assert.equal(car.shown, 1, 'and gone once really out of sight');
});

test('of the riders who could get off, the one with no copy of their look near, in the car or on the platform, goes', () => {
  const at = (x, z) => ({ elements: [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, x, 0, z, 1] });
  // look 'a' stands at the door with its copy a seat ahead; look 'b' stands a little further from the door, its copy across the car
  const car = {
    shown: 4,
    riders: [
      { at: at(0, 0.5), look: 'a' }, { at: at(0, 1.0), look: 'b' },
      { at: at(0.5, 1.4), look: 'a' }, { at: at(0, 9), look: 'b' },
      { at: at(0, 2), look: 'a' }, // not shown: no copy
    ],
  };
  const lookOf = (rider) => rider.look;
  assert.equal(leastTwinned(car, [0, 1], lookOf), 1, 'the one whose copy is farther off');
  assert.equal(leastTwinned(car, [0], lookOf), 0, 'with one to choose from, that one');
  assert.equal(leastTwinned(car, [], lookOf), -1, 'and nobody from nobody');
  car.riders[3].look = 'c';
  assert.equal(leastTwinned(car, [0, 1], lookOf), 1, 'one with no copy at all goes before one with a copy');
  car.riders[2].look = 'c';
  assert.equal(leastTwinned(car, [0, 1], lookOf), 0, 'with no copies anywhere, the first (nearest the door)');
  assert.equal(leastTwinned(car, [0, 1], lookOf, (look) => (look === 'a' ? 0.8 : 5)), 1, 'nor one whose copy stands on the platform at the door');
});

test('with nowhere clear along the aisle, a boarder is sent to its roomiest spot within reach, the nearer of two', () => {
  const at = (x, z) => ({ at: { elements: [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, x, 0, z, 1] }, kind: '' });
  const car = { riders: [at(0, 0), at(0, 1)], shown: 2 };
  assert.ok(Math.abs(roomiestSpot(car, 0, 0.2, () => true, [-1.6, 1.6]) + 1.55) < 1e-9); // 1.55 m from the nearer rider
  assert.ok(Math.abs(roomiestSpot(car, 0, 0.2, (x, z) => z > 0, [-1.6, 1.6]) - 0.45) < 1e-9); // 0.45 there and at 1.45: the nearer
  assert.equal(roomiestSpot(car, 0, 0.2, () => false), null);
  assert.equal(roomiestSpot({ riders: [], shown: 0 }, 0, 0.3), 0.3); // an empty car: where they stand
});

test('a walk across a car passes its riders no nearer than PASS_M, nor nearer to one already close', () => {
  const at = (x, z) => ({ at: { elements: [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, x, 0, z, 1] }, kind: '' });
  const car = { riders: [at(0, 0)], shown: 1 };
  assert.equal(wayClearIn(car, 0.1, -1, 0.1, 1), false, 'straight through one standing in the aisle');
  assert.equal(wayClearIn(car, 0.45, -1, 0.45, 1), true, 'past them, shoulders clear');
  assert.equal(wayClearIn(car, 0, -1, 0, -0.5), true, 'stopping short of them');
  assert.equal(wayClearIn(car, 0.2, 0, 0.9, 0), true, 'away from one they stand beside');
  assert.equal(wayClearIn(car, 0.3, 0.1, -0.3, 0.1), false, 'across one they stand beside, nearer than they are');
  assert.equal(wayClearIn({ riders: [at(0, 0)], shown: 0 }, 0, -1, 0, 1), true, 'one not shown is not there');
});

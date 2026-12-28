import assert from 'node:assert/strict';
import { test } from 'node:test';
import { Vector3 } from 'three';
import { STEP_S, createFlow, shownD } from '../src/trafficFlow.js';
import { lampAt } from '../src/trafficSignals.js';
import { touching } from './flowWatch.js';

const EYE = new Vector3();
/** A lane of points every 12 m at most, through the corners given in metres east and north. */
function lane(corners, mph = 30, more = {}) {
  const points = [];
  corners.forEach(([x, y, v = mph], i) => {
    if (!i) return points.push(x, y, 0, v);
    const [x0, y0, v0 = mph] = corners[i - 1];
    const n = Math.ceil(Math.hypot(x - x0, y - y0) / 12);
    for (let k = 1; k <= n; k++) points.push(x0 + ((x - x0) * k) / n, y0 + ((y - y0) * k) / n, 0, v0 + ((v - v0) * k) / n);
  });
  return { trucks: false, gapS: 6, ...more, points };
}
/** Run the cars for `seconds` and call `look(flow, timeS)` after every step. */
function watch(flow, seconds, look, from = 43200) {
  for (let t = from; t < from + seconds; t += STEP_S) {
    flow.advance(t + 0.001, EYE);
    look(flow, t);
  }
}
const apart = (flow, t) => {
  const [hit] = touching(flow);
  assert.ok(!hit, hit && `at ${t.toFixed(1)}: ${hit.deep.toFixed(2)} m at ${hit.a.x.toFixed(0)}, ${hit.a.z.toFixed(0)}`);
};
const nose = (car) => car.d + car.lengthM / 2;

const CROSSING = [
  lane([[-300, -2.3], [300, -2.3]], 30, { stops: [{ at: 292, to: 308, crossing: 0, turn: 0 }] }),
  lane([[300, 2.3], [-300, 2.3]], 30, { stops: [{ at: 292, to: 308, crossing: 0, turn: 0 }] }),
  lane([[2.3, -300], [2.3, 300]], 30, { stops: [{ at: 292, to: 308, crossing: 0, turn: 1 }] }),
  lane([[-2.3, 300], [-2.3, -300]], 30, { stops: [{ at: 292, to: 308, crossing: 0, turn: 1 }] }),
];

test('at lights the cars queue at the line on red, and the two streets take turns without touching', () => {
  const flow = createFlow(CROSSING, [{ lights: true, offsetS: 0 }]);
  let longest = 0;
  const crossed = [0, 0, 0, 0];
  const last = new Map();
  watch(flow, 400, (_, t) => {
    apart(flow, t);
    const inside = flow.lanes.map((l) => l.cars.some((c) => nose(c) > 292.05 && c.d - c.lengthM / 2 < 308));
    assert.ok(!((inside[0] || inside[1]) && (inside[2] || inside[3])), `both streets on the crossing at ${t}`);
    flow.lanes.forEach((l, i) => {
      longest = Math.max(longest, l.cars.filter((c) => c.v < 0.5 && c.d < 292).length);
      for (const car of l.cars) {
        const before = last.get(car) ?? nose(car);
        if (before < 292 && nose(car) >= 292) {
          crossed[i] += 1;
          assert.notEqual(lampAt(l.stops[0].times, t), 'red', 'a car ran a red light');
        }
        last.set(car, nose(car));
      }
    });
  });
  assert.ok(longest >= 3, `the longest queue was ${longest}`);
  assert.ok(Math.min(...crossed) > 25, `cars through: ${crossed}`);
});

test('a queue moves off like a real one: about 1.9 s a car after a slow start', () => {
  const flow = createFlow([{ ...CROSSING[2], gapS: 1 }], [{ lights: true, offsetS: 0 }]);
  const times = [];
  let last = new Map();
  let green = null;
  watch(flow, 300, (_, t) => {
    const lit = lampAt(flow.lanes[0].stops[0].times, t);
    if (lit !== 'green') green = null;
    else if (green === null) times.push({ green: (green = t), at: [] });
    const now = new Map(flow.lanes[0].cars.map((c) => [c, nose(c)]));
    for (const [c, n] of now) if (n >= 292 && last.get(c) < 292) times.at(-1)?.at.push(t);
    last = now;
  });
  const full = times.filter(({ at }) => at.length >= 8);
  assert.ok(full.length >= 2);
  for (const { green: start, at } of full) {
    const each = (at[7] - at[3]) / 4; // the Highway Capacity Manual counts from the fourth car
    assert.ok(each > 1.6 && each < 2.5, `${each.toFixed(2)} s a car`);
    const lost = at[7] - start - 8 * each;
    assert.ok(lost > 0 && lost < 4, `${lost.toFixed(1)} s lost at the start`);
  }
});

test('nobody pulls hard enough to look wrong, at lights or behind a queue', () => {
  const flow = createFlow(CROSSING, [{ lights: true, offsetS: 12 }]);
  watch(flow, 300, () => {
    for (const l of flow.lanes) for (const c of l.cars) assert.ok(c.a < 2 && (c.a > -4.5 || c.ageS < 2), `${c.a.toFixed(1)} m/s2 at ${c.d.toFixed(0)}`);
  });
});

for (const [name, halts] of [['one street stops', [false, false, true, true]], ['everyone stops', [true, true, true, true]]]) {
  test(`at stop signs where ${name}, cars take turns and nobody waits for ever`, () => {
    const lanes = CROSSING.map((l, i) => ({ ...l, gapS: 9, stops: [{ ...l.stops[0], halt: halts[i] }] }));
    const flow = createFlow(lanes, [{ lights: false }]);
    let longest = 0;
    const halted = new Set();
    watch(flow, 400, (_, t) => {
      apart(flow, t);
      flow.lanes.forEach((l, i) => l.cars.forEach((c) => {
        longest = Math.max(longest, c.waits);
        if (c.waits > 0.3) halted.add(c);
        if (halts[i] && c.box && c.ageS > 1 && c.ageS < 9) assert.ok(halted.has(c), 'a car drove past its stop sign');
      }));
    });
    assert.ok(longest > 0.5 && longest < 45, `the longest wait was ${longest.toFixed(0)} s`);
  });
}

test('a ramp feeds into a freeway lane: the cars fall in line, none touch, and the road keeps moving', () => {
  const flow = createFlow([lane([[-900, 0], [900, 0]], 60, { gapS: 3, trucks: true }), lane([[-400, -60, 40], [-150, -4, 55], [-60, -1, 58], [0, 0, 60]], 60, { gapS: 9, into: [0, 900] })], []);
  let least = Infinity;
  let joined = 0;
  watch(flow, 300, (_, t) => {
    apart(flow, t);
    for (const c of flow.lanes[0].cars) {
      if (c.past) joined += 1;
      least = Math.min(least, c.v);
    }
  });
  assert.ok(joined > 100 && least > 10, `slowest ${least.toFixed(1)} m/s`);
});

test('some cars turn off onto a lane that leaves, and only they feed it', () => {
  const flow = createFlow([lane([[-400, 0], [400, 0]], 30), lane([[0, 0, 12], [8, -2, 12], [12, -8, 12], [13, -200, 25]], 25, { from: [0, 400, 0.4] })], []);
  const seen = new Set();
  watch(flow, 300, (_, t) => {
    apart(flow, t);
    for (const c of flow.lanes[1].cars) {
      if (c.ageS < 5 && t > 43205) assert.fail('a car appeared on the lane that leaves');
      seen.add(c);
    }
  });
  assert.ok(seen.size > 8, `${seen.size} turned off`);
});

test('a stopped clock stops the cars, and between steps they glide', () => {
  const flow = createFlow(CROSSING, [{ lights: true, offsetS: 0 }]);
  const at = () => flow.lanes.flatMap((l) => l.cars.map((c) => c.d));
  flow.advance(5000.02, EYE);
  const before = at();
  flow.advance(5000.02, EYE);
  assert.deepEqual(at(), before);
  const places = (share) => new Map(flow.lanes.flatMap((l) => l.cars.map((c) => [c, shownD(c, share)])));
  const last = places(1);
  flow.advance(5000.02 + STEP_S, EYE);
  for (const [car, d] of places(0)) if (last.has(car)) assert.ok(Math.abs(d - last.get(car)) < 1e-9);
});

test('lanes out of reach are asleep', () => {
  const flow = createFlow([lane([[5000, 0], [5400, 0]])], []);
  flow.advance(100, EYE);
  assert.equal(flow.lanes[0].cars.length, 0);
  flow.advance(101, new Vector3(5000, 0, 0));
  assert.ok(flow.lanes[0].cars.length > 0);
});

test('a jump to another place and time leaves no cars standing at the old one', () => {
  const flow = createFlow([lane([[0, 0], [400, 0]]), lane([[5000, 0], [5400, 0]])], []);
  flow.advance(100, EYE);
  assert.ok(flow.lanes[0].cars.length > 0);
  flow.advance(900, new Vector3(5000, 0, 0));
  assert.deepEqual(flow.lanes.map((l) => l.cars.length > 0), [false, true]);
});

test('two lanes drawn on one road share it: their cars fall in line and none touch', () => {
  const roads = [lane([[0, 0], [600, 0]], 30, { beside: [[1, 200, 600, 100]] }), lane([[100, -60], [160, -20], [200, 0.8], [600, 0.8]], 30)];
  const along = 72.1 + 45.1; // metres of the second lane before it comes onto the first
  roads[0].beside = [[1, 200, 600, 200 - along]];
  roads[1].beside = [[0, along, along + 400, along - 200]];
  const flow = createFlow(roads, []);
  let passed = 0;
  watch(flow, 240, () => {
    apart(flow);
    passed = Math.max(passed, flow.lanes[1].cars.filter((car) => car.d > 300).length);
  });
  assert.ok(passed > 0);
});

test('where a road just stops, no car comes or goes while the camera can see the place', () => {
  const flow = createFlow([lane([[-200, 0], [200, 0]], 30, { gapS: 3 })], []);
  const [road] = flow.lanes;
  let [seen, t] = [false, 43200];
  const run = (seconds) => {
    const [before, gone, come] = [new Set(road.cars), [], []];
    for (const until = t + seconds; t < until; t += STEP_S) {
      flow.advance(t + 0.001, EYE, () => seen);
      apart(flow, t);
      for (const car of before) if (!road.cars.includes(car)) { before.delete(car); gone.push(car); }
      for (const car of road.cars) if (!before.has(car)) { before.add(car); come.push(car); }
    }
    return { gone: gone.length, come: come.length };
  };
  run(40);
  seen = true;
  run(STEP_S * 12); // a car too close to stop may still be leaving
  assert.deepEqual(run(60), { gone: 0, come: 0 });
  assert.ok(road.cars.length > 3 && road.cars.every((car) => car.v < 0.1), 'they wait in a queue');
  seen = false;
  const after = run(60);
  assert.ok(after.gone > 3 && after.come > 3, 'and drive on when nobody looks');
});

test('two lines with no room for a car between them do not hold the cars for ever', () => {
  const stops = [{ at: 200, to: 216, crossing: 0, turn: 0, halt: true }, { at: 218, to: 234, crossing: 1, turn: 0 }];
  const flow = createFlow([lane([[0, 0], [500, 0]], 30, { stops, gapS: 8 })], [{ lights: false, offsetS: 0 }, { lights: true, offsetS: 20 }]);
  const over = new Set();
  watch(flow, 200, (_, t) => {
    apart(flow, t);
    for (const car of flow.lanes[0].cars) if (car.d > 240) over.add(car);
  });
  assert.ok(over.size > 12, `${over.size} cars got across`);
});

test('a clock set back by a moment holds the cars, and does not start them afresh', () => {
  const flow = createFlow([lane([[-300, 0], [300, 0]])], []);
  flow.advance(100, EYE);
  const cars = [...flow.lanes[0].cars];
  flow.advance(99.5, EYE);
  assert.deepEqual(flow.lanes[0].cars, cars);
});

test('a lane drawn far off has its cars: it wakes as far off as the level draws them, and beyond', () => {
  // Best draws moving cars to 1950 m; a lane woken only at 1500 m fills up in plain view.
  const far = () => createFlow([lane([[1800, 0], [2400, 0]], 60)], []);
  const best = far();
  best.advance(43200, EYE, undefined, Infinity, 1950 + 200);
  assert.ok(best.lanes[0].awake && best.lanes[0].cars.length >= 2, `${best.lanes[0].cars.length} cars at 1800 m on Best`);
  const high = far();
  high.advance(43200, EYE, undefined, Infinity, 1300 + 200);
  assert.ok(!high.lanes[0].awake, 'High draws to 1300 m and need not drive it');
  best.advance(43200.5, new Vector3(-600, 0, 0), undefined, Infinity, 1950 + 200);
  assert.ok(best.lanes[0].awake, 'nor does it empty while still in the picture (2400 m off, within 1.15 times its reach)');
});

test('a lane that runs into another just past a crossing: its cars wait before the crossing, not in it, when the merge is full', () => {
  // A goes east over B's crossing and ends 10 m past it, running into C, whose red light backs C's queue up to A
  const a = lane([[-300, 0], [18, 0]], 30, { gapS: 4, stops: [{ at: 292, to: 308, crossing: 0, turn: 0 }], into: [2, 0] });
  const b = lane([[0, -300], [0, 300]], 30, { gapS: 5, stops: [{ at: 292, to: 308, crossing: 0, turn: 1 }] });
  const c = lane([[18, 0], [500, 0]], 30, { gapS: 1e6, stops: [{ at: 40, to: 56, crossing: 1, turn: 0 }] });
  const flow = createFlow([a, b, c], [{ lights: true, offsetS: 0 }, { lights: true, offsetS: 17 }]);
  let blocking = 0;
  let crossed = 0;
  const merged = new Set();
  const last = new Map();
  watch(flow, 600, (_, t) => {
    for (const car of flow.lanes[2].cars) merged.add(car);
    for (const car of flow.lanes[0].cars) if (car.v < 0.3 && nose(car) > 292.05 && car.d - car.lengthM / 2 < 308) blocking += STEP_S;
    for (const car of flow.lanes[1].cars) {
      if ((last.get(car) ?? nose(car)) < 292 && nose(car) >= 292) crossed += 1;
      last.set(car, nose(car));
    }
  });
  assert.ok(blocking < 1, `cars stood ${blocking.toFixed(0)} s in the crossing`);
  assert.ok(crossed > 40, `${crossed} cars crossed on the other street`);
  assert.ok(merged.size > 75, `only ${merged.size} cars got into the lane past the crossing`);
});

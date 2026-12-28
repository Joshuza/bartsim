// Run with: npm test   (node --test)
// The whole Red Line by the rules alone, both ways: terminal to terminal in every operation and
// for two kinds of driver, then from every station. Every stop must be on the mark, with no penalty
// brake, no train left standing and every announcement in its order. The same trips in the browser
// are scripts/red-line-check.mjs.
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { test } from 'node:test';
import { orderFaults } from '../scripts/announcement-order.mjs';
import { createCues, updateCues } from '../src/audio/cues.js';
import { createRoute } from '../src/audio/route.js';
import { AUDIO, CAR, MPH, setCars, setTrain, STOP } from '../src/config.js';
import { closeDoors, moveHandle, openDoors } from '../src/operation.js';
import { createRun, stepRun } from '../src/run.js';
import { createTrack, loadChained } from '../src/track.js';
import { LINES } from '../src/ui/routes.js';
import { withTripStations } from '../src/ui/trip.js';

const DT = 1 / 20;
const MAX_RUN_S = 2 * 3600;
const STANDING_S = 15;
const asset = (url) => new URL(`../../assets${url}`, import.meta.url);
const { directions } = LINES.find((line) => line.id === 'red');
const skip = directions.every((d) => existsSync(asset(d.centerlineUrl))) ? false : 'centerlines not built';

/** The notch a driver on the handle asks for. A late one brakes for a lower speed command only once it shows. */
function notch(run, track, late) {
  const { train } = run;
  const left = track.stopPoint(track.stations[run.target]) - train.s;
  const need = train.v ** 2 / (2 * Math.max(left - 0.3, 0.2));
  const next = track.nextLowerLimit(train.s);
  const command = run.speedCommandMph * MPH;
  const slowing = !late && next && train.v > next.limit && train.v ** 2 - next.limit ** 2 > 2 * Math.max(1, next.s0 - train.s - train.v * 1.5);
  if (left <= 0.6) return -5;
  if (need > 0.95) return need > 1.15 ? -5 : -4;
  if (slowing || train.v > command + 0.45) return late ? -5 : -3;
  if (left < 12) return train.v < 1.2 ? 1 : train.v > 2 ? -1 : 0;
  if (need > 0.75) return Math.min(0, train.handle);
  return train.v < command - 1.3 ? 5 : train.v < command - 0.4 ? 1 : 0;
}

/** Drive a trip to the end of the line and list what went wrong. */
function drive(data, direction, from, operation, late = false) {
  const track = createTrack(withTripStations(data, { from, to: data.stations.length - 1 }));
  const route = createRoute(track, data, null);
  const run = createRun(track, { operation, limits: operation === 'manual', service: { ...AUDIO.service, ...direction.service, direction: direction.id } });
  const cues = createCues();
  const sounds = [];
  const faults = [];
  let braked = false;
  let standing = 0;
  while (run.phase !== 'finished' && run.clock < MAX_RUN_S) {
    if (run.held && operation !== 'auto') moveHandle(run, 1);
    else if (operation === 'manual' && run.phase === 'running' && !run.atMark) run.train.handle = run.train.penalty ? 0 : notch(run, track, late);
    if (run.canOpenDoors) openDoors(run);
    else if (run.canCloseDoors) closeDoors(run);
    stepRun(run, track, DT);
    const brake = run.train.penalty || run.train.emergency;
    if (brake && !braked) faults.push(`penalty brake at s ${Math.round(run.train.s)}`);
    braked = brake;
    standing = run.phase === 'running' && run.train.v === 0 && !run.atMark ? standing + DT : 0;
    if (Math.abs(standing - STANDING_S) < DT / 2) faults.push(`standing at s ${Math.round(run.train.s)}`);
    updateCues(cues, run, track, route);
    for (const e of cues.events) sounds.push({ type: e.type, station: e.station?.name ?? null });
  }
  const onMarkM = operation === 'manual' ? STOP.toleranceM : 0.1;
  for (const r of run.results) if (r.status !== 'ok' || Math.abs(r.errorM) > onMarkM) faults.push(`${r.station} ${r.status} ${r.errorM.toFixed(2)} m`);
  if (run.phase !== 'finished' || run.results.length !== track.stations.length - 1) faults.push(`ended at stop ${run.results.length} of ${track.stations.length - 1}`);
  return [...faults, ...orderFaults(sounds, track.stations.map((st) => st.name), { closingSaid: AUDIO.doorsClosingLeadS > 0 })];
}

const load = async (url) => JSON.parse(readFileSync(asset(url), 'utf8'));

test('a missing, repeated or misplaced announcement is named', () => {
  const said = (type, station = null) => ({ type, station });
  const leg = (b) => [said('train_next_station', b), said('platform_approaching', b), said('train_arriving', b)];
  const good = [said('train_welcome'), ...leg('B'), said('train_now_boarding', 'B'), said('platform_now_boarding', 'B'), said('train_doors_closing'), said('door_chime', 'B'), ...leg('C'), said('train_last_stop', 'C')];
  const without = (k) => good.filter((_, i) => i !== k);
  assert.deepEqual(orderFaults(good, ['A', 'B', 'C']), []);
  for (let k = 0; k < good.length; k += 1) assert.ok(orderFaults(without(k), ['A', 'B', 'C']).length, `without ${good[k].type}`);
  assert.equal(orderFaults([...good, said('train_last_stop', 'C')], ['A', 'B', 'C']).length, 1);
  assert.equal(orderFaults(good, ['A', 'B', 'D']).length, 1, 'the wrong station');
});

for (const direction of directions) {
  test(`the whole Red Line ${direction.toward}, in every operation`, { skip }, async () => {
    const data = await loadChained(direction.centerlineUrl, load);
    for (const operation of ['auto', 'semi', 'manual']) assert.deepEqual(drive(data, direction, 0, operation), [], operation);
  });

  test(`ten cars run the whole Red Line ${direction.toward}: at SFO they stop closer to the buffers`, { skip }, async () => {
    const data = await loadChained(direction.centerlineUrl, load);
    const cars = CAR.count;
    setCars(10);
    try {
      for (const operation of ['auto', 'manual']) assert.deepEqual(drive(data, direction, 0, operation), [], operation);
    } finally {
      setCars(cars);
    }
  });

  test(`the whole Red Line ${direction.toward} with ten legacy cars, in every operation`, { skip }, async () => {
    const data = await loadChained(direction.centerlineUrl, load);
    const cars = CAR.count;
    setTrain('legacy');
    setCars(10);
    try {
      for (const operation of ['auto', 'semi', 'manual']) assert.deepEqual(drive(data, direction, 0, operation), [], operation);
    } finally {
      setCars(cars);
      setTrain('fotf');
    }
  });

  test(`a late braker meets every speed code ${direction.toward} with no penalty brake`, { skip }, async () => {
    const data = await loadChained(direction.centerlineUrl, load);
    assert.deepEqual(drive(data, direction, 0, 'manual', true).filter((f) => f.startsWith('penalty')), []);
  });

  test(`the Red Line ${direction.toward} from every station to the end of the line`, { skip }, async () => {
    const data = await loadChained(direction.centerlineUrl, load);
    for (let from = 1; from < data.stations.length - 1; from += 1) assert.deepEqual(drive(data, direction, from, 'semi'), [], data.stations[from].name);
  });
}

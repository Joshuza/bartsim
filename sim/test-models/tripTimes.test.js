// The times of day the Play screen offers against BART's timetable of the Red Line (src/ui/tripTimes.js).
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { OTHER_TRAINS } from '../src/config.js';
import { loadChained } from '../src/track.js';
import { LINES } from '../src/ui/routes.js';
import { inLineOrder } from '../src/ui/trip.js';
import { startTimes } from '../src/ui/tripTimes.js';

const read = async (url) => JSON.parse(readFileSync(new URL(`../../assets${url}`, import.meta.url), 'utf8'));
const ways = await Promise.all(LINES.find(({ id }) => id === 'red').directions.map(async ({ id, centerlineUrl }) => ({
  id,
  data: await loadChained(centerlineUrl, read),
  timetable: await read(OTHER_TRAINS[id === 'south' ? 'north' : 'south'].timetableUrl),
})));
const offered = (way, from, times = OTHER_TRAINS.times) => {
  const { data, timetable } = ways.find(({ id }) => id === way);
  const stations = inLineOrder(data.stations);
  const start = stations.findIndex(({ name }) => name === from);
  assert.ok(start >= 0, from);
  return startTimes(timetable, data, stations.slice(start), 'Red', times);
};
const timesOf = ({ running }) => OTHER_TRAINS.times.filter((_, i) => running[i]);

test('no Red Line train is offered before the first or after the last of the day', () => {
  // BART GTFS v05, weekday: Millbrae 06:11 to 20:51, Richmond 04:51 to 19:31
  assert.deepEqual(timesOf(offered('north', 'Millbrae')), ['07:30', '10:00', '12:30', '15:00', '17:30', '20:30']);
  assert.deepEqual(timesOf(offered('south', 'Richmond')), ['05:30', '07:30', '10:00', '12:30', '15:00', '17:30']);
  assert.equal(offered('south', 'Richmond').lastS, 19 * 3600 + 31 * 60);
  assert.equal(offered('north', 'Millbrae').firstS, 6 * 3600 + 11 * 60);
});

test('the default time has a train at every station of the line, both ways', () => {
  const at = OTHER_TRAINS.times.indexOf(OTHER_TRAINS.defaultTime);
  for (const { id, data } of ways) for (const { name } of inLineOrder(data.stations).slice(0, -1)) assert.ok(offered(id, name).running[at], `${name} ${id}`);
});

test('without a timetable every time is offered', () => {
  assert.deepEqual(startTimes(undefined, {}, [], 'Red', ['05:30', '23:00']).running, [true, true]);
});

test('11:00 pm on the Red Line starts a trip at 11:00 pm, an extra after the last train', () => {
  const { departures, running } = offered('north', 'Millbrae', ['23:00', '05:30', '15:00']);
  assert.equal(departures[0], 23 * 3600);
  assert.equal(departures[1], 5.5 * 3600, 'before the first train too');
  assert.deepEqual(running, [false, false, true]);
  assert.ok([14 * 3600 + 51 * 60, 15 * 3600 + 11 * 60].includes(departures[2]), 'within the line\'s hours the trip is one of BART\'s trains');
});

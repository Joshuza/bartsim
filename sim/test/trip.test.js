// Run with: npm test   (node --test)
// The trip the title screen picks: its stations, its facts and the URL forms (src/ui/trip.js).
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { test } from 'node:test';
import { STOP } from '../src/config.js';
import { dwellSeconds, loadChained } from '../src/track.js';
import { shortName } from '../src/ui/mapGeometry.js';
import { LINES } from '../src/ui/routes.js';
import { arrowStep, clickOnStation, crowdAtTimes, inLineOrder, lastTripSign, loadTrip, nextStep, saveTrip, stationCode, stationIndex, tripDistanceM, tripFacts, tripFactsWords, tripFromUrl, tripQuery, tripSpan, wayFactsWords, waysFrom, withTripStations } from '../src/ui/trip.js';

const line = {
  stations: [
    { name: 'Glen Park', s_center: 2256 },
    { name: 'Balboa Park', s_center: 407 }, // out of order on purpose: the line runs by s_center
    { name: '24th Street / Mission', s_center: 4928 },
    { name: 'Powell Street', s_center: 8952 },
  ],
  scheduled_run_times_s: [
    { from: 'Balboa Park', to: 'Glen Park', seconds: 120 },
    { from: 'Glen Park', to: '24th Street / Mission', seconds: 180 },
    { from: '24th Street / Mission', to: 'Powell Street', seconds: 240 },
  ],
};
const ordered = [...line.stations].sort((a, b) => a.s_center - b.s_center);

test('the last trip is shown by its start, its direction and the colour of its line, and only if it can still be driven', () => {
  const lines = [{ id: 'red', lineColour: '#ff0000', directions: [{ id: 'north', toward: 'toward Richmond' }] }];
  assert.deepEqual(lastTripSign({ line: 'red', direction: 'north', from: '24th Street / Mission' }, lines), { from: '24th St Mission', toward: 'toward Richmond', colour: '#ff0000' });
  assert.equal(lastTripSign({ line: 'red', direction: 'south', from: 'Ashby' }, lines), null);
  assert.equal(lastTripSign({ line: 'yellow', direction: 'north', from: 'Ashby' }, lines), null);
  assert.equal(lastTripSign({ line: 'red', direction: 'north', from: null }, lines), null);
  assert.equal(lastTripSign(null, lines), null);
});

test('stations are found by their full or their short name', () => {
  assert.equal(stationIndex(ordered, '24th Street / Mission'), 2);
  assert.equal(stationIndex(ordered, '24th St Mission'), 2);
  assert.equal(stationIndex(ordered, 'Powell St'), 3);
  assert.equal(stationIndex(ordered, 'Nowhere'), -1);
});

test('a trip runs from its start to the end of the line', () => {
  assert.deepEqual(tripSpan(ordered, {}), { from: 0, to: 3 });
  assert.deepEqual(tripSpan(ordered, { from: 'Glen Park' }), { from: 1, to: 3 });
  assert.deepEqual(tripSpan(ordered, { from: 'Powell St' }), { from: 2, to: 3 }, 'the last station cannot be the first');
  assert.deepEqual(tripSpan(ordered, { from: 'Nowhere' }), { from: 0, to: 3 });
});

test('the distance through a turn-round station leaves from its place on the far side', () => {
  // SFO on the chained Red line: arrival at -15826.97 on the Millbrae leg, folded at -15648,
  // so the train leaves from -15469.03, SFO's place on centerline_red.json.
  const stations = [
    { s_center: -18474.7 },
    { s_center: -15826.97, reverse: { fold_s: -15648 } },
    { s_center: -11980 },
  ];
  assert.ok(Math.abs(tripDistanceM(stations) - (-15826.97 + 18474.7 + (-11980 + 15469.03))) < 1e-6);
});

test('the facts come from the centerline: stations, distance and timetable minutes', () => {
  const facts = tripFacts(line, { from: 1, to: 3 });
  assert.equal(facts.name, 'Glen Park to Powell St');
  assert.equal(facts.stops, 2);
  assert.equal(facts.distanceM, 8952 - 2256);
  // 420 s of legs, the stand at 24th St Mission and the doors closing there: what the results count too
  const stands = dwellSeconds({ name: '24th Street / Mission' }) + STOP.doorCloseS;
  assert.ok(Math.abs(facts.scheduledS - 420 - stands) < 1e-6);
  assert.equal(tripFactsWords(facts, 'imperial'), '2 stops · 4.2 mi · 7 min');
  assert.equal(tripFactsWords(facts, 'metric'), '2 stops · 6.7 km · 7 min');
});

test('the run sees only the trip\'s stations', () => {
  assert.deepEqual(withTripStations(line, { from: 1, to: 2 }).stations.map((s) => s.name), ['Glen Park', '24th Street / Mission']);
  assert.equal(withTripStations(line, { from: 1, to: 2 }).scheduled_run_times_s, line.scheduled_run_times_s);
});

test('URLs: the new form, the old routes and an old ?to=, and none', () => {
  assert.deepEqual(tripFromUrl(new URLSearchParams('line=red&direction=south&from=Ashby')), { line: 'red', direction: 'south', from: 'Ashby' });
  assert.deepEqual(tripFromUrl(new URLSearchParams('line=yellow&from=Glen Park&to=Powell St')), { line: 'yellow', direction: 'north', from: 'Glen Park' }, '?to= is ignored');
  assert.deepEqual(tripFromUrl(new URLSearchParams('route=sf-balboa-embarcadero')), { line: 'yellow', direction: 'north', from: null });
  assert.deepEqual(tripFromUrl(new URLSearchParams('route=west-oakland&s=10900')), { line: 'yellow', direction: 'north', from: null });
  assert.deepEqual(tripFromUrl(new URLSearchParams('route=red')), { line: 'red', direction: 'north', from: null });
  assert.equal(tripFromUrl(new URLSearchParams('s=9500')), null);
  const query = tripQuery({ line: 'red', direction: 'south', from: 'Ashby' });
  assert.deepEqual(tripFromUrl(new URLSearchParams(query)), { line: 'red', direction: 'south', from: 'Ashby' });
  assert.ok(!query.includes('to='));
  assert.equal(new URLSearchParams(query).get('opening'), '1', 'a restart, and a reload of it, plays the opening move');
  // A link someone shared brings its own parameters; they must not lose the trip on a restart.
  const shared = new URLSearchParams(tripQuery({ line: 'red', direction: 'south', from: 'Ashby' }, '?fbclid=x&line=red&from=Colma&route=red'));
  assert.deepEqual([shared.get('play'), shared.get('from'), shared.get('fbclid'), shared.get('route')], ['1', 'Ashby', 'x', null]);
});

test('the last pick is remembered, and a broken store is ignored', () => {
  const store = new Map();
  const storage = { getItem: (k) => store.get(k) ?? null, setItem: (k, v) => store.set(k, v) };
  saveTrip(storage, { line: 'red', direction: 'south', from: 'Ashby' });
  assert.deepEqual(loadTrip(storage), { line: 'red', direction: 'south', from: 'Ashby' });
  // A trip saved before directions runs north from its start; its end is dropped.
  storage.setItem('bartsim.trip', JSON.stringify({ line: 'yellow', from: 'Glen Park', to: 'Powell Street' }));
  assert.deepEqual(loadTrip(storage), { line: 'yellow', direction: 'north', from: 'Glen Park' });
  const broken = { getItem: () => '{not json', setItem: () => { throw new Error('quota'); } };
  assert.equal(loadTrip(broken), null);
  assert.equal(loadTrip({ getItem: () => '{"line":"red","from":7}' }).from, null, 'a station that is no name');
  assert.doesNotThrow(() => saveTrip(broken, { line: 'yellow' }));
  assert.equal(loadTrip(null), null);
});


test('a station has a way toward each end of the line, and the ends have one', () => {
  const back = { stations: line.stations.map((st) => ({ ...st, s_center: 10000 - st.s_center })), scheduled_run_times_s: line.scheduled_run_times_s.map(({ from, to, seconds }) => ({ from: to, to: from, seconds })) };
  const directions = [{ id: 'north', data: line }, { id: 'south', data: back }];
  const ways = (name) => waysFrom(directions, name).map(({ direction, facts }) => `${direction.id} ${facts.name} ${facts.stops}`);
  assert.deepEqual(ways('Glen Park'), ['north Glen Park to Powell St 2', 'south Glen Park to Balboa Park 1']);
  assert.deepEqual(ways('Powell Street'), ['south Powell St to Balboa Park 3']);
  assert.deepEqual(ways('Balboa Park'), ['north Balboa Park to Powell St 3']);
  assert.deepEqual(ways('Nowhere'), []);
});

test('a way is told by its stations and its minutes', () => {
  assert.equal(wayFactsWords({ stops: 6, distanceM: 13000, scheduledS: 962 }), '6 stops · 16 min');
  assert.equal(wayFactsWords({ stops: 1, distanceM: 2000, scheduledS: 180 }), '1 stop · 3 min');
});

test("a station's code on the map comes from its platform's id", () => {
  assert.equal(stationCode({ gtfs_stop_id: 'R10-1' }), 'R10');
});

test('the people waiting at each time are those on the side the trip leaves from', () => {
  const hours = (at8, at17) => Array.from({ length: 24 }, (_, h) => (h === 8 ? at8 : h === 17 ? at17 : 0));
  const entries = { toward_east_bay: hours(60, 240), southbound: hours(90, 0), trains_per_hour: Array(24).fill(6) };
  const [morning, evening] = crowdAtTimes(entries, 'north', ['08:00', '17:00']);
  assert.ok(morning > 0 && Math.abs(evening / morning - 4) < 1e-9);
  assert.equal(crowdAtTimes(entries, 'south', ['17:00'])[0], 0);
  assert.deepEqual(crowdAtTimes(undefined, 'south', ['08:00', '17:00']), [0, 0], 'the counts have not come, or there are none');
});

// The Play screen's steps on the real Red Line: the start, the way, the time.
const ASSETS = process.env.BARTSIM_ASSETS ?? new URL('../../assets', import.meta.url).pathname;
const red = LINES.find(({ id }) => id === 'red').directions;
const skip = !red.every(({ centerlineUrl }) => existsSync(ASSETS + centerlineUrl)) && 'the line is not built';

/** The screen after each of these in turn, as "time Ashby north": a station clicked, 'back', or an act for nextStep. */
async function playScreen() {
  const read = async (url) => JSON.parse(readFileSync(ASSETS + url, 'utf8'));
  const directions = await Promise.all(red.map(async (direction) => ({ ...direction, data: await loadChained(direction.centerlineUrl, read) })));
  const stops = inLineOrder(directions[0].data.stations);
  const place = (name) => stationIndex(stops, name);
  const after = (...done) => {
    const now = done.reduce((was, what) => {
      const act = what === 'back' ? { back: true } : typeof what === 'string' ? clickOnStation(stops, directions, was, place(what)) : what;
      return act ? nextStep(stops, directions, was, act) : was;
    }, { step: 'start', from: null, way: null });
    return now && [now.step, now.from === null ? '-' : shortName(stops[now.from].name), now.way ?? '-'].join(' ');
  };
  return { after, place, sfo: shortName(stops[1].name) };
}

test('with two trains to choose from, the train is asked after the way and confirmed, and Back goes over it too', { skip }, async () => {
  const read = async (url) => JSON.parse(readFileSync(ASSETS + url, 'utf8'));
  const directions = await Promise.all(red.map(async (direction) => ({ ...direction, data: await loadChained(direction.centerlineUrl, read) })));
  const stops = inLineOrder(directions[0].data.stations);
  const steps = (...acts) => acts.reduce((now, act) => nextStep(stops, directions, now, act, false, true), { step: 'start', from: null, way: null });
  const [end, middle] = [0, stationIndex(stops, 'Ashby')];
  const [start, way, train, back] = [{ start: middle }, { way: 'north' }, { train: true }, { back: true }];
  assert.equal(steps(start, way).step, 'train');
  assert.equal(steps(start, way, { way: 'south' }).step, 'train', 'a click on the other side turns the trip round and asks on');
  assert.equal(steps(start, way, train).step, 'time');
  assert.deepEqual(steps(start, way, train, back), { step: 'train', from: middle, way: 'north' }, 'one step back');
  assert.deepEqual(steps(start, way, train, back, back), { step: 'way', from: middle, way: null });
  assert.equal(steps({ start: end }).step, 'train', 'from an end there is one way');
  assert.equal(steps({ start: end }, train, back, back).step, 'start');
  assert.equal(steps({ start: middle, way: 'north' }).step, 'train', 'the last trip asks its train too');
  assert.equal(new URLSearchParams(tripQuery({ line: 'red', direction: 'south', from: 'Ashby', train: 'fotf' }, '?train=legacy')).get('train'), 'fotf', 'a restart keeps the train driven');
});

test('each click on the map answers one step and goes on to the next', { skip }, async () => {
  const { after, sfo } = await playScreen();
  assert.equal(after('Ashby'), 'way Ashby -');
  assert.equal(after('Ashby', 'Downtown Berkeley'), 'time Ashby north');
  assert.equal(after('Ashby', 'Glen Park'), 'time Ashby south');
  assert.equal(after('Ashby', 'Richmond'), 'time Ashby north', 'the end of the line is on a side too');
  assert.equal(after('Ashby', 'Ashby'), 'way Ashby -', 'the start is no way');
  assert.equal(after('Ashby', 'Downtown Berkeley', 'MacArthur'), 'time Ashby south', 'the other side turns the trip round');
  assert.equal(after('Ashby', 'Downtown Berkeley', 'Richmond'), 'time Ashby north', 'the same side changes nothing');
  assert.equal(after('Ashby', 'Downtown Berkeley', 'Ashby'), 'time Ashby north', 'nor does the start');
  // The train turns round at SFO, and Millbrae is on its far side, though San Bruno is north of both on the map.
  assert.match(sfo, /SFO|San Francisco International/);
  assert.equal(after(sfo, 'Millbrae'), `time ${sfo} south`);
  assert.equal(after(sfo, 'San Bruno'), `time ${sfo} north`);
  assert.equal(after('San Bruno', sfo), 'time San Bruno south');
});

test('Back goes one step back and leaves the screen as it was before that step', { skip }, async () => {
  const { after, place } = await playScreen();
  assert.equal(after('Ashby', 'Glen Park', 'back'), 'way Ashby -', 'the way is no longer taken');
  assert.equal(after('Ashby', 'Glen Park', 'back', 'back'), 'start - -', 'nor the start');
  assert.equal(after('Ashby', 'back'), 'start - -');
  assert.equal(after('back'), null, 'from the first step it leaves the screen');
  assert.equal(after('Ashby', 'back', 'back'), null);
  assert.equal(after('Ashby', 'Glen Park', 'back', 'back', 'Ashby'), 'way Ashby -', 'the same start asks the way again');
  assert.equal(after('Ashby', 'Glen Park', 'back', 'back', 'Powell St'), 'way Powell St -');
  assert.equal(after('Ashby', 'Glen Park', 'back', 'Richmond'), 'time Ashby north', 'another way can be taken');
  assert.equal(after('Ashby', 'Glen Park', 'back', 'Glen Park'), 'time Ashby south', 'or the same');
  const last = { start: place('Ashby'), way: 'south' };
  assert.equal(after(last), 'time Ashby south', 'the last trip goes to the time');
  assert.equal(after(last, 'back'), 'way Ashby -');
});

test('while a direction has not come, only a true end of the line passes over the question', { skip }, async () => {
  const read = async (url) => JSON.parse(readFileSync(ASSETS + url, 'utf8'));
  const [north] = red;
  const directions = [{ ...north, data: await loadChained(north.centerlineUrl, read) }];
  const stops = inLineOrder(directions[0].data.stations);
  const fresh = { step: 'start', from: null, way: null };
  const pick = (name) => nextStep(stops, directions, fresh, { start: stationIndex(stops, name) }, true);
  assert.deepEqual([pick('Ashby').step, pick('Ashby').way], ['way', null], 'the player still picks');
  assert.deepEqual([pick('Millbrae').step, pick('Millbrae').way], ['time', 'north'], 'the other way ends here');
});

test('from an end of the line there is one way, and its step is passed over', { skip }, async () => {
  const { after } = await playScreen();
  assert.equal(after('Millbrae'), 'time Millbrae north');
  assert.equal(after('Richmond'), 'time Richmond south');
  assert.equal(after('Richmond', 'Ashby'), 'time Richmond south');
  assert.equal(after('Richmond', 'back'), 'start - -', 'back to the start, with none picked');
  assert.equal(after('Richmond', 'back', 'Ashby'), 'way Ashby -');
});

test('on the start step every arrow steps along the line as the map draws it', () => {
  // Places in the line's order from its south end, as the Play screen keeps them; x right, y down, as on the map.
  const berkeley = [[5, 9], [4, 8], [3, 7]]; // going north the line climbs up and to the left (Ashby to Richmond)
  const city = [[3, 9], [4, 8], [5, 7]]; // up and to the right (Daly City to Civic Center)
  const straight = [[4, 9], [4, 8], [4, 7]]; // straight up (16th St to Balboa Park, MacArthur to 12th St)
  const at = (places) => (k) => places[k] ?? null;
  for (const places of [berkeley, city, straight]) {
    assert.equal(arrowStep('ArrowUp', 1, at(places)), 1, 'up is toward Richmond');
    assert.equal(arrowStep('ArrowDown', 1, at(places)), -1, 'down toward Millbrae');
  }
  assert.equal(arrowStep('ArrowLeft', 1, at(berkeley)), 1, 'left goes the way the line goes left: north at Berkeley');
  assert.equal(arrowStep('ArrowRight', 1, at(berkeley)), -1);
  assert.equal(arrowStep('ArrowLeft', 1, at(city)), -1, 'and south in the city');
  assert.equal(arrowStep('ArrowRight', 1, at(city)), 1);
  assert.equal(arrowStep('ArrowLeft', 1, at(straight)), -1, 'where the line runs straight up and down, left is south, as before');
  assert.equal(arrowStep('ArrowRight', 1, at(straight)), 1);
  assert.equal(arrowStep('ArrowRight', 1, () => null), 1, 'with no map (its list of stations) as before');
  assert.equal(arrowStep('ArrowLeft', null, at(city)), -1, 'with no station shown yet, as before');
  assert.equal(arrowStep('ArrowRight', 2, at(berkeley)), -1, 'at an end, the way its one neighbour lies');
  assert.equal(arrowStep('Enter', 1, at(city)), 0);
  assert.equal(arrowStep('Tab', 1, at(city)), 0, 'Tab still moves the focus');
});

test('the arrows reach every Red Line station on the real map, and each offers the ways it should', { skip }, async () => {
  const read = async (url) => JSON.parse(readFileSync(ASSETS + url, 'utf8'));
  const directions = await Promise.all(red.map(async (direction) => ({ ...direction, data: await loadChained(direction.centerlineUrl, read) })));
  const north = directions.find((d) => d.id === 'north');
  const stops = inLineOrder(north.data.stations).filter((st) => waysFrom(directions, st.name).length).map((st) => ({ name: shortName(st.name), code: stationCode(st) })); // as tripPicker.js builds them
  const map = JSON.parse(readFileSync(`${ASSETS}/map/play_schematic.json`, 'utf8'));
  const placeAt = (k) => (map.stations[stops[k]?.code] ? [map.stations[stops[k].code].x, map.stations[stops[k].code].y] : null);
  assert.equal(stops[0].name, 'Millbrae');
  assert.equal(stops.at(-1).name, 'Richmond');
  for (let k = 0; k < stops.length; k += 1) {
    assert.ok(placeAt(k), `${stops[k].name} is on the map`);
    assert.equal(arrowStep('ArrowUp', k, placeAt), 1, `up goes north from ${stops[k].name}`);
    assert.equal(arrowStep('ArrowDown', k, placeAt), -1, `down goes south from ${stops[k].name}`);
    const sideways = [arrowStep('ArrowLeft', k, placeAt), arrowStep('ArrowRight', k, placeAt)].sort();
    const onto = k === 0 ? [1, 1] : k === stops.length - 1 ? [-1, -1] : [-1, 1]; // at an end both go onto the line, its one way
    assert.deepEqual(sideways, onto, `left and right from ${stops[k].name}`);
    const ways = waysFrom(directions, inLineOrder(north.data.stations).find((st) => stationCode(st) === stops[k].code).name).map(({ direction }) => direction.id).sort();
    const want = k === 0 ? ['north'] : k === stops.length - 1 ? ['south'] : ['north', 'south'];
    assert.deepEqual(ways, want, `the ways from ${stops[k].name}`);
  }
  // From no station shown, up and down reach every station in turn, the airport branch too (SFO between Millbrae and San Bruno)
  const walk = (key) => { const seen = []; let at = key === 'ArrowUp' ? 0 : stops.length - 1; while (at >= 0 && at < stops.length) { seen.push(stops[at].name); at += arrowStep(key, at, placeAt); } return seen; };
  assert.equal(walk('ArrowUp').length, stops.length);
  assert.deepEqual(walk('ArrowDown'), walk('ArrowUp').reverse());
  assert.deepEqual(walk('ArrowUp').slice(0, 3), ['Millbrae', 'SFO Airport', 'San Bruno']);
});

test('left or right held down walks on along the line, never back and forth between two stations', { skip }, async () => {
  const read = async (url) => JSON.parse(readFileSync(ASSETS + url, 'utf8'));
  const directions = await Promise.all(red.map(async (direction) => ({ ...direction, data: await loadChained(direction.centerlineUrl, read) })));
  const north = directions.find((d) => d.id === 'north');
  const stops = inLineOrder(north.data.stations).filter((st) => waysFrom(directions, st.name).length).map((st) => ({ name: shortName(st.name), code: stationCode(st) }));
  const map = JSON.parse(readFileSync(`${ASSETS}/map/play_schematic.json`, 'utf8'));
  const placeAt = (k) => (map.stations[stops[k]?.code] ? [map.stations[stops[k].code].x, map.stations[stops[k].code].y] : null);
  for (const key of ['ArrowLeft', 'ArrowRight']) {
    for (let start = 0; start < stops.length; start += 1) {
      let [at, last] = [start, null];
      const been = [at];
      for (let press = 0; press < stops.length + 4; press += 1) { // as tripPicker.js steps: held at an end it stays there
        const by = arrowStep(key, at, placeAt, last);
        if (by) [at, last] = [Math.max(0, Math.min(stops.length - 1, at + by)), { key, by }];
        if (at !== been.at(-1)) been.push(at);
      }
      const names = been.map((k) => stops[k].name).join(' > ');
      assert.equal(new Set(been).size, been.length, `${key} held from ${stops[start].name} comes back to a station: ${names}`);
      if (start === 0 || start === stops.length - 1) assert.ok(been.length > 1, `${key} held from ${stops[start].name} goes onto the line: ${names}`);
    }
  }
});

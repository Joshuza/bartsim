// Weather on Play: what each choice looks like, fog by place along the line, and today's from the National Weather Service.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { CAR } from '../src/config.js';
import { fogShareAt, kindFromObservation, LIVE_GIVE_UP_MS, LIVE_HINT, LIVE_LATE, LIVE_STATIONS, LIVE_WAIT_MS, liveHint, liveNow, liveNotice, liveWithin, liveStationFor, lookOf, WEATHER_KINDS, weatherAlong, weathered, WIPER, WIPER_STROKES, wiperAcross, wiperAngle, wiperAt, wiperCycleS, wiperPasses, wiperTurn, fetchLive } from '../src/weather.js';
import { streakOf } from '../src/rain.js';
import { SETTINGS } from '../src/ui/settings.js';

test('the choices are Clear, Cloudy, Fog, Rain, Storm and Live, Clear unless chosen', () => {
  assert.deepEqual(WEATHER_KINDS, ['clear', 'cloudy', 'fog', 'rain', 'storm', 'live']);
  assert.equal(SETTINGS.weather.default, 'clear');
  assert.deepEqual(SETTINGS.weather.options, WEATHER_KINDS);
});

test('Clear changes nothing of the day', () => {
  const now = { sun: 1, sky: 1, view: 1, haze: [0.5, 0.6, 0.7] };
  const look = lookOf('clear', 0);
  assert.deepEqual(weathered(now, look), now);
  assert.equal(look.rain, 0);
  assert.equal(look.overcast, 0);
});

test('cloud takes the sun away and greys the haze, and rain falls', () => {
  const now = { sun: 1, sky: 1, view: 1, haze: [0.5, 0.6, 0.8] };
  for (const kind of ['cloudy', 'fog', 'rain', 'storm']) {
    const look = lookOf(kind, 1);
    const after = weathered(now, look);
    assert.ok(after.sun < 0.2, `${kind}: no sun to speak of`);
    assert.equal(look.overcast, 1, `${kind}: an overcast sky`);
    const [r, , b] = after.haze;
    assert.ok(b - r < 0.3 * (0.8 - 0.5), `${kind}: grey haze`);
  }
  assert.equal(lookOf('fog', 1).rain, 0);
  assert.ok(lookOf('rain', 1).rain > 0);
  assert.ok(lookOf('storm', 1).rain > lookOf('rain', 1).rain, 'a storm rains harder');
  assert.ok(lookOf('storm', 1).hazeFarM < lookOf('rain', 1).hazeFarM, 'and one sees less far in it');
});

test('night fog is lit by the lamps of the city, more where it is thick (Daly City in fog)', () => {
  const lum = ([r, g, b]) => 0.2126 * r + 0.7152 * g + 0.0722 * b;
  const night = { sun: 0, sky: 0.05, view: 0.05, haze: [0.017, 0.0158, 0.0178], lamps: 1 };
  const clear = weathered(night, lookOf('clear', 0)).haze;
  const thick = weathered(night, lookOf('fog', 1)).haze;
  const thin = weathered(night, lookOf('fog', 0.2)).haze;
  assert.ok(lum(thick) > 3 * lum(clear), `thick fog ${lum(thick)} against a clear night ${lum(clear)}`);
  assert.ok(lum(thin) < lum(thick), 'mist glows less');
  assert.ok(thick[0] >= thick[2], 'a warm grey');
  const day = { sun: 1, sky: 1, view: 1, haze: [0.5, 0.6, 0.7], lamps: 0 };
  assert.deepEqual(weathered(day, lookOf('fog', 1)).haze, weathered(day, { ...lookOf('fog', 1), lampGlow: 0 }).haze, 'by day the lamps add nothing');
});

test('lamps get a halo in fog and rain, widest in thick fog, none in clear air or under cloud', () => {
  for (const kind of ['clear', 'cloudy']) assert.equal(lookOf(kind, 1).halo, 0, kind);
  assert.equal(lookOf('fog', 1).halo, 1, 'thick fog, as at Daly City in 2022');
  assert.ok(lookOf('fog', 0.2).halo < lookOf('fog', 1).halo, 'mist less');
  assert.ok(lookOf('rain', 1).halo > 0 && lookOf('storm', 1).halo > lookOf('rain', 1).halo, 'rain some, a storm more');
  assert.ok(lookOf('storm', 1).halo < lookOf('fog', 1).halo, 'rain less than thick fog');
});

test('rain wets the open air and a storm wets it more; no other weather does', () => {
  for (const kind of ['clear', 'cloudy', 'fog']) assert.equal(lookOf(kind, 1).wet, 0, kind);
  assert.ok(lookOf('rain', 1).wet > 0 && lookOf('storm', 1).wet > lookOf('rain', 1).wet);
  assert.ok(lookOf('storm', 1).wet <= 1);
});

test('fog is thick where the line runs by the ocean and thins toward the East Bay', () => {
  // WMO: fog below 1 km, mist above (cloudatlas.wmo.int); NWS dense fog a quarter mile, about 400 m.
  const colma = lookOf('fog', 1);
  const berkeley = lookOf('fog', 0.2);
  assert.ok(colma.visibilityM <= 400, `Colma ${colma.visibilityM} m`);
  assert.ok(berkeley.visibilityM >= 1000, `Berkeley ${berkeley.visibilityM} m: mist at most`);
  assert.ok(colma.hazeFarM < berkeley.hazeFarM);
});

test('the share of the fog follows the stations along the line', () => {
  const stations = [
    { name: 'Colma', s_center: 0 },
    { name: 'Daly City', s_center: 1000 },
    { name: 'West Oakland', s_center: 20000 },
    { name: 'Downtown Berkeley', s_center: 30000 },
  ];
  assert.equal(fogShareAt(stations, -500), 1, 'before the first station, its own');
  assert.equal(fogShareAt(stations, 500), 1);
  const oakland = fogShareAt(stations, 20000);
  const between = fogShareAt(stations, 25000);
  assert.ok(oakland < 1 && oakland > fogShareAt(stations, 30000));
  assert.ok(between < oakland && between > fogShareAt(stations, 30000), 'between two stations, between their shares');
  assert.equal(fogShareAt(stations, 99999), fogShareAt(stations, 30000));
  assert.equal(fogShareAt([{ name: 'Nowhere', s_center: 0 }], 0), 0.5, 'a station not in the table');
});

const obs = (props) => ({ properties: { textDescription: '', presentWeather: [], cloudLayers: [], visibility: { value: 16093 }, windGust: { value: null }, ...props } });

test("an observation of the National Weather Service gives today's choice", () => {
  assert.deepEqual(LIVE_STATIONS, { west: 'KSFO', east: 'KOAK' });
  assert.equal(kindFromObservation(obs({})), 'clear');
  assert.equal(kindFromObservation(obs({ cloudLayers: [{ amount: 'SCT', base: { value: 600 } }] })), 'clear', 'scattered cloud');
  assert.equal(kindFromObservation(obs({ cloudLayers: [{ amount: 'OVC', base: { value: 300 } }] })), 'cloudy');
  assert.equal(kindFromObservation(obs({ cloudLayers: [{ amount: 'BKN', base: { value: 900 } }] })), 'cloudy');
  assert.equal(kindFromObservation(obs({ visibility: { value: 400 }, presentWeather: [{ weather: 'fog', rawString: 'FG' }] })), 'fog');
  assert.equal(kindFromObservation(obs({ visibility: { value: 800 } })), 'fog', 'under 1 km is fog, named or not');
  assert.equal(kindFromObservation(obs({ visibility: { value: 8047 }, presentWeather: [{ weather: 'fog_mist', rawString: 'BR' }], cloudLayers: [{ amount: 'OVC', base: { value: 200 } }] })), 'cloudy', 'mist under a low cloud');
  assert.equal(kindFromObservation(obs({ presentWeather: [{ intensity: 'light', weather: 'rain', rawString: '-RA' }] })), 'rain');
  assert.equal(kindFromObservation(obs({ presentWeather: [{ intensity: 'light', weather: 'drizzle', rawString: '-DZ' }] })), 'rain');
  assert.equal(kindFromObservation(obs({ presentWeather: [{ intensity: 'heavy', weather: 'rain', rawString: '+RA' }] })), 'storm');
  assert.equal(kindFromObservation(obs({ presentWeather: [{ weather: 'thunderstorms', rawString: 'TSRA' }] })), 'storm');
  assert.equal(kindFromObservation(obs({ presentWeather: [{ weather: 'rain', rawString: 'RA' }], windGust: { value: 70 } })), 'storm', 'rain with gusts of 70 km/h');
  assert.equal(kindFromObservation(null), null);
  assert.equal(kindFromObservation({}), null);
});

test('along the line the look is the same object while the fog does not change, so a frame makes nothing new', () => {
  const stations = [{ name: 'Colma', s_center: 0 }, { name: 'Downtown Berkeley', s_center: 30000 }];
  const rain = weatherAlong('rain', stations);
  assert.equal(rain(10), rain(20000));
  const fog = weatherAlong('fog', stations);
  assert.equal(fog(100), fog(101), 'a metre further, the same');
  assert.ok(fog(100).hazeFarM < fog(29000).hazeFarM, 'thinner toward Berkeley');
});

test("Live asks San Francisco airport's station on the west side of the Bay and Oakland's on the east", () => {
  assert.equal(liveStationFor('Millbrae'), 'KSFO');
  assert.equal(liveStationFor('Embarcadero'), 'KSFO');
  assert.equal(liveStationFor('West Oakland'), 'KOAK');
  assert.equal(liveStationFor('Richmond'), 'KOAK');
});

test('the wiper rests in dry weather, wipes now and then in rain and all the time in a storm', () => {
  const { sweepRad } = CAR.wiper;
  assert.equal(wiperAngle(3.3, lookOf('clear', 0)), 0);
  assert.equal(wiperAngle(3.3, lookOf('fog', 1)), 0);
  const rain = lookOf('rain', 0);
  const setsOff = 100 - wiperAt(100, rain).sinceS;
  assert.ok(Math.abs(wiperAngle(setsOff, rain)) < 1e-6, 'it starts from where it rests');
  assert.ok(Math.abs(wiperAngle(setsOff + WIPER.out.lastsS + 0.05, rain) - sweepRad) < 1e-9, 'across the pane, where it stands a moment');
  assert.ok(Math.abs(wiperAngle(setsOff + WIPER.wipeS, rain)) < 1e-9, 'and back');
  assert.ok(Math.abs(wiperAngle(setsOff + WIPER.wipeS + 2, rain)) < 1e-9, 'then rests until the next wipe');
  assert.ok(WIPER.restS.rain > 5 && WIPER.restS.storm < 0.3, 'intermittent in rain, steady in a storm');
});

test('the wiper is slow and seldom in rain, as operators run it, so it does not draw the eye', () => {
  // EU 1008/2010 Annex III: a wiper's low setting is 10 to 55 cycles a minute; drivers run train wipers only when it rains hard enough
  const cyclesPerMinute = 60 / WIPER.wipeS;
  assert.ok(cyclesPerMinute >= 10 && cyclesPerMinute <= 30, `a slow sweep, ${cyclesPerMinute.toFixed(0)} a minute`);
  assert.ok(wiperCycleS(lookOf('rain', 0)) >= 8, 'one wipe every several seconds in rain');
});

test('a wipe starts and ends gently, is fastest near the middle, and its two strokes differ', () => {
  const speed = (t) => Math.abs(wiperAcross(t + 0.005) - wiperAcross(t - 0.005)) / 0.01;
  const [out, back] = WIPER_STROKES;
  for (const { startS, peakS, endS } of [out, back]) {
    assert.ok(speed(startS + 0.03) < 0.35 * speed(peakS) && speed(endS - 0.03) < 0.35 * speed(peakS), 'slow at both ends');
    assert.ok(speed(peakS) > 1.4 / (endS - startS), 'and well over its mean speed in the middle');
  }
  assert.ok(back.startS > out.endS && speed((back.startS + out.endS) / 2) < 1e-9, 'it stands a moment at the turn');
  assert.ok(back.endS - back.startS > 1.1 * (out.endS - out.startS), 'the way back is slower');
});

test('the glass clears where the blade is: the times it passes a place are its motion the other way round', () => {
  for (const across of [0.02, 0.2, 0.5, 0.77, 0.98]) for (const at of wiperPasses(across)) assert.ok(Math.abs(wiperAcross(at) - across) < 1e-9, `${across} at ${at}`);
  const sweep = 1.2; // the judder moves the blade less than its own width off the line it clears: 0.7 m out, 5 mm
  for (let t = 0; t < WIPER.wipeS; t += 0.01) assert.ok(Math.abs(wiperTurn(t, sweep, 0.5) - sweep * wiperAcross(t)) * 0.7 < 0.005);
});

test('wipes in rain set off at uneven times, the same ones every trip, and in a storm follow at once', () => {
  const startsOf = (look, until) => {
    const starts = new Set();
    for (let t = 20; t < until; t += 0.25) starts.add((t - wiperAt(t, look).sinceS).toFixed(3));
    return [...starts].map(Number);
  };
  const gaps = (starts) => starts.slice(1).map((s, i) => s - starts[i]);
  const rain = gaps(startsOf(lookOf('rain', 0), 200));
  assert.ok(Math.max(...rain) - Math.min(...rain) > 0.8 && Math.min(...rain) > WIPER.wipeS + 5, `uneven: ${rain}`);
  assert.deepEqual(startsOf(lookOf('rain', 0), 200), startsOf(lookOf('rain', 0), 200));
  assert.ok(gaps(startsOf(lookOf('storm', 0), 60)).every((gap) => Math.abs(gap - WIPER.wipeS - WIPER.restS.storm) < 0.01));
  const { sinceS, beforeS } = wiperAt(100, lookOf('rain', 0));
  assert.ok(sinceS >= 0 && beforeS > sinceS + WIPER.wipeS, 'one wipe ends before the next begins');
});

test('live weather names what it chose and where, even when the service leaves its own words out', async () => {
  const reply = { features: [{ properties: { rawMessage: 'KSFO 192356Z 29012KT 10SM FEW200', textDescription: '', presentWeather: [], cloudLayers: [{ amount: 'FEW' }], visibility: { value: 16090 } } }] };
  const get = async () => ({ ok: true, json: async () => reply });
  assert.deepEqual(await fetchLive('KSFO', get), { kind: 'clear', text: 'clear at SFO', tempC: null });
  const failing = async () => ({ ok: false, status: 503 });
  assert.equal(await fetchLive('KOAK', failing), null, 'unreachable: the game falls back to Clear and says so');
});

test('Play says what Live is right now, and the ride gets the same report', async () => {
  const live = { kind: 'cloudy', text: 'cloudy at Oakland airport', tempC: 11.1 };
  assert.equal(liveHint(live, 'imperial'), 'Live now: cloudy at Oakland airport, 52°F');
  assert.equal(liveHint(live, 'metric'), 'Live now: cloudy at Oakland airport, 11°C');
  assert.equal(liveHint({ ...live, tempC: null }, 'metric'), 'Live now: cloudy at Oakland airport');
  assert.equal(liveHint(undefined, 'metric'), LIVE_HINT);
  assert.equal(liveHint(null, 'metric'), 'No live weather. Clear for now.', 'one line on Play');

  let asked = 0;
  const get = async () => ({ ok: true, json: async () => (asked++, { features: [{ properties: { cloudLayers: [{ amount: 'OVC' }], temperature: { value: 11.1 } } }] }) });
  assert.deepEqual(await liveNow('KOAK', get, 0), live);
  await liveNow('KOAK', get, 60e3);
  assert.equal(asked, 1, 'asked once for both');
  await liveNow('KOAK', get, 3600e3);
  assert.equal(asked, 2, 'and again an hour later');
});

test('a slow answer is still used: Play says Clear for now, then what came; the trip waits only LIVE_WAIT_MS', async () => {
  assert.equal(liveHint(LIVE_LATE, 'metric'), 'No answer yet. Clear for now.', 'one line on Play');
  assert.equal(liveNotice(LIVE_LATE), 'Live weather came too late. Clear instead.', 'the trip says it was late, not unreachable');
  assert.ok(LIVE_GIVE_UP_MS > LIVE_WAIT_MS * 3, 'the request is kept well past the wait');
  const slow = (ms, value) => new Promise((done) => setTimeout(() => done(value), ms));
  const live = { kind: 'rain', text: 'rain at SFO', tempC: 12 };
  assert.deepEqual(await liveWithin(slow(5, live), 50), live, 'in time: used');
  assert.equal(await liveWithin(slow(50, live), 5), LIVE_LATE, 'too late for the trip: Clear, and it says why');
  assert.equal(await liveWithin(slow(5, null), 50), null, 'unreachable stays unreachable');
  let seen = 0;
  const get = () => slow(20, { ok: true, json: async () => (seen++, { features: [{ properties: { presentWeather: [{ weather: 'rain', intensity: 'moderate' }] } }] }) });
  const report = liveNow('KSFO', get, 1e9);
  assert.equal(await liveWithin(report, 1), LIVE_LATE, 'the trip would start Clear');
  assert.equal((await report)?.kind, 'rain', 'but the same request still comes in for Play');
  assert.equal((await liveNow('KSFO', get, 1e9 + 1000))?.kind, 'rain', 'and the next trip has it');
  assert.equal(seen, 1, 'asked once');
});

test('Live says where its weather comes from on Play, and what it found once the trip starts', () => {
  assert.equal(LIVE_HINT, "Live: today's real weather at SFO and Oakland.");
  assert.equal(liveNotice({ kind: 'fog', text: 'fog at SFO' }), 'Live: fog at SFO');
  assert.equal(liveNotice(null), 'Live weather could not be reached. Clear instead.');
});

test("rain falls at its drops' speed, a storm's bigger drops faster: about 6.5 m/s at 2 mm, 8.8 at 4 mm (Gunn and Kinzer 1949)", () => {
  const rain = lookOf('rain', 0).dropMps;
  const storm = lookOf('storm', 0).dropMps;
  assert.ok(rain >= 6 && rain <= 7, `rain ${rain}`);
  assert.ok(storm >= 8.5 && storm <= 9.2, `storm ${storm}`);
  assert.equal(lookOf('clear', 0).dropMps, 0);
});

test('a streak runs along the drop\'s path as seen from the moving eye: upright standing, near level at 70 mph', () => {
  const fall = [0, -6.5, 0];
  const standing = streakOf(fall, [0, 0, 0]);
  assert.ok(Math.abs(standing[0]) < 1e-9 && standing[1] > 0, 'standing, its tail is straight above the drop');
  const length = Math.hypot(...standing);
  assert.ok(length > 0.25 && length < 0.5, `standing length ${length}`);
  const moving = streakOf(fall, [31.3, 0, 0]); // 70 mph along +x
  assert.ok(moving[0] > 4 * moving[1], 'at speed the tail is ahead, the streak nearly level');
  assert.ok(Math.hypot(...moving) > 4 * length, 'and far longer');
});

test('rain lies all over the windscreen, and only fresh drops where the blade has just been', async () => {
  const THREE = await import('three');
  const { createCabRain } = await import('../src/cabRain.js');
  const { PLACE } = await import('../src/placeLight.js');
  const { CAR } = await import('../src/config.js');
  const { layoutOf, sweptBy } = await import('../src/wiperModel.js');
  const { sweepRad } = CAR.wiper;
  const layout = layoutOf(CAR.wiper);
  const glass = new THREE.Group();
  const pane = new THREE.Mesh(new THREE.PlaneGeometry(0.7, 0.9, 4, 4));
  pane.name = 'windshield_glass_right';
  pane.matrix.makeTranslation(-0.9, 2.27, -0.1);
  glass.add(pane);
  const wiper = new THREE.Mesh(new THREE.BoxGeometry(0.05, 0.6, 0.02));
  wiper.updateMatrix();
  const rain = createCabRain(new THREE.MeshStandardMaterial(), wiper, new THREE.Group(), glass);
  const mesh = glass.children.find((child) => child.name === 'cab_drops');
  const before = [...PLACE.weather, ...PLACE.wiper];
  const drive = (from, to, rainNow) => {
    for (let t = from; t < to; t += 1 / 30) {
      const wipe = wiperAt(t, { rain: rainNow });
      PLACE.weather[1] = rainNow;
      PLACE.wiper.set([wipe?.sinceS ?? 0, wipe?.beforeS ?? 0, rainNow, sweepRad]);
      rain.update(0, t);
    }
  };
  drive(100, 115, 1);
  const { array } = mesh.geometry.attributes.place.data;
  let swept = 0, unswept = 0;
  const cells = 40;
  const areaOf = { swept: 0, unswept: 0 };
  const inArc = (x, y) => sweptBy(layout, x, y) !== null; // the band the pantograph's upright blade passes over
  for (let i = 0; i < cells * cells; i++) areaOf[inArc(-1.25 + (0.7 * (i % cells)) / cells, 1.82 + (0.9 * Math.floor(i / cells)) / cells) ? 'swept' : 'unswept']++;
  for (let i = 0; i < mesh.geometry.instanceCount; i++) inArc(array[i * 9], array[i * 9 + 1]) ? swept++ : unswept++;
  assert.ok(unswept > 200, `${unswept} drops where no blade reaches`);
  assert.ok(swept / areaOf.swept < 0.5 * (unswept / areaOf.unswept), `${swept} in the arc, ${unswept} outside it`);
  const wet = mesh.geometry.instanceCount;
  drive(115, 116, 0); // the glass is dry at once: nothing more lands
  assert.ok(mesh.geometry.instanceCount <= wet);
  PLACE.weather.set(before.slice(0, 4));
  PLACE.wiper.set(before.slice(4));
});

test('the Play screen shows what Live means whatever weather is picked, not only on Live', async () => {
  const { readFileSync } = await import('node:fs');
  const css = readFileSync(new URL('../src/ui/play.css', import.meta.url), 'utf8');
  const hint = css.match(/\.weather-hint \{[^}]*\}/)[0];
  assert.doesNotMatch(hint, /visibility: hidden/, 'Clear is the first pick, so a hint shown only on Live was never seen');
});

test('the Live hint sits under the weather swatches, not squeezed beside the label', async () => {
  const { readFileSync } = await import('node:fs');
  const html = readFileSync(new URL('../index.html', import.meta.url), 'utf8');
  const swatches = html.indexOf('id="trip-weather"');
  const hint = html.indexOf('id="trip-weather-hint"');
  assert.ok(swatches > 0 && hint > swatches, 'beside the label it wrapped onto two lines on a normal panel');
});

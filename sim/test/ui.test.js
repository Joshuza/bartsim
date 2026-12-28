// Tests for the game's screens that need no browser: settings kept in storage,
// the results, units and the stop gauge's scale (src/ui/, src/hud.js).
// Run with: npm test
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { gaugePosition } from '../src/hud.js';
import { loadingShare } from '../src/ui/loading.js';
import { LINE_FACTS } from '../src/ui/lineFacts.js';
import { driverOf, endWords, runFigures, stopsMade, stopWords } from '../src/ui/results.js';
import { defaultSettings, loadSettings, saveSettings, STORAGE_KEY, withSetting } from '../src/ui/settings.js';
import { clock, distanceIn, roundDistanceIn, speedIn, stopDistanceIn, timeToGo } from '../src/ui/units.js';

/** A stand-in for window.localStorage. */
function memoryStorage(initial = {}) {
  const items = { ...initial };
  return { items, getItem: (key) => items[key] ?? null, setItem: (key, value) => (items[key] = String(value)) };
}

test('every setting is under one of the tabs of Settings, and every tab shows a group', () => {
  const page = readFileSync(new URL('../index.html', import.meta.url), 'utf8');
  const css = readFileSync(new URL('../src/ui/pauseAndSettings.css', import.meta.url), 'utf8');
  const section = page.slice(page.indexOf('<section id="settings"')).split('</section>')[0];
  const tabs = [...section.matchAll(/name="settingsTab" value="(\w+)"/g)].map((m) => m[1]);
  const groups = section.split('<fieldset').slice(1);
  assert.deepEqual(groups.map((group) => group.match(/data-tab="(\w+)"/)[1]), tabs);
  for (const tab of tabs) assert.ok(css.includes(`[value='${tab}']:checked) fieldset:not([data-tab='${tab}'])`), `${tab} hides the other groups`);
  assert.ok(!section.split('<fieldset')[0].includes('data-setting'), 'no setting outside the groups');
});

test('settings saved to storage come back the same on the next visit', () => {
  const storage = memoryStorage();
  const changed = withSetting(withSetting(defaultSettings(), 'units', 'metric'), 'volume', 0.35);

  saveSettings(storage, changed);
  const loaded = loadSettings(storage);

  assert.deepEqual(loaded, changed);
  assert.equal(loaded.units, 'metric');
  assert.equal(loaded.volume, 0.35);
});

test('missing, mistyped and out-of-range stored settings fall back or are clamped', () => {
  const storage = memoryStorage({
    [STORAGE_KEY]: JSON.stringify({ volume: 7, units: 'furlongs', grade: 'yes', fovDeg: 10, hudScale: null, unknown: 1 }),
  });

  const loaded = loadSettings(storage);

  assert.equal(loaded.volume, 1); // clamped to its maximum
  assert.equal(loaded.units, 'imperial'); // not an option: the default
  assert.equal(loaded.grade, true); // wrong type: the default
  assert.equal(loaded.fovDeg, 40); // clamped to its minimum
  assert.equal(loaded.hudScale, 1);
  assert.equal('unknown' in loaded, false);
});

test('unreadable or blocked storage gives the defaults instead of an error', () => {
  const broken = memoryStorage({ [STORAGE_KEY]: '{not json' });
  const blocked = {
    getItem() {
      throw new Error('blocked');
    },
    setItem() {
      throw new Error('blocked');
    },
  };
  const warn = console.warn;
  console.warn = () => {}; // both paths warn on purpose; keep the test output quiet
  try {
    assert.deepEqual(loadSettings(broken), defaultSettings());
    assert.deepEqual(loadSettings(blocked), defaultSettings());
    assert.deepEqual(loadSettings(null), defaultSettings());
    assert.doesNotThrow(() => saveSettings(blocked, defaultSettings()));
  } finally {
    console.warn = warn;
  }
});

test('speed limits are off by default', () => {
  assert.equal(defaultSettings().limits, false);
});

test('withSetting returns a new object and rejects unknown settings', () => {
  const before = defaultSettings();
  const after = withSetting(before, 'muted', true);
  assert.equal(before.muted, false);
  assert.equal(after.muted, true);
  assert.throws(() => withSetting(before, 'nope', 1));
});

test('the results say who drove, with no score or tally', () => {
  const auto = { station: 'A', status: 'ok', errorM: 0, legS: 110, scheduledS: 120, mode: 'auto' };
  assert.equal(driverOf([auto, { ...auto, station: 'B' }]), 'Driven by the train');
  assert.equal(driverOf([auto, { ...auto, station: 'B', mode: 'manual' }]), 'Driven by you');
  // The train stopped itself but the player opened and closed the doors.
  const semi = { ...auto, operation: 'semi', closedDoors: true };
  assert.equal(driverOf([semi, { ...semi, station: 'B' }]), 'Driven by the train. You closed the doors.');
  assert.equal(driverOf([{ ...auto, operation: 'auto' }]), 'Driven by the train');
  assert.equal(driverOf([]), 'Driven by you');
});

test('stop words read the way a driver would say them', () => {
  assert.equal(stopWords({ status: 'ok', errorM: -0.84 }, 'metric'), '0.8 m short');
  assert.equal(stopWords({ status: 'ok', errorM: 1 }, 'imperial'), '3.3 ft past');
  assert.equal(stopWords({ status: 'ok', errorM: 0.01 }, 'metric'), 'On the mark');
  assert.equal(stopWords({ status: 'ran_through', errorM: 50 }, 'metric'), 'Ran through');
  assert.equal(stopWords({ status: 'ran_through', leftShut: true, errorM: 50 }, 'metric'), 'Doors not opened');
  assert.equal(stopWords({ status: 'overshot', errorM: 37.7 }, 'metric'), 'Overshot by 37.7 m', 'the figure the cab gave');
});

test('the results say the train arrived only when it stopped at the last station', () => {
  assert.equal(endWords([{ station: 'Ashby', status: 'ok' }, { station: 'Richmond', status: 'ok' }]), 'Arrived at Richmond');
  assert.equal(endWords([{ station: 'Ashby', status: 'ok' }, { station: 'Richmond', status: 'ran_through' }]), 'Trip over');
  assert.equal(endWords([]), 'Trip over');
});

test('units convert speed and distance for the player', () => {
  assert.deepEqual(speedIn('imperial', 31.2928), { value: 70, unit: 'mph' });
  assert.deepEqual(speedIn('metric', 25), { value: 90, unit: 'km/h' });
  assert.equal(distanceIn('metric', 1250), '1.3 km');
  assert.equal(distanceIn('imperial', 100), '328 ft');
  assert.equal(distanceIn('imperial', 1609.344), '1.0 mi');
  assert.equal(clock(125.9), '2:05');
  assert.deepEqual([31, 55, 60, 85, 165].map(timeToGo), ['31 s', '55 s', '1 min', '1 min', '3 min']);
});

test('a distance that runs down is read in steps, and to a tenth only in the last metres before the mark', () => {
  assert.equal(roundDistanceIn('imperial', 100), '350 ft');
  assert.equal(roundDistanceIn('metric', 123), '120 m');
  assert.equal(roundDistanceIn('metric', 2), '10 m', 'never nothing while there is some way to go');
  assert.equal(stopDistanceIn('metric', 12.4), '12 m');
  assert.equal(stopDistanceIn('metric', -1.44), '1.4 m');
  assert.equal(stopDistanceIn('imperial', 1.4), '4.6 ft');
});

test('the stop gauge puts the mark in the middle and keeps far distances on the scale', () => {
  assert.equal(gaugePosition(0), 0);
  assert.ok(gaugePosition(-3) < 0 && gaugePosition(3) > 0);
  assert.equal(gaugePosition(-1000), -1);
  // The last 10 m take more than a third of each half of the scale.
  assert.ok(Math.abs(gaugePosition(-10)) > 0.35);
});

test('the loading bar weighs every part by its bytes', () => {
  const MB = 1024 * 1024;
  assert.equal(loadingShare([]), 0);
  const parts = [
    { loaded: 10 * MB, total: 20 * MB, finished: false },
    { loaded: 0, total: 0, finished: true }, // finished without saying its size: half a megabyte
    { loaded: 1 * MB, total: 0.5 * MB, finished: false }, // more than it said: counts as all of it
  ];
  assert.equal(loadingShare(parts), (10 + 0.5 + 0.5) / (20 + 0.5 + 0.5));
});

test('the loading screen says the new cars are assembled in Plattsburgh, as BART does', () => {
  const cars = LINE_FACTS.find((fact) => fact.includes('Bombardier'));
  assert.match(cars, /assembled in Plattsburgh, New York/);
  assert.doesNotMatch(cars, /Pittsburg,/); // a plan of 2019; BART's 1,000th car still came from Plattsburgh in 2025
});

test('the loading facts are plain sentences', () => {
  for (const fact of LINE_FACTS) {
    assert.match(fact, /^[A-Z"'].*\.$/, fact);
    assert.doesNotMatch(fact, /—/, fact);
  }
});

test('the images the models fetch after their own files move the loading bar', async () => {
  const { followImages } = await import('../src/ui/loading.js');
  const reports = [];
  let done = 0;
  const loading = { task: () => ({ progress: (loaded, total) => reports.push([loaded, total]), done: () => (done += 1), finished: () => false }) };
  const manager = { itemStart() {}, itemEnd() {}, itemError() {} };
  followImages(loading, manager, () => 100); // every image is 100 bytes
  manager.itemStart('/sf/stations/a.glb'); // the model's own file counts itself (models.js)
  manager.itemStart('/textures/a.jpg');
  manager.itemStart('/textures/b.jpg');
  manager.itemEnd('/textures/a.jpg');
  assert.deepEqual(reports.at(-1), [100, 200]); // one of two, the total estimated from the first
  manager.itemStart('/textures/c.jpg');
  manager.itemError('/textures/b.jpg'); // three.js then tells its end too: one image, counted once
  manager.itemEnd('/textures/b.jpg');
  assert.deepEqual(reports.at(-1), [200, 300]);
  assert.equal(done, 0);
  manager.itemEnd('/textures/c.jpg');
  assert.equal(done, 1); // all the images in are the part done
});

test('with sizes from the index the textures total is known before any image starts, and holds', async () => {
  const { followImages } = await import('../src/ui/loading.js');
  const reports = [];
  let options = null;
  let done = 0;
  const loading = {
    task: (label, given) => ((options = given), { progress: (loaded, total) => reports.push([loaded, total]), done: () => (done += 1), finished: () => false }),
  };
  const manager = { itemStart() {}, itemEnd() {}, itemError() {} };
  const images = followImages(loading, manager, () => 100);
  images.expect('a.jpg', 100);
  images.expect('b.jpg', 300);
  images.expect('a.jpg', 100); // shared by two models: counted once
  assert.deepEqual(reports.at(-1), [0, 400]);
  assert.equal(options.trailing, true); // it ends with the models, which wait for their images
  manager.itemStart('/textures/a.jpg');
  manager.itemEnd('/textures/a.jpg');
  assert.deepEqual(reports.at(-1), [100, 400]); // the total did not grow as images started
  assert.equal(done, 0); // b.jpg is still to come
});

test('a station the train ran through or overshot is not counted as a stop', () => {
  const at = (status) => ({ station: 'A', status, errorM: 0 });
  assert.equal(stopsMade([at('ok'), at('ran_through'), at('overshot'), at('ok')]), 2);
});

test('the results figures are the distance with its stops and the run time, nothing more', () => {
  const ride = { distanceM: 16093.44 };
  const figures = runFigures(7, 790, ride, 'imperial');
  assert.deepEqual(figures.map((f) => f.label), ['Distance', 'Trip time']);
  assert.equal(figures[0].value, '10.0 mi');
  assert.equal(figures[0].detail, '7 stops'); // as the trip says it before the run
  assert.equal(runFigures(1, 200, ride, 'imperial')[0].detail, '1 stop');
  assert.equal(figures[1].value, '13:10');
  assert.equal(figures[1].detail, 'from the first station to the last');
});

test('an image that started in the menu may end before the bar counts any', async () => {
  const { followImages } = await import('../src/ui/loading.js');
  const manager = { itemStart() {}, itemEnd() {}, itemError() {} };
  let parts = 0;
  followImages({ task: () => (parts += 1, { progress() {}, done() {}, finished: () => false }) }, manager, () => 1);
  manager.itemEnd('/textures/early.webp');
  assert.equal(parts, 0);
  manager.itemStart('/textures/late.webp');
  assert.equal(parts, 1);
});

// Settings with the game open in two tabs (behind: a change made in one keeps what the other saved
// since, and a trip already running keeps its graphics until the next one. Run with `npm test` in sim/.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { changeSetting, drivenWith, loadSettings, STORAGE_KEY, tripAfter } from '../src/ui/settings.js';

const fakeStorage = () => {
  const items = new Map();
  return { getItem: (key) => items.get(key) ?? null, setItem: (key, value) => items.set(key, String(value)) };
};
const stored = (storage) => JSON.parse(storage.getItem(STORAGE_KEY));

test('a change in one tab keeps the graphics quality another tab saved since', () => {
  const storage = fakeStorage();
  const older = changeSetting(storage, loadSettings(storage), 'renderQuality', 'balanced').settings;
  changeSetting(storage, loadSettings(storage), 'renderQuality', 'high'); // the newer tab
  const { settings, saved } = changeSetting(storage, older, 'volume', 0.3);
  assert.ok(saved);
  assert.equal(stored(storage).renderQuality, 'high');
  assert.equal(stored(storage).volume, 0.3);
  assert.equal(settings.renderQuality, 'high'); // what the older tab's Settings shows from then on
});

test('where nothing can be saved, a change still applies to this visit', () => {
  const { settings, saved } = changeSetting(null, loadSettings(null), 'volume', 0.3);
  assert.equal(saved, false);
  assert.equal(settings.volume, 0.3);
});

test('where the saved settings can be read and not written, each change keeps the ones before it', () => {
  const storage = { getItem: () => JSON.stringify({ weather: 'clear', cars: '8' }), setItem() { throw new Error('denied'); } };
  const { warn } = console;
  console.warn = () => {};
  try {
    const first = changeSetting(storage, loadSettings(storage), 'weather', 'rain', false);
    const second = changeSetting(storage, first.settings, 'cars', '5', !first.saved);
    assert.deepEqual([second.settings.weather, second.settings.cars, second.saved], ['rain', '5', false]);
  } finally {
    console.warn = warn;
  }
  const menus = readFileSync(new URL('../src/ui/menus.js', import.meta.url), 'utf8');
  assert.match(menus, /changeSetting\(storage, settings, key, value, unsaved\)/);
});

test('a trip already running keeps its graphics while Settings shows the newer ones', () => {
  const trip = changeSetting(null, loadSettings(null), 'renderQuality', 'balanced').settings;
  const shown = changeSetting(null, { ...trip, volume: 0.2 }, 'renderQuality', 'performance').settings;
  const driven = drivenWith(shown, trip);
  assert.equal(driven.renderQuality, 'balanced');
  assert.equal(driven.drawDistanceM, trip.drawDistanceM);
  assert.equal(driven.renderScale, trip.renderScale);
  assert.equal(driven.volume, 0.2);
});

test('one graphics setting changed on a trip changes that one, whatever another tab picked since', () => {
  const storage = fakeStorage();
  const trip = changeSetting(storage, loadSettings(storage), 'renderQuality', 'performance').settings;
  changeSetting(storage, loadSettings(storage), 'renderQuality', 'best'); // the other tab
  const { settings } = changeSetting(storage, trip, 'drawDistanceM', 300);
  const after = tripAfter(trip, settings, 'drawDistanceM');
  assert.equal(settings.renderQuality, 'best', 'the next trip has the other tab\'s level');
  assert.deepEqual([after.renderQuality, after.renderScale, after.bloom, after.drawDistanceM], ['performance', 0.85, false, 300]);
  const picked = changeSetting(storage, after, 'renderQuality', 'high').settings;
  const high = tripAfter(after, picked, 'renderQuality');
  assert.deepEqual([high.renderQuality, high.renderScale, high.bloom, high.drawDistanceM], ['high', 1, true, 600], 'a level brings all of its own');
  assert.equal(tripAfter(trip, settings, 'volume'), trip);
});

test('the menus follow settings saved by another tab', () => {
  const menus = readFileSync(new URL('../src/ui/menus.js', import.meta.url), 'utf8');
  assert.match(menus, /addEventListener\('storage'/);
});

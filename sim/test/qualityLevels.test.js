// The graphics quality levels and how a pick goes into the settings (src/qualityLevels.js, src/ui/settings.js).
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { afterEach, test } from 'node:test';
import { OCCLUSION } from '../src/ambientOcclusion.js';
import { DETAIL, LEVELS, setDetail } from '../src/qualityLevels.js';
import { levelsAsked } from '../src/ui/qualityScreen.js';
import { createRenderQuality } from '../src/renderQuality.js';
import { SUN_SHADOW } from '../src/sunShadows.js';
import { carriedSettings, carryQuery, changeSetting, defaultSettings, firstAnswers, firstVisit, loadSettings, saveSettings, SETTINGS, STORAGE_KEY, unaskedLevel, withSetting } from '../src/ui/settings.js';

const ids = Object.keys(LEVELS);
const storageWith = (value) => ({ getItem: (key) => (key === STORAGE_KEY ? value : null) });
afterEach(() => setDetail('auto'));

test('every level can be picked in the settings and has its own light and shadow numbers', () => {
  for (const id of ids) {
    assert.ok(SETTINGS.renderQuality.options.includes(id) || id === 'phone', id); // Phone: on the test version for phones alone (phoneLevel.test.js)
    assert.ok(id in OCCLUSION.levels, id);
    assert.ok(id in SUN_SHADOW.levels, id);
  }
});

test('no level draws less than the one before it', () => {
  for (const key of ['leastRatio', 'mostRatio', 'scenery', 'trees', 'traffic', 'people', 'peopleMost', 'farTown', 'film', 'halfFromPx', 'sharpness', 'reflectionPx', 'mirrorScale', 'startMB', 'lineMB']) {
    for (let i = 1; i < ids.length; i++) assert.ok(LEVELS[ids[i]][key] >= LEVELS[ids[i - 1]][key], `${key}: ${ids[i]} under ${ids[i - 1]}`);
  }
});

test('a picked level brings its settings, which can be changed after, and the settings it does not name stay', () => {
  const before = { ...defaultSettings(), volume: 0.3, units: 'metric' };
  const light = withSetting(before, 'renderQuality', 'performance');
  assert.equal(light.drawDistanceM, LEVELS.performance.settings.drawDistanceM);
  assert.equal(light.bloom, false);
  assert.equal(light.volume, 0.3);
  assert.equal(light.units, 'metric');
  assert.equal(withSetting(light, 'bloom', true).renderQuality, 'performance');
  for (const id of ids) for (const [key, value] of Object.entries(LEVELS[id].settings)) assert.equal(withSetting(before, key, value)[key], value, `${id} ${key} is out of the setting's range`);
});

test('changing a setting before Start does not answer the first ride\'s questions', () => {
  const kept = {};
  const storage = { getItem: (key) => kept[key] ?? null, setItem: (key, value) => (kept[key] = value) };
  saveSettings(storage, withSetting(loadSettings(storage), 'volume', 0.4));
  assert.equal(firstVisit(storage), true, 'after a reload');
  saveSettings(storage, withSetting(loadSettings(storage), 'answeredFirst', true)); // Start
  assert.equal(firstVisit(storage), false);
  const old = storageWith(JSON.stringify({ volume: 0.4 })); // from before Start was kept
  assert.equal(loadSettings(old).answeredFirst, true, 'and stays a returning player once something is saved again');
});

test('a ride opened by its address by someone never asked draws Balanced, and the menu still asks', () => {
  const kept = {};
  const storage = { getItem: (key) => kept[key] ?? null, setItem: (key, value) => (kept[key] = value) };
  const fresh = loadSettings(storage);
  assert.deepEqual([unaskedLevel(fresh).renderQuality, unaskedLevel(fresh).drawDistanceM], ['balanced', LEVELS.balanced.settings.drawDistanceM]);
  assert.equal(unaskedLevel(withSetting(fresh, 'renderScale', 0.5)).renderScale, 0.5, 'a setting changed by hand stays');
  assert.equal(unaskedLevel(withSetting(fresh, 'renderQuality', 'high')).renderQuality, 'high', 'and so does a level');
  changeSetting(storage, fresh, 'volume', 0.4); // in that ride: menus.js saves its own settings, never the ride's
  assert.equal(firstVisit(storage), true, 'the menu still asks');
  assert.equal(levelsAsked(loadSettings(storage), 'high').picked, 'high', 'with the recommended level selected');
  const menus = readFileSync(new URL('../src/ui/menus.js', import.meta.url), 'utf8');
  assert.match(menus, /skipTitle && firstVisit\(carried \?\? storage\) \? unaskedLevel\(settings, starting\) : settings/, 'only by an address, and only before the first answer: an Auto chosen since stays');
  assert.match(menus, /tripSettings = drawnWith\(\);/);
  assert.match(readFileSync(new URL('../src/game.js', import.meta.url), 'utf8'), /applyQuality\(menus\.drawnWith, /, 'loading makes all ready for the same level, so nothing is built again as the ride begins');
});

const answer = (settings, answers, starting) => firstAnswers(settings, answers, starting).reduce((now, [key, value]) => withSetting(now, key, value), settings);

test('the first ride\'s questions start from what was picked in Settings, and Start keeps it', () => {
  const fresh = defaultSettings();
  assert.deepEqual(levelsAsked(fresh, 'balanced'), { ids: ['performance', 'balanced', 'high'], picked: 'balanced' }, 'nothing picked: the one recommended');
  let own = withSetting(withSetting(withSetting(fresh, 'renderQuality', 'performance'), 'renderScale', 0.5), 'operation', 'manual');
  assert.equal(levelsAsked(own, 'high').picked, 'performance');
  own = answer(own, { quality: 'performance', operation: own.operation });
  assert.deepEqual([own.renderQuality, own.renderScale, own.operation, own.answeredFirst], ['performance', 0.5, 'manual', true]);
  const other = answer(own, { quality: 'high', operation: 'auto' });
  assert.deepEqual([other.renderQuality, other.renderScale, other.operation], ['high', 1, 'auto'], 'another level picked there brings its settings');
});

test('Best, picked in Settings, takes the place of High in the first ride\'s questions', () => {
  assert.deepEqual(levelsAsked(withSetting(defaultSettings(), 'renderQuality', 'best'), 'high'), { ids: ['performance', 'balanced', 'best'], picked: 'best' });
});

test('graphics settings changed on their own stay when the first ride\'s level is taken', () => {
  const own = answer(withSetting(defaultSettings(), 'renderScale', 0.5), { quality: 'performance', operation: 'semi' });
  assert.deepEqual([own.renderQuality, own.renderScale, own.drawDistanceM, own.bloom], ['performance', 0.5, 400, false]);
  const phone = { renderScale: 0.6 }; // what this device starts with is no choice of the player's
  assert.equal(answer({ ...defaultSettings(), ...phone }, { quality: 'balanced', operation: 'semi' }, phone).renderScale, 1);
});

test('choices that cannot be saved go along to the next page', () => {
  const blocked = { getItem: () => null, setItem() { throw new Error('denied'); } };
  let settings = loadSettings(blocked);
  for (const [key, value] of [['cars', '10'], ['weather', 'rain'], ['operation', 'manual'], ['renderQuality', 'performance'], ['bloom', true]]) settings = withSetting(settings, key, value);
  const { warn } = console;
  console.warn = () => {};
  try {
    assert.equal(saveSettings(blocked, settings), false);
    assert.equal(saveSettings(null, settings), false);
  } finally {
    console.warn = warn;
  }
  const query = carryQuery('?play=1&from=Ashby', settings, true);
  assert.equal(new URLSearchParams(query).get('from'), 'Ashby');
  assert.deepEqual(loadSettings(carriedSettings(new URLSearchParams(query))), settings);
  assert.equal(carryQuery(query, settings, false), 'play=1&from=Ashby', 'once saving works they are left out');
  assert.equal(carriedSettings(new URLSearchParams('play=1')), null);
  console.warn = () => {};
  try {
    assert.deepEqual(loadSettings(carriedSettings(new URLSearchParams('settings=nonsense'))), defaultSettings());
  } finally {
    console.warn = warn;
  }
});

test('a settings record that is no record counts as none, saved or in the address', () => {
  for (const wrong of ['"old"', '7', 'true', '[1]', 'null']) {
    assert.deepEqual(loadSettings(storageWith(wrong)), defaultSettings(), wrong);
    assert.equal(firstVisit(storageWith(wrong)), true, wrong);
  }
  assert.deepEqual(loadSettings(carriedSettings(new URLSearchParams('settings=%22old%22'))), defaultSettings());
});

test('a saved setting means a returning player, who is not asked and keeps what was saved', () => {
  assert.equal(firstVisit(storageWith(null)), true);
  assert.equal(firstVisit(null), true);
  const saved = JSON.stringify({ renderQuality: 'high', drawDistanceM: 300 });
  assert.equal(firstVisit(storageWith(saved)), false);
  const settings = loadSettings(storageWith(saved));
  assert.equal(settings.renderQuality, 'high');
  assert.equal(settings.drawDistanceM, 300);
  assert.equal(loadSettings(storageWith(JSON.stringify({ volume: 0.5 }))).renderQuality, 'auto');
});

test('a picked level holds its pixels and its effects however slow the frames are', () => {
  for (const id of ids) {
    const quality = createRenderQuality();
    const ratio = quality.configure(id, 2, 1);
    for (let i = 0; i < 2000; i++) assert.equal(quality.frame(i % 2 ? 16 : 70), null);
    assert.equal(quality.ratio, ratio);
    assert.equal(quality.effects, id);
  }
});

test('Best draws more pixels than an ordinary screen has, and the others never do', () => {
  const ratioOn = (id, screenRatio) => createRenderQuality().configure(id, screenRatio, 1);
  assert.equal(ratioOn('best', 1), 2);
  assert.equal(ratioOn('best', 2), 2);
  for (const id of ['performance', 'balanced', 'high']) assert.equal(ratioOn(id, 1), 1);
});

test('Auto keeps High textures with Balanced background reach, and textures stay the same during a trip', () => {
  setDetail('auto');
  for (const key of ['halfFromPx', 'trainHalfFromPx', 'sharpness', 'scenery']) assert.equal(DETAIL[key], LEVELS.high[key], key);
  for (const key of ['nearTown', 'farTown', 'treeRange', 'traffic']) assert.equal(DETAIL[key], LEVELS.balanced[key], key);
  setDetail('performance', true);
  assert.equal(DETAIL.trees, LEVELS.performance.trees);
  assert.equal(DETAIL.halfFromPx, LEVELS.high.halfFromPx);
  setDetail('performance');
  assert.deepEqual(DETAIL, LEVELS.performance);
});

test('settings carried in a copied link do not replace those of a player whose browser keeps its own', () => {
  const params = new URLSearchParams(carryQuery('', withSetting(defaultSettings(), 'units', 'metric'), true));
  const kept = new Map();
  const working = { getItem: (key) => kept.get(key) ?? null, setItem: (key, value) => kept.set(key, value), removeItem: (key) => kept.delete(key) };
  assert.equal(carriedSettings(params, working), null);
  assert.equal(kept.size, 0, 'trying it out leaves nothing behind');
  const full = { ...working, setItem() { throw new Error('full'); } };
  for (const storage of [null, full]) assert.equal(loadSettings(carriedSettings(params, storage)).units, 'metric');
});

test('trying whether the browser keeps settings leaves what the site\'s other pages saved', () => {
  const kept = new Map([['settings', 'of another page']]);
  const storage = { getItem: (key) => kept.get(key) ?? null, setItem: (key, value) => kept.set(key, value), removeItem: (key) => kept.delete(key) };
  carriedSettings(new URLSearchParams({ settings: '{}' }), storage);
  assert.deepEqual([...kept], [['settings', 'of another page']]);
});

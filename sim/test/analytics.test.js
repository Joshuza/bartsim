// What is counted, and when nothing is (src/analytics.js). Google's file is never loaded here: a stub page takes its place.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

const ID = 'G-TEST123456';
const fresh = (() => { let n = 0; return () => import(`../src/analytics.js?${n++}`); })(); // its state is one page's

/** A visitor's page, on the real site unless told otherwise. */
function visitor({ hostname = 'bartsimulator.com', navigator = {}, saved = null, referrer = '' } = {}) {
  const [scripts, cookies, listeners] = [[], [], {}];
  return {
    scripts, cookies, listeners,
    location: { hostname, origin: `https://${hostname}`, pathname: '/' , search: '?from=Glen+Park' },
    navigator,
    localStorage: { getItem: () => saved },
    addEventListener: (name, listener) => (listeners[name] = listener),
    document: { referrer, head: { append: (script) => scripts.push(script) }, createElement: () => ({}), set cookie(text) { cookies.push(text); } },
    get sent() { return (this.dataLayer ?? []).map((entry) => [...entry]); },
    events() { return this.sent.filter(([kind]) => kind === 'event').map(([, name, details]) => [name, details]); },
  };
}

test('the id in the code is empty or a real one, and empty loads nothing', async () => {
  const analytics = await fresh();
  assert.match(analytics.MEASUREMENT_ID, /^(G-[A-Z0-9]{8,12})?$/);
  const page = visitor();
  analytics.setCounting(true, { id: '', page });
  analytics.count('trip_start', {});
  assert.deepEqual([page.scripts, page.dataLayer], [[], undefined]);
});

test('nobody is counted on a development computer, in an automated browser, or who asks not to be', async () => {
  const cases = [
    { hostname: 'localhost' }, { hostname: '127.0.0.1' }, { hostname: '[::1]' }, { hostname: '192.168.1.7' }, { hostname: 'mac.local' }, { hostname: '' },
    { navigator: { webdriver: true } }, { navigator: { doNotTrack: '1' } }, { navigator: { globalPrivacyControl: true } },
  ];
  for (const what of cases) {
    const page = visitor(what);
    (await fresh()).setCounting(true, { id: ID, page });
    assert.equal(page.scripts.length, 0, JSON.stringify(what));
  }
});

test('consent comes before everything, storage is denied in Europe, and ads and signals are off everywhere', async () => {
  const page = visitor();
  (await fresh()).setCounting(true, { id: ID, page });
  assert.equal(page.scripts[0].src, `https://www.googletagmanager.com/gtag/js?id=${ID}`);
  const [everywhere, europe, js, config] = page.sent;
  for (const [kind, what, choice] of [everywhere, europe]) {
    assert.deepEqual([kind, what], ['consent', 'default']);
    for (const ad of ['ad_storage', 'ad_user_data', 'ad_personalization']) assert.equal(choice[ad], 'denied');
  }
  assert.equal(everywhere[2].region, undefined);
  assert.equal(europe[2].analytics_storage, 'denied');
  assert.equal(europe[2].region.length, 32); // the EEA's 30, the United Kingdom and Switzerland
  for (const country of ['DE', 'FR', 'IS', 'LI', 'NO', 'GB', 'CH']) assert.ok(europe[2].region.includes(country), country);
  assert.equal(js[0], 'js');
  assert.deepEqual(config, ['config', ID, { allow_google_signals: false, allow_ad_personalization_signals: false, page_location: 'https://bartsimulator.com/', page_referrer: '' }]);
});

test('the page before this one is told by its site alone, so no trip or setting of ours goes along', async () => {
  const told = { 'https://bartsimulator.com/?from=Glen+Park&train=legacy#x': 'https://bartsimulator.com', 'https://www.reddit.com/r/Bart/comments/1?a=b': 'https://www.reddit.com', 'android-app://com.reddit.frontpage/': 'android-app://com.reddit.frontpage', '': '' };
  for (const [referrer, site] of Object.entries(told)) {
    const page = visitor({ referrer });
    (await fresh()).setCounting(true, { id: ID, page });
    assert.equal(page.sent.find(([kind]) => kind === 'config')[2].page_referrer, site);
    assert.doesNotMatch(JSON.stringify(page.sent), /Glen|legacy|comments/);
  }
});

test('Google gets the arguments object its file reads, not an array', async () => {
  const page = visitor();
  (await fresh()).setCounting(true, { id: ID, page });
  assert.equal(Object.prototype.toString.call(page.dataLayer[0]), '[object Arguments]');
});

test('the switch in Settings stops it at once, clears what Google kept, and starts it again without a second load', async () => {
  const analytics = await fresh();
  const page = visitor({ hostname: 'www.bartsimulator.com' });
  analytics.setCounting(true, { id: ID, page });
  analytics.setCounting(false, { id: ID, page });
  assert.equal(page[`ga-disable-${ID}`], true);
  assert.ok(page.cookies.some((text) => text.startsWith('_ga=; Max-Age=0') && text.endsWith('domain=bartsimulator.com')));
  assert.ok(page.cookies.some((text) => text.startsWith('_ga_TEST123456=;')));
  analytics.count('trip_start', {});
  assert.deepEqual(page.events(), []);
  analytics.setCounting(true, { id: ID, page });
  analytics.count('trip_start', {});
  assert.equal(page[`ga-disable-${ID}`], false);
  assert.equal(page.scripts.length, 1);
  assert.equal(page.events().length, 1);
});

test('the pages without the game follow the switch in Settings, and show it only where visits are counted', async () => {
  const { switchedOn, countVisit } = await fresh();
  const kept = (text) => ({ localStorage: { getItem: () => text } });
  assert.equal(switchedOn(kept('{"analytics":false}')), false);
  for (const text of [null, 'not json', '{"volume":1}', '{"analytics":true}']) assert.equal(switchedOn(kept(text)), true);
  assert.equal(switchedOn({ get localStorage() { throw new Error('storage refused'); } }), true);
  for (const [id, saved, scripts, hidden] of [['', null, 0, true], [ID, '{"analytics":false}', 0, false], [ID, null, 1, false]]) {
    const page = visitor({ saved });
    const part = { hidden: true };
    page.document.querySelectorAll = () => [part];
    countVisit({ id, page });
    assert.deepEqual([page.scripts.length, part.hidden], [scripts, hidden]);
  }
});

test('the box on the privacy page keeps the other settings, and a first visit stays one', async () => {
  const { keepChoice } = await fresh();
  for (const [before, after] of [[null, { answeredFirst: false, analytics: false }], ['{"volume":0.3,"answeredFirst":true}', { volume: 0.3, answeredFirst: true, analytics: false }]]) {
    let saved = before;
    const page = visitor();
    page.localStorage = { getItem: () => saved, setItem: (_, text) => (saved = text) };
    keepChoice(false, { id: ID, page });
    assert.deepEqual(JSON.parse(saved), after);
  }
});

test('a trip is counted from its start through its stations to one end', async () => {
  const analytics = await fresh();
  const page = visitor();
  analytics.setCounting(true, { id: ID, page });
  const run = { results: [], clock: 0 };
  const trip = analytics.countTrip({ line: 'red', direction: 'north', from: 'Glen Park' }, { train: 'legacy', operation: 'semi', renderQuality: 'auto', volume: 1 });
  trip.follow(run);
  run.results.push({ status: 'ok' });
  trip.follow(run);
  trip.follow(run);
  run.results.push({ status: 'ran_through' }, { status: 'ok' });
  run.clock = 610;
  trip.end(run);
  trip.end(run);
  assert.deepEqual(page.events(), [
    ['trip_start', { start_station: 'Glen Park', direction: 'north', train: 'legacy', driving_mode: 'semi', quality: 'auto' }],
    ['station_reached', { number: 1 }],
    ['station_reached', { number: 2 }],
    ['trip_end', { stops: 2, minutes: 10 }],
  ]);
});

test('an error is counted by its words alone, without addresses, and at most five times', async () => {
  const analytics = await fresh();
  const page = visitor();
  analytics.setCounting(true, { id: ID, page });
  analytics.countErrors(page);
  page.listeners.error({ error: null }); // another site's script, or a picture
  page.listeners.unhandledrejection({ reason: new Error('https://bartsimulator.com/sf/a.glb?x=1 answered 404') });
  for (let i = 0; i < 9; i++) page.listeners.error({ error: new Error('x'.repeat(300)) });
  const messages = page.events().map(([name, { message }]) => (assert.equal(name, 'game_error'), message));
  assert.equal(messages.length, 5);
  assert.equal(messages[0], '(address) answered 404');
  assert.equal(messages[1].length, 100);
});

test('it imports nothing, as two kinds of page load it unbuilt, and reads the settings where the game keeps them', () => {
  const source = readFileSync(new URL('../src/analytics.js', import.meta.url), 'utf8');
  assert.doesNotMatch(source, /^import /m);
  const settings = readFileSync(new URL('../src/ui/settings.js', import.meta.url), 'utf8');
  assert.ok(settings.includes("STORAGE_KEY = 'bartsim.settings'") && source.includes("SETTINGS_KEY = 'bartsim.settings'"));
  assert.match(settings, /\banalytics: \{ default: true \}/);
});

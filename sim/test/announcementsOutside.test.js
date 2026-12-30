// The announcements heard from outside the cars: "The doors are closing" all along a platform, and every line in
// every outside view, lower than on board but never gone, with its caption. The real src/audio/engine.js and listener.js run on a
// stand-in for Web Audio; levels are the gain from a recording to the speakers, without the reverb.
// Run with: npm test
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';
import { announcementFor } from '../src/audio/announcements.js';
import { ARRIVALS_DIP_DB, chimeLevel, createListener } from '../src/audio/listener.js';
import { setTrain, TRAIN } from '../src/config.js';
import { createTrack } from '../src/track.js';
import { FakeContext, recording } from './fakeAudio.js';

const RATE = 8000;
const FRAME_S = 1 / 30;
const FRONT_S = 1000;
const LINES = {
  closing: { type: 'train_doors_closing', voice: 'train', words: 'The doors are closing. Please stand clear of the doors.' },
  next: { type: 'train_next_station', voice: 'train', words: 'The next station is Powell Street.' },
  platform: { type: 'platform_stand_back', voice: 'george', words: 'Please stand behind the yellow safety strip.' },
};
const LINE_S = 3;
const ARRIVES_S = 6; // a platform line giving a train's arrival time, longer than "The doors are closing"
const CROWD_S = 7; // the crowd clip's length, which tells its sources from the lines'
const CHIME_S = 4; // the door chime's, and the door leaves'
const DOOR_S = 5;
const PLATFORM_STATION = { name: 'Powell Street' };
const NEXT_TRAIN = { cars: 9, line: 'Yellow', destination: 'San Francisco International Airport', inS: 300 };
const arrives = announcementFor('opposite_arrives_in', PLATFORM_STATION, { ...NEXT_TRAIN, direction: 'south', minutes: 5 });

// A straight, level line running east (+x). Where the camera stands, and how far that is from the platform's end along the track.
const station = (name, start) => ({ name, gtfs_stop_id: name, s_center: start + 107, s_platform_start: start, s_platform_end: start + 214 });
const points = Array.from({ length: 1501 }, (_, i) => [i * 2, i * 2, 0, 0]);
const track = createTrack({ points, stations: [station('A', 100), station('B', 2500)] });
const REAR_S = FRONT_S - TRAIN.lengthM;
const PLACES = {
  cab: { view: 'cab', at: [FRONT_S - 3, 2.5, 0] },
  saloon: { view: 'passenger', at: [FRONT_S - 60, 2.3, 0] },
  'platform beside the cab': { view: 'trackside', at: [FRONT_S, 2.7, 5] },
  'platform middle': { view: 'trackside', at: [(FRONT_S + REAR_S) / 2, 2.7, 5] },
  'platform far end': { view: 'trackside', at: [REAR_S, 2.7, 5] },
  'platform 100 m past the train': { view: 'trackside', at: [REAR_S - 100, 2.7, 5] },
  'outside': { view: 'outside', at: [FRONT_S - 50, 6, 20] },
  'trackside 400 m ahead': { view: 'trackside', at: [FRONT_S + 400, 3, 15], platformOffsetM: null },
  'high over the line': { view: 'outside', at: [FRONT_S, 300, 200] },
};
const atStation = (place) => PLACES[place].platformOffsetM !== null; // the platform is within earshot

class EngineContext extends FakeContext {
  sampleRate = RATE;
  async resume() {}
  async decodeAudioData(bytes) { return recording(bytes.byteLength, RATE); }
  createBuffer(channels, length) {
    const data = Array.from({ length: channels }, () => new Float32Array(length));
    return { length, duration: length / RATE, getChannelData: (i) => data[i] };
  }
  createConvolver() { return Object.assign(this.createGain(), { connect: (next) => next }); }
  createWaveShaper() { return this.createDynamicsCompressor(); }
  createDynamicsCompressor() {
    return Object.assign(this.createGain(), Object.fromEntries(['threshold', 'knee', 'ratio', 'attack', 'release'].map((name) => [name, {}])));
  }
}

const context = new EngineContext();
const before = { window: globalThis.window, document: globalThis.document, AudioContext: globalThis.AudioContext, fetch: globalThis.fetch };
Object.assign(globalThis, {
  window: { addEventListener() {}, removeEventListener() {}, location: { origin: 'http://sim', pathname: '/' } },
  document: { referrer: '' },
  AudioContext: function AudioContext() { return context; },
  fetch: async (url) => new Response(new ArrayBuffer(String(url).includes('crowd') ? CROWD_S : String(url).includes('arrives') ? ARRIVES_S : String(url).includes('chime') ? CHIME_S : /leaves|legacy_door_close/.test(String(url)) ? DOOR_S : LINE_S)),
});
test.after(() => Object.assign(globalThis, before));
const { createAudio, loadAudioManifest } = await import('../src/audio/engine.js');
const audio = await createAudio({ clips: [{ role: 'door_chime', url: 'chime' }, { role: 'door_close', url: 'leaves' }, { role: 'crowd', url: 'crowd', loop: true }, { role: 'announcement', voice: arrives.voice, words: arrives.text, url: 'arrives' }, ...Object.entries(LINES).map(([url, { voice, words }]) => ({ role: 'announcement', voice, words, url }))] }, undefined, undefined, [station('Powell Street', 100)]);
await audio.start();
await audio.loadLater();

const crowdDb = () => 20 * Math.log10([...context.sources].filter(({ buffer }) => buffer.duration === CROWD_S).reduce((sum, source) => sum + context.gainFrom(source), 0));

/** The listener at a place, and a function that runs one frame there. */
function standAt(place, { speedMph = 0, doors = 'open' } = {}, engine = audio) {
  const { view, at, platformOffsetM = 0 } = PLACES[place];
  const ear = createListener(track);
  const matrixWorld = { elements: [0, 0, 1, 0, 0, 1, 0, 0, 1, 0, 0, 0, ...at, 1] };
  ear.update({ camera: { matrixWorld }, mode: view === 'cab' ? 'cab' : 'outside', current: view, s: at[0] }, { train: { s: FRONT_S, v: speedMph * 0.447 }, doors });
  const levels = { speedMph, frictionBrake: 0, squeal: 0, tube: false, space: 'station', heardSpace: 'station', platformOffsetM, platformSide: 'left', platformStation: platformOffsetM === null ? null : 'A', otherTrack: { shared: false, side: 'left' } };
  return (events = [], nextTrain = undefined) => {
    context.advance(FRAME_S);
    engine.update({ levels, events }, ear, [], nextTrain);
  };
}

/** How loud a line is at a place, in dB, its caption there, and how much the crowd dips under it. */
async function heard(line, place, state) {
  const update = standAt(place, state);
  for (let t = 0; t < 8; t += FRAME_S) update();
  const crowdBefore = crowdDb();
  const earlier = new Set(context.sources);
  update([{ type: LINES[line].type, station: PLATFORM_STATION }]);
  await new Promise((resolve) => { setTimeout(resolve, 20); }); // the recording is unpacked
  for (let t = 0; t < 1; t += FRAME_S) update();
  const [source] = [...context.sources].filter((one) => !earlier.has(one) && one.buffer.duration === LINE_S);
  assert.ok(source, `${line} plays at ${place}`);
  const said = { db: 20 * Math.log10(context.gainFrom(source)), caption: audio.caption, crowdDip: crowdBefore - crowdDb() };
  for (let t = 0; t < LINE_S; t += FRAME_S) update();
  return { ...said, crowdAfter: crowdDb() - crowdBefore };
}

const OUTSIDE = Object.keys(PLACES).filter((place) => !['cab', 'saloon'].includes(place));
const ON_PLATFORM = OUTSIDE.filter((place) => place.startsWith('platform'));

if (process.env.LEVELS) {
  test('levels', async () => {
    for (const place of Object.keys(PLACES)) {
      const row = [await heard('closing', place), await heard('next', place, { speedMph: 46, doors: 'closed' }), await heard('platform', place)];
      console.log(`LEVEL ${place.padEnd(32)} ${row.map(({ db, caption }) => `${db.toFixed(1)}${caption ? '' : ' (no caption)'}`.padStart(22)).join('')}`);
    }
  });
}

test('"The doors are closing" is 3 dB over the other lines from outside, under the platform voices, and as before on board', async () => {
  const full = (await heard('next', 'cab', { speedMph: 46, doors: 'closed' })).db;
  for (const place of OUTSIDE) {
    const [closing, next] = [(await heard('closing', place)).db, (await heard('next', place)).db];
    assert.ok(Math.abs(closing - next - 3) < 0.1, `${place}: ${(closing - next).toFixed(1)} dB over the other lines`);
  }
  for (const place of ['cab', 'saloon']) assert.ok(Math.abs((await heard('closing', place)).db - (await heard('next', place)).db) < 0.1, place);
  for (const place of ON_PLATFORM) {
    const { db } = await heard('closing', place);
    assert.ok(db < full + 2 && db > full - (place.includes('past') ? 5 : 1), `${place}: ${(db - full).toFixed(1)} dB against the full level on board`);
  }
  const [beside, past] = [(await heard('closing', 'platform far end')).db, (await heard('closing', 'platform 100 m past the train')).db];
  assert.ok(past < beside - 3, `${(past - beside).toFixed(1)} dB past the train's end`);
});

test('every line is heard in every outside view, about as loud as on board or lower, with its caption', async () => {
  for (const [line, state] of [['closing'], ['next', { speedMph: 46, doors: 'closed' }], ['platform']]) {
    const loudest = (await (line === 'platform' ? heard(line, 'platform middle') : heard('next', 'cab', { speedMph: 46, doors: 'closed' }))).db;
    for (const place of OUTSIDE.filter((one) => line !== 'platform' || atStation(one))) {
      const { db, caption } = await heard(line, place, state);
      assert.ok(db <= loudest + (line === 'closing' ? 2 : 0.1) && db > loudest - 8, `${line}, ${place}: ${(db - loudest).toFixed(1)} dB against its loudest`);
      assert.ok(caption, `${line}, ${place}: captioned`);
    }
  }
});

test('riding outside toward a station, its platform voice is not heard far off and comes up over the last 120 m', async () => {
  const near = (await heard('platform', 'outside')).db;
  const from = async (platformOffsetM) => {
    PLACES.riding = { view: 'outside', at: [FRONT_S - 50, 6, 20], platformOffsetM };
    const { db, caption } = await heard('platform', 'riding', { speedMph: 36, doors: 'closed' });
    delete PLACES.riding;
    return { under: near - db, caption };
  };
  const [none, far, half, close] = [await from(null), await from(300), await from(160), await from(30)];
  assert.ok(none.under > 60 && !none.caption, `500 m off, where "now approaching" is said: ${none.under.toFixed(1)} dB lower`);
  assert.ok(far.under > 20 && !far.caption, `300 m off: ${far.under.toFixed(1)} dB lower`);
  assert.ok(half.under > 22, `160 m off: ${half.under.toFixed(1)} dB lower`);
  assert.ok(close.under < 7 && close.caption, `30 m off: ${close.under.toFixed(1)} dB lower`);
});

test('the crowd dips 3 dB under "The doors are closing" on a platform and comes back, and not under other lines or on board', async () => {
  for (const place of ON_PLATFORM) {
    const { crowdDip, crowdAfter } = await heard('closing', place);
    assert.ok(Math.abs(crowdDip - 3) < 0.2, `${place}: ${crowdDip.toFixed(1)} dB`);
    assert.ok(Math.abs(crowdAfter) < 0.2, `${place}: back to ${crowdAfter.toFixed(1)} dB`);
  }
  for (const [line, place] of [['closing', 'cab'], ['closing', 'saloon'], ['next', 'platform middle'], ['platform', 'platform middle']]) {
    const { crowdDip } = await heard(line, place);
    assert.ok(Math.abs(crowdDip) < 0.2, `${line}, ${place}: ${crowdDip.toFixed(1)} dB`);
  }
});

test('an arrival time on the platform gives way under "The doors are closing" in every view, softly, and comes back', async () => {
  for (const place of Object.keys(PLACES).filter(atStation)) {
    const update = standAt(place);
    for (let t = 0; t < 8; t += FRAME_S) update();
    const earlier = new Set(context.sources);
    const unpacked = () => new Promise((resolve) => { setTimeout(resolve, 20); });
    update([{ type: 'platform_now_boarding', station: PLATFORM_STATION, closingInS: 1 }], () => NEXT_TRAIN);
    await unpacked();
    const lineOf = (seconds) => [...context.sources].find((one) => !earlier.has(one) && one.buffer.duration === seconds);
    const arrival = lineOf(ARRIVES_S);
    assert.ok(arrival, `the arrival time plays at ${place}`);
    const db = () => 20 * Math.log10(context.gainFrom(arrival));
    for (let t = 0; t < 1; t += FRAME_S) update();
    const full = db();
    update([{ type: LINES.closing.type, station: PLATFORM_STATION }]);
    await unpacked();
    const closing = lineOf(LINE_S);
    const levels = [];
    while (context.heardTime < arrival.until - 0.1) {
      update();
      levels.push({ at: context.heardTime, db: db() - full });
    }
    const over = (from, to) => levels.filter(({ at }) => at > from && at < to).map((one) => one.db);
    for (const one of over(closing.from + 0.25, closing.until)) assert.ok(Math.abs(one + ARRIVALS_DIP_DB) < 0.5, `${place}: ${one.toFixed(1)} dB under the closing line`);
    for (const one of over(closing.until + 0.3, Infinity)) assert.ok(Math.abs(one) < 0.5, `${place}: back to ${one.toFixed(1)} dB`);
    assert.ok(over(closing.until + 0.3, Infinity).length > 10, 'it was still being said');
    for (const edge of [closing.from, closing.until]) assert.ok(over(edge - 0.05, edge + 0.3).some((one) => one < -1 && one > 1 - ARRIVALS_DIP_DB), `${place}: a glide, no step`);
    for (let t = 0; t < 1; t += FRAME_S) update();
  }
});

test('the door chime falls off outside as "The doors are closing" does, and not with the door leaves', async () => {
  const chimeDb = (place) => {
    const update = standAt(place);
    for (let t = 0; t < 3; t += FRAME_S) update();
    update([{ type: 'door_chime', lateS: 0 }]);
    for (let t = 0; t < 1; t += FRAME_S) update();
    const source = [...context.sources].findLast(({ buffer }) => buffer.duration === CHIME_S);
    const db = 20 * Math.log10(context.gainFrom(source));
    for (let t = 0; t < CHIME_S; t += FRAME_S) update();
    return db;
  };
  const onBoard = chimeDb('cab');
  assert.ok(Math.abs(chimeDb('saloon') - onBoard) < 0.1);
  for (const place of ON_PLATFORM) {
    const lost = onBoard - chimeDb(place);
    assert.ok(lost > 1 && lost < 7.1, `${place}: ${lost.toFixed(1)} dB under the cab`);
  }
});

test('on the platform the old cars\' chime is 7 dB lower, so a platform call stays over it, and on board it is not', () => {
  const lower = (ear) => 20 * Math.log10(chimeLevel(ear, true) / chimeLevel(ear, false));
  assert.ok(Math.abs(lower({ inside: false, train: 1 }) + 7) < 0.01);
  assert.equal(lower({ inside: true, train: 1 }), 0);
});


test('the A-car announcement replaces the chime, while the C car keeps its chime', async (t) => {
  const fetchRecording = globalThis.fetch;
  t.after(() => {
    setTrain('fotf');
    globalThis.fetch = fetchRecording;
  });
  const shipped = JSON.parse(await readFile(new URL('../../assets/audio/manifest.json', import.meta.url), 'utf8'));
  const warning = shipped.clips.find((clip) => clip.role === 'legacy_a_closing_announcement');
  assert.ok(warning, 'the recording is listed in the actual manifest');
  const legacyMotor = shipped.clips.find((clip) => clip.role === 'door_close' && clip.train === 'legacy');
  assert.ok(legacyMotor, 'both Legacy variants use the shared door motor recording');
  const clips = [
    { role: 'door_chime', url: 'chime' },
    legacyMotor,
    warning,
  ];
  globalThis.fetch = (url, options) => String(url).endsWith('/manifest.json')
    ? Promise.resolve(Response.json({ clips }))
    : fetchRecording(url, options);
  for (const kind of ['legacy', 'legacy_c']) {
    setTrain(kind);
    const engine = await createAudio(await loadAudioManifest());
    await engine.start();
    const update = standAt('cab', {}, engine);
    const earlier = new Set(context.sources);
    const played = (duration) => [...context.sources].some((source) => !earlier.has(source) && source.buffer.duration === duration);
    update([{ type: 'train_doors_closing' }]);
    await new Promise((resolve) => setTimeout(resolve, 20));
    assert.equal(played(LINE_S), kind === 'legacy', kind);
    assert.equal(played(DOOR_S), false, 'door motors wait through the warning');
    update([{ type: 'door_chime' }, { type: 'doors_close', shutInS: 3.2 }]);
    assert.equal(played(CHIME_S), kind === 'legacy_c', kind);
    assert.ok(played(DOOR_S), 'door motors still play on both cars');
  }
});

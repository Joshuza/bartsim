// A train on the other track leaving the station the player hears: first the recording of its departure, then its own rush
// (src/audio/engine.js, opposite.js leftToStation). The real engine runs on a stand-in for Web Audio.
// Run with: npm test
import assert from 'node:assert/strict';
import test from 'node:test';
import { FakeContext, recording } from './fakeAudio.js';

const RATE = 8000;
const FRAME_S = 1 / 30;
const CLIPS = { passing: { seconds: 5 }, opposite_departure: { seconds: 18, motion_s: 5.6 }, opposite_arrival: { seconds: 29, motion_s: 28 },
  // the same of an old train
  old_departure: { role: 'opposite_departure', train: 'legacy', seconds: 21, motion_s: 0.3 }, old_arrival: { role: 'opposite_arrival', train: 'legacy', seconds: 23, motion_s: 22 },
  rolling: { seconds: 7, space: 'open', speed_mph: 25 } }; // wheels, the player's and the other track's
const LEVELS = { speedMph: 0, frictionBrake: 0, squeal: 0, tube: false, space: 'open', heardSpace: 'open', platformOffsetM: 0, platformSide: 'left', platformStation: 'P', otherTrack: { shared: true, side: 'left' } };
// The listener stands beside the train, which is at full level until it has gone.
const EAR = { inside: false, train: 1, trainHz: 18000, cab: 1, platform: 1, sealed: false, s: 0, movingMps: 0, distance: () => 0, side: () => 0, toTrain: () => ({ level: 1, side: 0, closingMps: 0 }) };

/** The stand-in with what the whole engine needs besides. A file of n bytes decodes to a recording of n seconds. */
class EngineContext extends FakeContext {
  sampleRate = RATE;
  async resume() {}
  async decodeAudioData(bytes) {
    return recording(bytes.byteLength, RATE);
  }
  createBuffer(channels, length) {
    const data = Array.from({ length: channels }, () => new Float32Array(length));
    return { length, duration: length / RATE, getChannelData: (i) => data[i] };
  }
  createConvolver() {
    return Object.assign(this.createGain(), { connect: (next) => next }); // reverb is left out of what is heard
  }
  createWaveShaper() { return this.createDynamicsCompressor(); }
  createDynamicsCompressor() {
    return Object.assign(this.createGain(), Object.fromEntries(['threshold', 'knee', 'ratio', 'attack', 'release'].map((name) => [name, {}])));
  }
}

const context = new EngineContext();
const urlOf = (url) => String(url).split('/').at(-1);
const before = { window: globalThis.window, document: globalThis.document, AudioContext: globalThis.AudioContext, fetch: globalThis.fetch };
Object.assign(globalThis, {
  window: { addEventListener() {}, removeEventListener() {}, location: { origin: 'http://sim', pathname: '/' } },
  document: { referrer: '' },
  AudioContext: function AudioContext() { return context; },
  fetch: async (url) => new Response(new ArrayBuffer(CLIPS[urlOf(url)].seconds)),
});
test.after(() => Object.assign(globalThis, before));
const { createAudio } = await import('../src/audio/engine.js');
const audio = await createAudio({ clips: Object.entries(CLIPS).map(([id, { role = id, train, motion_s, space, speed_mph }]) => ({ role, train, url: id, motion_s, space, speed_mph })) });
await audio.start();
await audio.loadLater();

const levelOf = (role) => [...context.sources].filter(({ buffer }) => buffer.duration === CLIPS[role].seconds).reduce((sum, source) => sum + context.gainFrom(source), 0);

/** What the engine plays of one train, frame by frame: the levels of its rush and of its departure. `trainAt` gives the train at t. */
function hear(id, trainAt, seconds) {
  const rows = [];
  const frame = (nearby) => {
    context.advance(FRAME_S);
    audio.update({ levels: LEVELS, events: [] }, EAR, nearby);
  };
  for (let at = 0; at < seconds; at += FRAME_S) {
    frame([{ id, lengthM: 214, ...trainAt(at) }]);
    rows.push({ at, rush: levelOf('passing'), departure: levelOf('opposite_departure'), old: levelOf('old_departure') });
  }
  for (let at = 0; at < 20; at += FRAME_S) frame([]); // it is gone, and its sounds die away before the next one
  return rows;
}

const LEAVES_S = 2;
const leaving = (at) => {
  const ran = Math.max(at - LEAVES_S, 0);
  if (!ran) return { standing: true, stationName: 'P', stoodS: 10, standLeftS: 60, speedMps: 0, nextStop: null, lastStop: null };
  return { standing: false, stationName: null, speedMps: Math.min(ran, 15), nextStop: { name: 'Q', toStopM: 900, inS: 60 }, lastStop: { name: 'P', sinceStopM: ran ** 2 / 2 } };
};

test('a train pulling out is heard by its departure recording, and its rush takes over as that ends', () => {
  const rows = hear('A', leaving, 30);
  const playing = rows.filter(({ departure }) => departure > 0);
  assert.ok(playing[0].at - LEAVES_S < 4 * FRAME_S, 'the recording starts with the train, rising from nothing');
  const full = Math.max(...rows.map(({ rush }) => rush));
  assert.ok(full > 0, 'the rush is heard in the end');
  const endS = playing.at(-1).at;
  for (const { at, rush } of rows) if (at < endS - 1.1) assert.ok(rush < 0.01 * full, `the rush at ${at.toFixed(1)} s, beside the recording`);
  assert.ok(rows.find(({ at }) => at > endS + 1).rush > 0.7 * full, 'a second after the recording the rush is there, at 13 of the 15 m/s of its full level');
  for (let i = 1; i < rows.length; i++) assert.ok(Math.abs(rows[i].rush - rows[i - 1].rush) < 0.12 * full, `no jump at ${rows[i].at.toFixed(2)} s`);
});

test('a train that had left before the player came has no recording, and rushes by at once', () => {
  const rows = hear('B', (at) => leaving(at + LEAVES_S + 15), 5);
  assert.equal(Math.max(...rows.map(({ departure }) => departure)), 0);
  const full = Math.max(...rows.map(({ rush }) => rush));
  assert.ok(full > 0, 'heard');
  assert.ok(rows.find(({ at }) => at > 0.6).rush > 0.9 * full, 'at full level from the start');
});

test('an old train on the other track is heard as an old one, coming in and leaving, and stops as its recording does', () => {
  const left = hear('E', (at) => ({ kind: 'legacy', ...leaving(at) }), 6);
  assert.equal(Math.max(...left.map(({ departure }) => departure)), 0, 'not the departure of a new train');
  assert.ok(Math.max(...left.map(({ old }) => old)) > 0, 'its own is heard');
  const coming = (at) => ({ kind: 'legacy', standing: false, stationName: null, speedMps: 12, nextStop: { name: 'P', toStopM: 400 - 12 * at, inS: 27 - at }, lastStop: null });
  let startsAt = null;
  for (let at = 0; at < 12; at += FRAME_S) {
    context.advance(FRAME_S);
    audio.update({ levels: LEVELS, events: [] }, EAR, [{ id: 'F', lengthM: 214, ...coming(at) }]);
    assert.equal(levelOf('opposite_arrival'), 0, 'not the arrival of a new train');
    if (startsAt === null && levelOf('old_arrival') > 0) startsAt = at;
  }
  assert.ok(Math.abs(startsAt - (27 - CLIPS.old_arrival.motion_s)) < 0.2, `it starts ${startsAt?.toFixed(1)} s on, 22 s before the stop`);
  for (let at = 0; at < 40; at += FRAME_S) {
    context.advance(FRAME_S);
    audio.update({ levels: LEVELS, events: [] }, EAR, []);
  }
});

// The recording of a train coming in is that train as heard from a platform, its approach and all. Played at full
// level from its start it stood flat at full while the train was still far up the track, and came in from nothing at once.
// So it follows the train's distance as drawn, and rises from silence over its first seconds.
/** The arrival of a train coming in, frame by frame, heard by `ear` with the train at `level`, over `seconds`. */
function arrival(id, ear, level, seconds = 6) {
  const coming = (at) => ({ standing: false, stationName: null, speedMps: 12, nextStop: { name: 'P', toStopM: 400 - 12 * at, inS: 27 - at }, lastStop: null });
  const heard = { ...ear, toTrain: () => ({ level, side: 0, closingMps: 0 }) };
  for (let at = 0; at < 5; at += FRAME_S) {
    context.advance(FRAME_S);
    audio.update({ levels: LEVELS, events: [] }, heard, []); // the listener settles before the train comes
  }
  const rows = [];
  for (let at = 0; at < seconds; at += FRAME_S) {
    context.advance(FRAME_S);
    audio.update({ levels: LEVELS, events: [] }, heard, [{ id, lengthM: 214, ...coming(at) }]);
    rows.push({ at, arrival: levelOf('opposite_arrival') });
  }
  for (let at = 0; at < 40; at += FRAME_S) {
    context.advance(FRAME_S);
    audio.update({ levels: LEVELS, events: [] }, heard, []);
  }
  return rows;
}
const loudest = (rows) => Math.max(...rows.map((row) => row.arrival));

test('a train coming in is heard by its arrival recording as loud as it is near', () => {
  const beside = loudest(arrival('C', EAR, 1));
  assert.ok(beside > 0, 'heard');
  const far = loudest(arrival('D', EAR, 0.03));
  assert.ok(far > 0.015 * beside && far < 0.06 * beside, `30 dB off by its distance, heard ${(20 * Math.log10(far / beside)).toFixed(1)} dB`);
});

test('an arrival recording rises from nothing over its first seconds, with no jump', () => {
  const rows = arrival('G', EAR, 1);
  const full = loudest(rows);
  assert.ok(rows.find(({ arrival }) => arrival > 0).arrival < 0.05 * full, 'it begins near silence');
  assert.ok(rows.find(({ arrival }) => arrival > 0.9 * full).at > 2, 'and takes more than 2 s to come in');
  for (let i = 1; i < rows.length; i++) assert.ok(rows[i].arrival - rows[i - 1].arrival < 0.03 * full, `no jump at ${rows[i].at.toFixed(2)} s`);
});

// In the cab with its doors shut the other train stayed as loud as outside, over our own train's sound.
const SHUT_CAB = { ...EAR, inside: true, sealed: true, platform: 0.3 };

test('in a car with its doors shut a train coming in is far under what the platform hears', () => {
  const outside = loudest(arrival('H', EAR, 1));
  const shut = loudest(arrival('I', SHUT_CAB, 1));
  assert.ok(shut < 0.2 * outside, `${(20 * Math.log10(shut / outside)).toFixed(1)} dB`);
});

test('in a car with its doors shut a train going by on the other track is far under what is heard outside', () => {
  const going = { standing: false, stationName: null, speedMps: 15, nextStop: { name: 'Q', toStopM: 900, inS: 60 }, lastStop: { name: 'Z', sinceStopM: 900 } };
  const rush = (id, ear) => {
    for (let at = 0; at < 5; at += FRAME_S) {
      context.advance(FRAME_S);
      audio.update({ levels: LEVELS, events: [] }, ear, []);
    }
    let most = 0;
    for (let at = 0; at < 3; at += FRAME_S) {
      context.advance(FRAME_S);
      audio.update({ levels: LEVELS, events: [] }, ear, [{ id, lengthM: 214, ...going }]);
      most = Math.max(most, levelOf('passing'));
    }
    for (let at = 0; at < 20; at += FRAME_S) {
      context.advance(FRAME_S);
      audio.update({ levels: LEVELS, events: [] }, ear, []);
    }
    return most;
  };
  const outside = rush('J', EAR);
  assert.ok(outside > 0, 'heard');
  const shut = rush('K', SHUT_CAB);
  assert.ok(shut < 0.25 * outside, `${(20 * Math.log10(shut / outside)).toFixed(1)} dB`);
});

// A recording can end before its train stops: the Powell arrival is cut 1 s before its stop, and a train may come in late.
// Its wheels came back for that last bit, louder than it had been, and stopped at once.
test('a train still coming in after its arrival recording has ended is not heard by its wheels again', () => {
  const STOP_S = 34; // 3 s later than the recording was timed to: it starts 2 s on, with its stop 28 s ahead
  const late = (at) => (at < STOP_S
    ? { standing: false, stationName: null, speedMps: 12, nextStop: { name: 'P', toStopM: 12 * (STOP_S - at), inS: 30 - at }, lastStop: null }
    : { standing: true, stationName: 'P', stoodS: at - STOP_S, standLeftS: 30, speedMps: 0, nextStop: null, lastStop: null });
  const rows = [];
  for (let at = 0; at < STOP_S + 1; at += FRAME_S) {
    context.advance(FRAME_S);
    audio.update({ levels: LEVELS, events: [] }, EAR, [{ id: 'L', lengthM: 214, ...late(at) }]);
    rows.push({ at, wheels: levelOf('rolling'), arrival: levelOf('opposite_arrival') });
  }
  for (let at = 0; at < 40; at += FRAME_S) {
    context.advance(FRAME_S);
    audio.update({ levels: LEVELS, events: [] }, EAR, []);
  }
  const before = Math.max(...rows.filter(({ at, arrival }) => at < 2 && !arrival).map(({ wheels }) => wheels));
  assert.ok(before > 0, 'its wheels are heard before its recording');
  const endS = rows.filter(({ arrival }) => arrival > 0).at(-1).at;
  assert.ok(endS < STOP_S - 2, `the recording ends ${(STOP_S - endS).toFixed(1)} s before the stop`);
  for (const { at, wheels } of rows) if (at > endS && at < STOP_S) assert.ok(wheels < 0.05 * before, `its wheels at ${at.toFixed(1)} s: ${(wheels / before).toFixed(2)} of before`);
});

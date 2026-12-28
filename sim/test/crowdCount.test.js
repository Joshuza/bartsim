// The platform crowd is as loud as the people on the platform make it: the rider sim's count at that station and
// hour (peoplePlacement.js crowdAt), 3 dB for each doubling, none on an empty platform. Its level at a count is set
// against an arriving train, from two weekday evening-commute videos on the Montgomery Street platform
// The real src/audio/engine.js runs on a stand-in for Web Audio.
// Run with: npm test
import assert from 'node:assert/strict';
import test from 'node:test';
import { AUDIO } from '../src/config.js';
import { crowdAt } from '../src/peoplePlacement.js';
import { FakeContext, recording } from './fakeAudio.js';

const RATE = 8000;
const FRAME_S = 1 / 30;
const CROWD_S = 7;
const PLATFORM = { speedMph: 0, frictionBrake: 0, squeal: 0, tube: false, space: 'station', heardSpace: 'station', platformOffsetM: 0, platformSide: 'left', platformStation: 'P', platformOutdoors: false, otherTrack: { shared: true, side: 'left' } };
const EAR = { inside: true, sealed: false, train: 1, trainHz: 18000, cab: 1, platform: 1, s: 0, movingMps: 0, distance: () => 0, side: () => 0, toTrain: () => ({ level: 1, side: 0, closingMps: 0 }) };

// The crowd between trains under the loudest 5 s of a train coming in, for each person waiting: YkEnRkRbovQ (17 May 2011,
// -8.9 dB) and CeMznqlDInQ (4 June 2012, -12.2 dB), with the rider sim's count then (141 at 17:00, 112 at 17:30) scaled by
// Montgomery Street's weekday exits in FY11 and FY12 against FY25 (BART, FY_Avg_Wkdy_Exits_by_Station.xlsx: 33,711,
// 36,517, 14,360), so 331 and 285 people.
const REAL_CROWD_PER_PERSON_DB = -35.4;
const CROWD_LOOPS_DB = 0.7; // both loops at the bus through the high-pass, over one clip's level (gamecrowd.py)
const ARRIVAL_LOUDEST_DB = 2.4; // the arrival recording's loudest 5 s over its level (1850/gameclip.py)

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
    return Object.assign(this.createGain(), { connect: (next) => next });
  }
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
  fetch: async () => new Response(new ArrayBuffer(CROWD_S)),
});
test.after(() => Object.assign(globalThis, before));
const { createAudio } = await import('../src/audio/engine.js');
const { platformWaiting } = await import('../src/audio/sound.js');
const audio = await createAudio({ clips: [{ role: 'crowd', url: 'crowd', loop: true }] });
await audio.start();

const crowd = () => [...context.sources].filter(({ buffer }) => buffer.duration === CROWD_S).reduce((sum, source) => sum + context.gainFrom(source), 0);
function stand(platformWaiting, forS = 3, ear = EAR) {
  for (let at = 0; at < forS; at += FRAME_S) {
    context.advance(FRAME_S);
    audio.update({ levels: { ...PLATFORM, platformWaiting }, events: [] }, ear, []);
  }
  return crowd();
}
const db = (gain) => 20 * Math.log10(gain);

test('the crowd grows 3 dB for each doubling of the people waiting, and an empty platform has none', () => {
  const hundred = stand(100);
  const quarter = stand(25);
  assert.ok(Math.abs(db(hundred) - db(quarter) - 10 * Math.log10(4)) < 0.1, `${(db(hundred) - db(quarter)).toFixed(2)} dB between 100 and 25 people`);
  assert.ok(stand(0) < hundred * 0.001, 'nobody waiting: no crowd');
  assert.ok(Math.abs(db(stand(null)) - db(stand(AUDIO.crowdUnknownCount))) < 0.1, 'a station without a count: as many as crowdUnknownCount');
});

test("the crowd stands under an arriving train as it does on Montgomery Street's platform, person for person", () => {
  const perPerson = AUDIO.mixDb.crowd + CROWD_LOOPS_DB - (AUDIO.mixDb.opposite_arrival + ARRIVAL_LOUDEST_DB) - 10 * Math.log10(AUDIO.crowdRefCount);
  assert.ok(Math.abs(perPerson - REAL_CROWD_PER_PERSON_DB) < 1.5, `${perPerson.toFixed(1)} dB a person`);
});

test("the people waiting are the rider sim's, at the station and the time of day", () => {
  const hourly = (n) => Array.from({ length: 24 }, (_, h) => n * h);
  const ridership = { stations: { P: { toward_east_bay: hourly(60), southbound: hourly(30), trains_per_hour: Array(24).fill(12) } } };
  const { near, far } = crowdAt(ridership.stations.P, 17.5);
  assert.equal(platformWaiting(ridership, 'P', 17.5 * 3600), near + far);
  assert.equal(platformWaiting(ridership, 'P', (24 + 17.5) * 3600), near + far, 'past midnight the hours go round');
  assert.equal(platformWaiting(ridership, 'Q', 17.5 * 3600), null, 'a station without ridership');
  assert.equal(platformWaiting(null, 'P', 17.5 * 3600), null, 'before the ridership is in');
  assert.equal(platformWaiting(ridership, 'P', null), null, 'no time of day');
});

// Heard from inside a car, the crowd is spread along the platform outside and comes in through the open doors only.
// Fitted to the rides with the doors open: with the crowd muted the doors add 0 to 2 dB,
// within BHF's quiet dwells at 19th Street and 12th Street (0 ±2 dB); with the crowd in, crowdInCarDb brings a weekday
// rush at Montgomery Street (141 waiting at 17:00) to about 3 dB over the doors shut.
test('inside a car the crowd is crowdInCarDb under the crowd on the platform', () => {
  const onPlatform = stand(100, 3, { ...EAR, inside: false });
  const inCar = stand(100);
  assert.ok(AUDIO.crowdInCarDb < -7 && AUDIO.crowdInCarDb > -14, `crowdInCarDb ${AUDIO.crowdInCarDb}`);
  assert.ok(Math.abs(db(inCar) - db(onPlatform) - AUDIO.crowdInCarDb) < 0.1, `${(db(inCar) - db(onPlatform)).toFixed(2)} dB in the car`);
});

// Sounds cut short or played at another pitch end without a click.
// A line cut short by "The doors are closing" used to keep its own ending (full gain 10 ms before it was due to end),
// and one waiting to start still rose at its start and was then stopped dead 1.25 s after the cut, at full level: on
// the real recordings that cut lands about 4 dB over the voice's own level.
// A squeal burst played faster than recorded ran out before its fade began.
// Run with: npm test
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createSpeech } from '../src/audio/speech.js';
import { playOnce } from '../src/audio/layers.js';

const service = { cars: 8, line: 'Red', destination: 'Richmond', direction: 'north' };
const BOARDING = 'Now boarding at Embarcadero. This is a Red Line train to Richmond.';
const CLOSING = 'The doors are closing. Please stand clear of the doors.';
const SECONDS = { [BOARDING]: 8, [CLOSING]: 3 };
const station = { name: 'Embarcadero' };

/** An AudioParam that keeps its events, and what is left of them after a cancel. */
function param() {
  const p = { value: 1, events: [] };
  for (const kind of ['setTargetAtTime', 'setValueAtTime', 'linearRampToValueAtTime']) {
    p[kind] = (value, time) => p.events.push({ kind, value, time });
  }
  p.cancelScheduledValues = (time) => {
    p.events = p.events.filter((event) => event.time < time);
  };
  return p;
}

function fakeAudio() {
  const lines = [];
  const context = {
    currentTime: 100,
    decodeAudioData: async (bytes) => {
      const text = new TextDecoder().decode(bytes);
      return { text, duration: SECONDS[text], getChannelData: () => new Float32Array(8).fill(0.1) };
    },
    createGain: () => ({ gain: param(), connect: (to) => to }),
    createBufferSource() {
      const source = { playbackRate: param(), connect: (to) => (source.to = to), start(when) { source.when = when; }, stop(when) { source.stoppedAt = when; } };
      lines.push(source);
      return source;
    },
  };
  return { context, lines };
}

async function speaker() {
  const { context, lines } = fakeAudio();
  const clips = [['train', BOARDING], ['train', CLOSING]].map(([voice, words]) => ({ role: 'announcement', voice, words, url: words }));
  const speech = createSpeech(context, {
    clips,
    service,
    buses: { cab: {}, platform: {} },
    duck: { gain: { setTargetAtTime() {}, cancelScheduledValues() {} } },
    stations: [station],
    fetchBytes: async (clip) => new TextEncoder().encode(clip.url).buffer,
  });
  await speech.load();
  return { speech, context, lines };
}

test('a line cut short by the closing doors fades and does not come back at its old end', async () => {
  const { speech, context, lines } = await speaker();
  await speech.say('train_now_boarding', station);
  context.currentTime += 7.5; // half a second before its end
  await speech.say('train_doors_closing');
  const cut = lines[0].to.gain;
  const loudAgain = cut.events.filter((event) => event.time >= context.currentTime && event.value > 0.01);
  assert.deepEqual(loudAgain, [], 'nothing after the cut brings the voice back');
});

test('a line still waiting to start when the doors close is never heard', async () => {
  const { speech, context, lines } = await speaker();
  speech.say('train_now_boarding', station);
  await speech.say('train_now_boarding', station); // queued after the first, 0.6 s after its end
  context.currentTime += 8.2; // the first has ended, the second starts at 108.65
  await speech.say('train_doors_closing');
  const waiting = lines[1];
  assert.ok(waiting.when > context.currentTime, 'it had not begun');
  assert.ok(waiting.stoppedAt <= waiting.when, `stopped at ${waiting.stoppedAt}, due to start at ${waiting.when}`);
});

test('a one-off sound played faster than recorded fades before it runs out', () => {
  const gains = [];
  const context = {
    currentTime: 10,
    createGain: () => {
      const gain = { gain: param(), connect: (to) => to };
      gains.push(gain);
      return gain;
    },
    createBufferSource: () => ({ playbackRate: param(), connect: (to) => to, start() {} }),
  };
  const source = playOnce(context, { duration: 1 }, {}, { rate: 1.04 });
  assert.equal(source.playbackRate.value, 1.04);
  const silentAt = Math.max(...gains[0].gain.events.filter((event) => event.value === 0).map((event) => event.time));
  assert.ok(Math.abs(silentAt - (10 + 1 / 1.04)) < 1e-9, `silent at ${silentAt}, runs out at ${10 + 1 / 1.04}`);
});

test('the speech says when its last line ends, so the results can let it finish', async () => {
  const { speech, context } = await speaker();
  assert.equal(await speech.endsAt(), context.currentTime, 'nothing said: now');
  speech.say('train_now_boarding', station);
  const end = await speech.endsAt();
  assert.ok(Math.abs(end - (context.currentTime + 0.05 + SECONDS[BOARDING])) < 1e-9, `ends at ${end}`);
});

test('"The doors are closing" is not held up by a platform line still downloading', async (t) => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  const { context, lines } = fakeAudio();
  const PLATFORM = 'Eight-car, Red-Line Richmond train now boarding, platform-2.';
  SECONDS[PLATFORM] = 4;
  const clips = [['train', BOARDING], ['train', CLOSING], ['gracie', PLATFORM], ['george', PLATFORM]].map(([voice, words]) => ({ role: 'announcement', voice, words, url: words }));
  const speech = createSpeech(context, {
    clips, service, buses: { cab: {}, platform: {} },
    duck: { gain: { setTargetAtTime() {}, cancelScheduledValues() {} } },
    stations: [station],
    fetchBytes: (clip) => (clip.words === PLATFORM ? new Promise(() => {}) : Promise.resolve(new TextEncoder().encode(clip.url).buffer)),
  });
  speech.say('platform_now_boarding', station); // its file never comes
  await speech.say('train_doors_closing');
  assert.deepEqual(lines.map((line) => line.buffer.text), [CLOSING], 'said at once, not 3 s later');
});

test('a cab line still on its way when the doors start to close is not said after them', async () => {
  let arrive;
  const { context, lines } = fakeAudio();
  const clips = [['train', BOARDING], ['train', CLOSING]].map(([voice, words]) => ({ role: 'announcement', voice, words, url: words }));
  const speech = createSpeech(context, {
    clips, service, buses: { cab: {}, platform: {} },
    duck: { gain: { setTargetAtTime() {}, cancelScheduledValues() {} } },
    stations: [station],
    fetchBytes: (clip) => {
      const bytes = new TextEncoder().encode(clip.url).buffer;
      return clip.words === BOARDING ? new Promise((resolve) => (arrive = () => resolve(bytes))) : Promise.resolve(bytes);
    },
  });
  const boarding = speech.say('train_now_boarding', station);
  await speech.say('train_doors_closing');
  arrive();
  await boarding;
  assert.deepEqual(lines.map((line) => line.buffer.text), [CLOSING]);
});

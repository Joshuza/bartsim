// The announcements as they are spoken (src/audio/speech.js): one line at a time from each
// speaker, in the order asked for, each recording unpacked only when its line is said.
// Run with: npm test   (node --test)
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createSpeech } from '../src/audio/speech.js';

const service = { cars: 8, line: 'Red', destination: 'Richmond', direction: 'north' };
const PLATFORM = 'Eight-car, Red-Line Richmond train now boarding, platform-2.';
const BOARDING = 'Now boarding at Embarcadero. This is a Red Line train to Richmond.';
const CLOSING = 'The doors are closing. Please stand clear of the doors.';
const SECONDS = { [PLATFORM]: 4, [BOARDING]: 8, [CLOSING]: 3 };
const station = { name: 'Embarcadero' };

/** A stand-in for the browser's audio: it records what starts when, and what is unpacked. */
function fakeAudio() {
  const log = { started: [], stopped: [], decoded: [], ramps: [] };
  const param = () => ({ value: 1, setTargetAtTime: (...args) => log.ramps.push(args), setValueAtTime() {}, linearRampToValueAtTime() {}, cancelScheduledValues() {} });
  const context = {
    currentTime: 100,
    decodeAudioData: async (bytes) => {
      const text = new TextDecoder().decode(bytes);
      log.decoded.push(text);
      return { text, duration: SECONDS[text], getChannelData: () => new Float32Array(8).fill(0.1) };
    },
    createGain: () => ({ gain: param(), connect: (to) => to }),
    createBufferSource: () => ({
      connect: (to) => to,
      start(when) {
        log.started.push({ text: this.buffer.text, when });
      },
      stop(when) {
        log.stopped.push({ text: this.buffer.text, when });
      },
    }),
  };
  return { context, log };
}

async function speaker({ stations = [station], announcer = true, fetchBytes = async (clip) => new TextEncoder().encode(clip.url).buffer } = {}) {
  const { context, log } = fakeAudio();
  log.fetched = [];
  const clips = [['train', BOARDING], ['train', CLOSING], ['gracie', PLATFORM], ['george', PLATFORM]].filter(([voice]) => announcer || voice !== 'train').map(([voice, words]) => ({ role: 'announcement', voice, words, url: words }));
  const speech = createSpeech(context, {
    clips,
    service,
    buses: { cab: {}, platform: {} },
    duck: { gain: { setTargetAtTime() {}, cancelScheduledValues() {} } },
    stations,
    fetchBytes: (clip) => {
      log.fetched.push(clip.words);
      return fetchBytes(clip);
    },
  });
  await speech.load();
  return { speech, context, log };
}

test('a recording is unpacked when its line is said, not when it is fetched', async () => {
  const { speech, log } = await speaker();
  assert.deepEqual(log.decoded, []);
  await speech.say('train_now_boarding', station);
  assert.deepEqual(log.decoded, [BOARDING]);
  await speech.say('train_now_boarding', station);
  assert.equal(log.decoded.length, 2, 'and again for a second time: the file it came from is still whole');
});

test('the platform waits for the train to finish, though both are asked for at once', async () => {
  const { speech, log } = await speaker();
  speech.say('train_now_boarding', station, { delayS: 1 });
  await speech.say('platform_now_boarding', station, { afterCab: true });
  const [train, platform] = log.started;
  assert.equal(train.text, BOARDING);
  assert.equal(platform.text, PLATFORM);
  assert.equal(train.when, 101, 'a second after it was asked for');
  assert.ok(platform.when > train.when + SECONDS[BOARDING], `at ${platform.when}, the train from ${train.when}`);
});

test('"The doors are closing" cuts the line before it short, as the doors do not wait', async () => {
  const { speech, context, log } = await speaker();
  await speech.say('train_now_boarding', station);
  context.currentTime += 2;
  await speech.say('train_doors_closing');
  assert.deepEqual(log.stopped.map((line) => line.text), [BOARDING]);
  assert.ok(log.started[1].when < context.currentTime + 0.5, `at ${log.started[1].when}, asked for at ${context.currentTime}`);
});

test('a line with no recording is noted, and the next one is still said', async () => {
  const { speech, log } = await speaker();
  await speech.say('train_arriving', station);
  assert.deepEqual([...speech.missing], ['train: "Arriving at Embarcadero."']);
  await speech.say('train_now_boarding', station);
  assert.equal(log.started.length, 1);
});

test('only the lines of the stations just ahead are fetched, the rest as the train gets there', async () => {
  const far = { name: 'Ashby' };
  const { speech, log } = await speaker({ stations: [{ name: 'Daly City' }, { name: 'Balboa Park' }, { name: 'Glen Park' }, station, far] });
  assert.ok(log.fetched.includes(CLOSING) && !log.fetched.includes(BOARDING), 'Embarcadero is the fourth stop');
  await speech.say('train_next_station', { name: 'Glen Park' });
  assert.ok(log.fetched.includes(BOARDING), 'on the way to the stop before it');
  assert.equal(new Set(log.fetched).size, log.fetched.length, 'nothing twice');
});

test('a line nobody saw coming is fetched when it is asked for', async () => {
  const { speech, log } = await speaker({ stations: [] });
  assert.deepEqual(log.fetched, [CLOSING]);
  await speech.say('train_now_boarding', station);
  assert.equal(log.started[0].text, BOARDING);
});

test('a failed download is tried again the next time the line is needed', async () => {
  let tries = 0;
  const quiet = console.error;
  console.error = () => {};
  const { speech, log } = await speaker({ stations: [], fetchBytes: async (clip) => {
    if (clip.words === BOARDING && ++tries === 1) throw new Error('offline');
    return new TextEncoder().encode(clip.url).buffer;
  } });
  await speech.say('train_now_boarding', station);
  console.error = quiet;
  assert.equal(log.started.length, 0);
  await speech.say('train_now_boarding', station);
  assert.equal(log.started.length, 1);
});

// The lines are worked out one after another, so one recording that never
// arrived would keep every later line waiting, and when it did arrive they would all be said at the wrong stations.
test('a recording that has not arrived 3 s after its moment is not said, and does not hold up the next line', async (t) => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  let arrive;
  const { speech, log } = await speaker({ stations: [], fetchBytes: (clip) => {
    const bytes = new TextEncoder().encode(clip.url).buffer;
    return clip.words === BOARDING ? new Promise((resolve) => (arrive = () => resolve(bytes))) : Promise.resolve(bytes);
  } });
  const late = speech.say('train_now_boarding', station);
  const next = speech.say('train_doors_closing');
  await new Promise(setImmediate);
  assert.deepEqual(log.started.map((line) => line.text), [CLOSING], '"The doors are closing" does not wait for it');
  t.mock.timers.tick(3000);
  await Promise.all([late, next]);
  arrive();
  await new Promise(setImmediate);
  assert.deepEqual(log.started.map((line) => line.text), [CLOSING]);
  assert.deepEqual([...speech.missing], [], 'it has a recording');
});

// A player who shut the doors quickly used to hear "train now boarding" from the
// platform at every stop as the doors were shutting, since that line waits for the train's own.
test('a platform line about this train that has not begun when the doors start to close is dropped', async () => {
  const { speech, context, log } = await speaker();
  speech.say('train_now_boarding', station);
  await speech.say('platform_now_boarding', station, { afterCab: true });
  context.currentTime += 3;
  await speech.say('train_doors_closing');
  assert.ok(log.stopped.some((line) => line.text === PLATFORM && line.when <= context.currentTime));
  await speech.say('platform_now_boarding', station);
  assert.ok(log.started.at(-1).when < context.currentTime + 0.5, 'and the platform is free for its next line');
});

test('a platform line ends before "The doors are closing" is due: over the end of the cab\'s line if it must, else not at all', async () => {
  // The cab's 8 s line ends at 108.05; the platform's 4 s line would follow at 108.65 and end at 112.65.
  const platformStarts = (log) => log.started.filter((line) => line.text === PLATFORM).map((line) => +line.when.toFixed(2));
  const long = await speaker();
  long.speech.say('train_now_boarding', station);
  await long.speech.say('platform_now_boarding', station, { afterCab: true, endWithinS: 13 });
  assert.deepEqual(platformStarts(long.log), [108.65], 'with time, it waits for the cab');

  const short = await speaker();
  short.speech.say('train_now_boarding', station);
  await short.speech.say('platform_now_boarding', station, { afterCab: true, endWithinS: 10 });
  await short.speech.say('platform_now_boarding', station, { afterCab: true, endWithinS: 10 }); // a second line, as an arrival time
  assert.deepEqual(platformStarts(short.log), [106], 'on a short stop it starts early enough to end at 110, and the next does not fit');

  const none = await speaker();
  await none.speech.say('platform_now_boarding', station, { afterCab: true, endWithinS: 3 });
  assert.deepEqual(platformStarts(none.log), [], 'nor does one longer than the time left');
});

test('a platform line already being said when the doors start to close is finished', async () => {
  const { speech, context, log } = await speaker();
  await speech.say('platform_now_boarding', station, { afterCab: true });
  context.currentTime += 1;
  await speech.say('train_doors_closing');
  assert.deepEqual(log.stopped, []);
});

test('a recording that came in broken is fetched again the next time its line is said', async () => {
  const { speech, context, log } = await speaker();
  const { decodeAudioData } = context;
  const { error } = console;
  console.error = () => {};
  context.decodeAudioData = () => Promise.reject(new Error('not a recording'));
  await speech.say('train_now_boarding', station);
  console.error = error;
  context.decodeAudioData = decodeAudioData;
  const before = log.fetched.filter((words) => words === BOARDING).length;
  await speech.say('train_now_boarding', station);
  assert.equal(log.fetched.filter((words) => words === BOARDING).length, before + 1);
  assert.equal(log.started.length, 1);
});

test('the caption is the line being said, from its first word to its end', async () => {
  const { speech, context, log } = await speaker();
  assert.equal(speech.captionNow(), '');
  await speech.say('train_now_boarding', station);
  await speech.say('platform_now_boarding', station, { afterCab: true });
  const [cab, platform] = log.started.map(({ when }) => when);
  assert.equal(speech.captionNow(), '', 'not before it is heard');
  context.currentTime = cab + 0.1;
  assert.equal(speech.captionNow(), BOARDING);
  context.currentTime = platform + 0.1;
  assert.equal(speech.captionNow(), 'Eight-car, Red Line Richmond train now boarding, platform 2.');
  assert.equal(speech.captionNow({ platformHeard: false }), '', 'nothing for a platform out of earshot');
  context.currentTime = platform + SECONDS[PLATFORM];
  assert.equal(speech.captionNow(), '');
});

test('a line cut short for the closing doors gives its caption up to theirs', async () => {
  const { speech, context } = await speaker();
  await speech.say('train_now_boarding', station);
  context.currentTime += 1;
  assert.equal(speech.captionNow(), BOARDING);
  await speech.say('train_doors_closing');
  context.currentTime += 0.5;
  assert.equal(speech.captionNow(), CLOSING);
});

test('on a train where nobody says "The doors are closing", the platform has until the doors shut to end its line', async () => {
  const saidWith = async (options, endWithinS) => {
    const { speech, log } = await speaker(options);
    await speech.say('platform_now_boarding', station, { afterCab: true, endWithinS });
    return log.started.map(({ text }) => text);
  };
  assert.deepEqual(await saidWith({}, 3), [], 'the new train: a line of 4 s would run into the closing line');
  assert.deepEqual(await saidWith({ announcer: false }, 3), [PLATFORM], 'the legacy train: the doors shut 4.4 s after that');
  assert.deepEqual(await saidWith({ announcer: false }, -1), [], 'but not past the doors shutting');
  const { speech, log } = await speaker({ announcer: false });
  await speech.say('opposite_now_boarding', station, { train: service, endWithinS: 3 });
  assert.deepEqual(log.started, [], 'a train on the other track still has to end by its own doors');
});

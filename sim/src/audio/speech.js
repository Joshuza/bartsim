// The announcements as they are spoken. announcements.js decides the words; this finds the
// recording and says it at the right moment.
//
// The cab's announcer and the platform's speakers each say one line at a time. George and Gracie
// share the platform's speakers, so one waits for the other, as at a real station.
//
// There are about 1,250 recordings, for every line in both directions: 27 MB to download, and many times
// that in memory once unpacked. A trip says a few dozen of them. So the lines of a station are downloaded while
// the train is still two stops away, any other line when it is asked for, and each is unpacked when it is
// said, which takes a few hundredths of a second.
import { AUDIO } from '../config.js';
import { announcementFor, captionOf, renderKey } from './announcements.js';
import { clipGainDb, activeRmsDb, dbToGain, fadeInAndOut, fadeOutAndStop } from './layers.js';

const LINE_GAP_S = 0.6; // between two queued lines of the same speaker
const SOON_S = 0.05; // a line starts this long after it is asked for, so the sound card has it in time
const LATE_S = 3; // a recording that has not arrived this long after it is asked for has missed its moment, and is not said
const STOPS_AHEAD = 2; // how many stations ahead of the train have their lines ready
// What is said once or at every station alike, and what is said about one station.
const ANYWHERE = ['train_welcome', 'train_doors_closing', 'train_end_of_line', 'train_last_stop'];
const AT_STATION = ['train_next_station', 'train_arriving', 'platform_approaching', 'train_now_boarding', 'platform_now_boarding'];
const CUT_FADE_S = 0.25; // a line cut short fades out over this
const DUCK_LEAD_S = 0.25; // the train's sound starts to dip this long before a line
const VOICE_MIX = { cab: 'train_voice', platform: 'platform_voice' };

/**
 * @param {AudioContext} context
 * @param {object} options
 * @param {object[]} options.clips the manifest's announcement clips
 * @param {object} [options.closingAnnouncement] a train-specific recording of the door warning
 * @param {import('./announcements.js').Service} options.service the player's train
 * @param {{cab: AudioNode, closing: AudioNode, platform: AudioNode, arrivals: AudioNode}} options.buses where each speaker is
 *   heard, with "The doors are closing" and the platform's arrival times by themselves
 * @param {GainNode} options.duck the train's sound, which dips while the cab's announcer speaks
 * @param {() => boolean} [options.ducks] whether the train's sound dips for the cab's announcer now: not where the listener is outside the train
 * @param {{name: string}[]} options.stations the trip's stations, in the order the train calls at them
 * @param {(clip: object) => Promise<ArrayBuffer>} options.fetchBytes downloads one clip
 */
export function createSpeech(context, { clips, closingAnnouncement, service, buses, duck, ducks = () => true, stations, fetchBytes }) {
  // Each line's recordings. A legacy train's operator speaks live: one of the operators recorded has the whole
  // trip, and a line said at every station has more than one wording, taken in turn.
  const operators = [...new Set(clips.map((clip) => clip.operator).filter(Boolean))];
  const operator = operators[Math.floor(Math.random() * operators.length)];
  const hasAnnouncer = clips.some((clip) => clip.voice === 'train' && !clip.operator);
  const recordings = new Map();
  for (const clip of clips) {
    if (clip.operator && clip.operator !== operator) continue;
    const key = renderKey({ voice: clip.voice, text: clip.words });
    recordings.set(key, [...(recordings.get(key) ?? []), clip]);
  }
  if (closingAnnouncement) {
    const line = announcementFor('train_doors_closing', null, service);
    recordings.set(renderKey(line), [closingAnnouncement]);
  }
  const takesOf = (line) => (line && recordings.get(renderKey(line))) || [];
  const timesSaid = new Map(); // a line's recordings -> how often it has been said
  const downloads = new Map(); // clip -> its file, as a promise
  // The lines each speaker is saying or has waiting: { source, level, from, until, afterCab, doorsClosing, words }, the
  // times on the audio clock, in seconds.
  const lines = { cab: [], platform: [] };
  const missing = new Set();
  let queue = Promise.resolve(); // lines are worked out one after another, so each knows when the one before it ends
  let closings = 0; // how often "The doors are closing" has been asked for

  /** A recording's file, or null when it could not be downloaded (the next call tries again). */
  function download(clip) {
    if (!downloads.has(clip)) {
      downloads.set(clip, fetchBytes(clip).catch((error) => {
        console.debug('An announcement did not load for now', error);
        downloads.delete(clip);
        return null;
      }));
    }
    return downloads.get(clip);
  }

  /** Download what will be said at the next STOPS_AHEAD stations from this one on. */
  function prepareFrom(first) {
    const ahead = stations.slice(Math.max(first, 0), Math.max(first, 0) + STOPS_AHEAD);
    const events = ahead.flatMap((station) => AT_STATION.map((type) => [type, station]));
    for (const [type, station] of events) {
      takesOf(announcementFor(type, station, service)).forEach(download);
    }
  }

  function load() {
    for (const type of ANYWHERE) {
      takesOf(announcementFor(type, null, service)).forEach(download);
    }
    prepareFrom(1); // the train is standing at the first
  }

  /** A recording's file once it is in, or null when it is not there within LATE_S. */
  function inTime(file) {
    let timer;
    const late = new Promise((resolve) => {
      timer = setTimeout(resolve, LATE_S * 1000, null);
    });
    return Promise.race([file, late]).finally(() => clearTimeout(timer));
  }

  /** When a speaker can begin its next line. */
  const freeAt = (where) => Math.max(0, ...lines[where].map((line) => line.until + LINE_GAP_S));

  /**
   * Say one line, after those its speaker has already.
   * @param {{clip: object, where: 'cab' | 'platform', bus: AudioNode, file: Promise<ArrayBuffer | null>, notBefore: number, endBy: number, afterCab: boolean, doorsClosing: boolean}} line
   */
  async function speak({ clip, where, bus, file, notBefore, endBy, afterCab, doorsClosing, closingsBefore }) {
    if (doorsClosing) dropWaiting();
    const bytes = await file;
    if (!bytes) return;
    const buffer = await context.decodeAudioData(bytes.slice(0)).catch((error) => { // a copy: decoding uses up what it is given
      downloads.delete(clip); // a broken file: fetched again the next time
      throw error;
    });
    // The doors began to close while this was on its way: the cab's line and a platform line about the open doors are
    // too late to say.
    if (!doorsClosing && closingsBefore < closings && (where === 'cab' || afterCab)) return;
    // "The doors are closing" goes with the doors, which do not wait: a long "Now boarding" still
    // running on a short dwell (El Cerrito del Norte's is 8.6 s) is faded out for it.
    if (doorsClosing) cutShort(where);
    // A line with the open doors waits for the cab's announcer, unless that leaves too little time before "The doors are
    // closing": then it starts early enough to end before it, over the end of the cab's line. One that cannot end in
    // time at all is left out.
    const free = Math.max(context.currentTime + SOON_S, notBefore, freeAt(where));
    const when = afterCab ? Math.max(free, Math.min(freeAt('cab'), endBy - buffer.duration)) : free;
    if (when + buffer.duration > endBy) return;
    const source = context.createBufferSource();
    source.buffer = buffer;
    const level = context.createGain();
    const until = when + buffer.duration;
    fadeInAndOut(level.gain, when, until, dbToGain(clipGainDb({ ...clip, rmsDb: activeRmsDb(buffer) }, AUDIO.mixDb[VOICE_MIX[where]])));
    source.connect(level).connect(bus);
    source.start(when);
    lines[where] = [...lines[where].filter((line) => line.until + LINE_GAP_S > context.currentTime), { source, level, from: when, until, afterCab, doorsClosing, words: captionOf(clip) }];
    if (where === 'cab' && ducks()) duckTrainWhile(when, until);
  }

  /**
   * Fade out what a speaker is still saying, so a line that cannot wait starts at once. Its own ending goes first, or it
   * would bring the voice back 10 ms before it was due to end; one not yet begun is stopped before it starts, else it
   * rises at its start and is stopped dead at full level.
   */
  function cutShort(where) {
    const now = context.currentTime;
    for (const line of lines[where].filter(({ until }) => until > now)) {
      if (line.from > now) {
        line.source.stop(now);
        line.until = now - LINE_GAP_S;
        continue;
      }
      line.level.gain.cancelScheduledValues(now);
      fadeOutAndStop(context, line.source, line.level.gain, CUT_FADE_S);
      line.until = now + CUT_FADE_S - LINE_GAP_S; // the next line follows straight after the fade
    }
  }

  /**
   * The doors are closing: drop the platform's lines about the open doors that have not begun.
   * They wait for the train's own line, so a driver who shut the doors quickly heard "train now
   * boarding" as the doors were shutting. One being said is finished.
   */
  function dropWaiting() {
    const now = context.currentTime;
    const waiting = lines.platform.filter((line) => line.afterCab && line.from > now);
    for (const line of waiting) line.source.stop(now); // stopped before its start, it is never heard
    lines.platform = lines.platform.filter((line) => !waiting.includes(line));
  }

  /**
   * Dip the train's sound for a line from start to end (seconds on the audio clock), then bring
   * it back. The dip begins a moment early so the first word already stands clear.
   */
  function duckTrainWhile(start, end) {
    const from = Math.max(context.currentTime, start - DUCK_LEAD_S);
    duck.gain.cancelScheduledValues(from);
    duck.gain.setTargetAtTime(dbToGain(-AUDIO.speechDuckDb), from, 0.05);
    duck.gain.setTargetAtTime(1, end, 0.3);
  }

  return {
    /** Fetch what the start of the trip needs. The rest follows as the train goes along. */
    load,

    /** Lines asked for that have no recording. */
    missing,

    /** The words being said now, for the caption, or '': of two speakers at once, the one that began last. */
    captionNow({ platformHeard = true } = {}) {
      const now = context.currentTime;
      const said = [...lines.cab, ...(platformHeard ? lines.platform : [])].filter((line) => line.from <= now && now < line.until);
      return said.sort((a, b) => b.from - a.from)[0]?.words ?? '';
    },

    /** Whether the platform's speakers have a line now, said or about to be. */
    get onPlatform() {
      return lines.platform.some((line) => line.until > context.currentTime);
    },

    /** Whether "The doors are closing" is being said, or about to be. */
    get doorsClosing() {
      const now = context.currentTime;
      return lines.cab.some((line) => line.doorsClosing && line.from - DUCK_LEAD_S <= now && now < line.until);
    },

    /** When the last line said or waiting ends, on the audio clock, once every line asked for so far is worked out. */
    async endsAt() {
      await queue;
      return Math.max(context.currentTime, ...lines.cab.map((line) => line.until), ...lines.platform.map((line) => line.until));
    },

    /**
     * Say an announcement, after any line its speaker is still saying.
     * @param {string} type event type from cues.js or opposite.js
     * @param {{name: string} | null} [station]
     * @param {{train?: object, delayS?: number, afterCab?: boolean, endWithinS?: number}} [options] train: another
     *   train than the player's; delayS: wait this long first; afterCab: a platform line that goes with the player's
     *   open doors: it waits for the cab's announcer to finish too, and is dropped if the doors close first;
     *   endWithinS: left out unless it can end this soon, before "The doors are closing" is due, or before the doors
     *   shut on a train where nobody says that
     */
    say(type, station, { train = service, delayS = 0, afterCab = false, endWithinS = Infinity } = {}) {
      if (type === 'train_next_station') prepareFrom(stations.findIndex((st) => st.name === station.name));
      const line = announcementFor(type, station, train);
      if (!line) return queue; // nothing is said there (announcements.js)
      const takes = takesOf(line);
      if (!takes.length) {
        // An operator speaking live leaves some of today's lines out, such as the welcome, and on the legacy train nobody speaks.
        if (hasAnnouncer || line.voice !== 'train') missing.add(`${line.voice}: "${line.text}"`);
        return queue;
      }
      const said = timesSaid.get(takes) ?? 0;
      timesSaid.set(takes, said + 1);
      const clip = takes[said % takes.length];
      // Fetched from now on, so a slow one ahead in the queue does not make this one late as well.
      const doorsClosing = type === 'train_doors_closing';
      const bus = doorsClosing ? buses.closing : type === 'opposite_arrives_in' ? buses.arrivals : buses[line.where];
      const asked = { clip, where: line.where, bus, file: inTime(download(clip)), notBefore: context.currentTime + delayS, endBy: context.currentTime + endWithinS + (afterCab && !hasAnnouncer && !closingAnnouncement ? AUDIO.doorsClosingLeadS : 0), afterCab, doorsClosing, closingsBefore: closings };
      const failed = (error) => console.error(`The announcement ${type} could not be said`, error);
      if (!doorsClosing) {
        queue = queue.then(() => speak(asked)).catch(failed);
        return queue;
      }
      // "The doors are closing" goes with the doors, which do not wait: not behind a slow download of another line.
      closings += 1;
      const now = speak(asked).catch(failed);
      queue = Promise.all([queue, now]).then(() => undefined);
      return now;
    },
  };
}

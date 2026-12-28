// The sim's sound, as the rest of the sim sees it: one object with update(run)
// for every frame, and toggleMute for the settings menu and the M key. Behind it:
//   route.js          what kind of space the train is in and how tight the curve is
//   listener.js       where it is heard from: the camera
//   cues.js           what should sound, decided from the run each frame
//   announcements.js  what the voices say
//   speech.js         says it, one line at a time from each speaker
//   engine.js         the Web Audio graph that plays the recordings
//   firstClick.js     the click or key press browsers want first, on the menu or in the cab
// This file loads those, starts the sound on the first click or key press (browsers
// require one), and says in the settings what the sound is doing. The Volume slider and the Mute button belong to
// ui/menus.js. The recordings' credits are in sim/credits.json (ui/credits.js).
// If the sound cannot load, the sim runs silent: status becomes SOUND_STATUS.failed
// and settled turns true, so the loading screen never waits on it.
import { AUDIO } from '../config.js';
import { createCues, updateCues } from './cues.js';
import { createAudio, loadAudioManifest } from './engine.js';
import { firstClick } from './firstClick.js';
import { createListener } from './listener.js';
import { createRoute } from './route.js';
import { crowdAt } from '../peoplePlacement.js';

const $ = (id) => document.getElementById(id);

/**
 * How many people wait on a station's platform at a time of day: the rider sim's count (peoplePlacement.js crowdAt),
 * both sides, before a visit's spread; null when the ridership, the station or the time is not known.
 * @param {{stations: object} | null} ridership assets/people/ridership.json
 * @param {string | null} stationName
 * @param {number | null | undefined} timeOfDayS seconds since midnight
 */
export function platformWaiting(ridership, stationName, timeOfDayS) {
  const entries = stationName ? ridership?.stations?.[stationName] : null;
  if (!entries || timeOfDayS == null) return null;
  const { near, far } = crowdAt(entries, (timeOfDayS / 3600) % 24);
  return near + far;
}

/** What the sound is doing, as shown in the settings and read by the loading screen. */
export const SOUND_STATUS = {
  loading: 'loading',
  none: 'none', // there is no assets/audio/manifest.json: the sim runs silent
  failed: 'failed', // the sound could not load: the sim runs silent
  waiting: 'waiting for a click or key',
  on: 'on',
  muted: 'muted',
};

const GESTURES = ['pointerdown', 'pointerup', 'keydown']; // what may start the sound (createUnlock)

const STOPPED_MS = 1000; // a player that should play and has not for this long was stopped by the browser: starting takes it a moment
const SOME_MISSING = ', but some recordings did not load';

/** Loading has ended one way or another, so nothing should wait for the sound any longer. */
export const soundSettled = (status) => status !== SOUND_STATUS.loading;

/** What the sound is doing once Mute is pressed: a sound that has not started yet, or has none to play, still says so. */
export const afterMute = (status, muted) => (status === SOUND_STATUS.on || status === SOUND_STATUS.muted ? (muted ? SOUND_STATUS.muted : SOUND_STATUS.on) : status);

/**
 * Browsers keep audio suspended until the user clicks or presses a key. This starts
 * the engine on the first such gesture, or as soon as the engine is ready if the
 * gesture came while it was still loading, and tries again on every gesture until it
 * has started. A finger coming down on a screen does not count (lifting it does), nor
 * does the Escape key, and a browser leaves the try unanswered then. Once started,
 * pausing and resuming belong to the pause menu, and a click there must not bring
 * the sound back under it.
 * @param {(engine: object) => Promise<void>} start
 * @param {() => void} onStarted called once, when the sound runs and the listeners can go
 */
export function createUnlock(start, onStarted) {
  let engine = null;
  let gestured = false;
  let started = false;
  function startIfAllowed() {
    if (started || !engine || !gestured) return;
    start(engine)
      .then(() => {
        if (started) return; // an earlier try was answered at the same moment
        started = true;
        onStarted();
      })
      .catch((error) => console.error('The sound could not start', error));
  }
  return {
    /** A click or key press. A key held down is one press: each try waits on the browser for as long as it says nothing. */
    gesture(event) {
      if (event?.repeat) return;
      gestured = true;
      startIfAllowed();
    },
    /** The engine has loaded. */
    ready(loaded) {
      engine = loaded;
      startIfAllowed();
    },
  };
}

/**
 * @param {object} track from createTrack
 * @param {object} centerline the raw centerline.json
 * @param {object | null} sections sections.json, or null
 * @param {(loadedBytes: number, totalBytes: number) => void} [onProgress] bytes of sound downloaded, for the loading bar
 * @param {object} [service] the player's train, for its announcements (run.service)
 * @param {number} [startS] where the trip starts: the wheels recorded in other places come later. Without it all come at once
 */
export function createSound(track, centerline, sections, onProgress, service, startS) {
  const route = createRoute(track, centerline, sections);
  const cues = createCues();
  const listener = createListener(track, service?.direction);
  let engine = null;
  let status = SOUND_STATUS.loading;
  let weather = null; // the trip's look, kept until the engine is in
  let muted = false;
  let ridership = null; // setRidership
  let people = null; // setPeople
  let started = false; // the browser has let it play
  const holds = new Set(); // why the game keeps it silent: 'pause', 'picture' (lost to a graphics card reset) or 'over'
  let stoppedAtMs = null; // when the player was first seen stopped with no pause
  let saidIncomplete = false;
  const asks = []; // what the game asked of the engine before it was in, in order

  /** Ask something of the engine, now or once it is in: on a slow line that is after the drive has begun. */
  const ask = (what) => (engine ? what(engine) : asks.push(what));

  const unlock = createUnlock((loaded) => loaded.start(), () => {
    started = true;
    setStatus(muted ? SOUND_STATUS.muted : SOUND_STATUS.on);
  });
  // Every press is heard all through the drive: the first starts the sound, a later one starts a player the browser has
  // stopped, as for a phone call. The engine leaves a paused one alone.
  const press = (event) => (started ? event.repeat || engine.wake() : unlock.gesture(event));
  for (const type of GESTURES) window.addEventListener(type, press);
  firstClick().whenAllowed(unlock.gesture); // a click in the menu counts too

  /** The list of sounds. A server that refuses it is asked again now and then, and the ride starts without sound meanwhile. */
  async function manifestInTime() {
    for (const waitS of AUDIO.retryS) {
      try {
        return await loadAudioManifest();
      } catch (error) {
        console.debug('The list of sounds did not load for now', error);
        setStatus(SOUND_STATUS.failed);
      }
      await new Promise((resolve) => setTimeout(resolve, waitS * 1000));
    }
    return loadAudioManifest();
  }

  manifestInTime()
    .then((manifest) => {
      if (!manifest) return null;
      return createAudio(manifest, onProgress, service, track.stations, startS === undefined ? null : route.spaceAt(startS));
    })
    .then((loaded) => {
      if (!loaded) {
        setStatus(SOUND_STATUS.none);
        return;
      }
      engine = loaded;
      if (muted) engine.toggleMute();
      if (weather) engine.setWeather(weather);
      for (const what of asks.splice(0)) what(engine);
      setStatus(SOUND_STATUS.waiting);
      unlock.ready(engine);
    })
    .catch((error) => {
      console.error('The sound did not load; the sim runs without it', error);
      setStatus(SOUND_STATUS.failed);
    });

  function setStatus(text) {
    status = text;
    const label = $('sound-status');
    if (label) label.textContent = engine?.incomplete ? `${text}${SOME_MISSING}` : text;
    saidIncomplete = Boolean(engine?.incomplete);
  }

  /** Say so when the browser has stopped the player, when it is back, and when recordings are missing. */
  function follow(run, nowMs = performance.now()) {
    if (!started) return;
    const isStopped = !holds.size && engine.context.state !== 'running';
    stoppedAtMs = isStopped ? stoppedAtMs ?? nowMs : null;
    if (isStopped && status !== SOUND_STATUS.waiting && nowMs - stoppedAtMs >= STOPPED_MS) {
      setStatus(SOUND_STATUS.waiting);
      if (!muted) run.message = 'Click or press a key for sound.';
    } else if (!isStopped && status === SOUND_STATUS.waiting) setStatus(muted ? SOUND_STATUS.muted : SOUND_STATUS.on);
    if (engine.incomplete !== saidIncomplete) setStatus(status);
  }

  return {
    cues,
    route,
    /** The audio engine once loaded (null before), for the capture scripts and the console. */
    get engine() {
      return engine;
    },
    /** The words of the announcement being said now, or '': also with the sound muted. */
    get caption() {
      return engine?.caption ?? '';
    },
    /** One of SOUND_STATUS. */
    get status() {
      return status;
    },
    /** Loaded, and the browser still waits for a click or key: buttons on a gamepad do not count as one. */
    get waiting() {
      return status === SOUND_STATUS.waiting;
    },
    /** Loading has ended (loaded, or no sound, or failed): nothing should wait for the sound. */
    get settled() {
      return soundSettled(status);
    },
    /**
     * Pause the sound with the game, and let it go on: kept until the engine is in, which then stays silent. It goes on once
     * nothing holds it any longer: Resume during a graphics card reset started it over a train that stood still.
     */
    hold(why = 'pause') {
      holds.add(why);
      ask((loaded) => loaded.hold());
    },
    release(why = 'pause') {
      if (!holds.delete(why) || holds.size) return;
      ask((loaded) => loaded.release());
    },
    /** The results are up: the ride's sound fades after the last announcement (engine.js), and stays off. */
    fadeAfterSpeech() {
      holds.add('over');
      ask((loaded) => loaded.fadeAfterSpeech());
    },
    /** Fetch the first announcements, and later the sounds the first view did not wait for (engine.js). */
    loadAnnouncements() {
      ask((loaded) => loaded.loadAnnouncements());
    },
    loadLater() {
      ask((loaded) => loaded.loadLater().catch((error) => console.error('The later sounds did not load', error)));
    },
    follow,
    /** The horn's button goes down (true) or up: the horn sounds while it is held, a quick tap a short blast (horn.js). */
    horn(down) {
      engine?.horn(down);
    },
    /** The air horn's button goes down (true) or up: louder than the electronic horn, held the same way. */
    airHorn(down) {
      engine?.airHorn(down);
    },
    /** The rider sim's ridership (assets/people/ridership.json), for how loud each platform's crowd is. */
    setRidership(json) {
      ridership = json;
    },
    /** The people on the platforms (people.js), for where the busker plays and the escalators are. */
    setPeople(loaded) {
      people = loaded;
    },
    /** The trip's weather (weather.js lookOf): rain and thunder. */
    setWeather(look) {
      weather = look;
      engine?.setWeather(look);
    },
    /** The cab's wiper starts a wipe. */
    wipe() {
      engine?.wipe();
    },
    /** A strike of lightning (lightning.js): its thunder, { near, delayS }. */
    thunder(strike) {
      engine?.thunder(strike);
    },
    /** For the M key. Returns whether the sound is now muted. */
    toggleMute() {
      muted = !muted;
      if (engine && engine.muted !== muted) engine.toggleMute();
      setStatus(afterMute(status, muted));
      return muted;
    },
    /**
     * Call once per frame after the run (and the other trains) have advanced and the cameras are posed.
     * @param {object} run
     * @param {object} cameras from createCameras: what is heard goes by the view
     * @param {object[]} [nearby] otherTrains.nearby, for trains passing on the other track
     * @param {(stationName: string) => object | null} [nextTrain] otherTrains.nextArrival, for the platform's arrival times
     * @param {(stationName: string) => object | null} [nextOwnTrack] the same for the other lines on the player's track
     */
    update(run, cameras, nearby, nextTrain, nextOwnTrack) {
      follow(run);
      listener.update(cameras, run);
      updateCues(cues, run, track, route, listener.s);
      cues.levels.platformWaiting = platformWaiting(ridership, cues.levels.platformStation, run.timeOfDayS);
      cues.levels.busker = people?.busker ?? null;
      cues.levels.escalators = people?.escalators;
      engine?.update(cues, listener, nearby, nextTrain, nextOwnTrack);
    },
  };
}

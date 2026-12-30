// When each sound plays. Every frame this reads the simulation (the run's door
// phases, the train's speed and brake, where it is on the line) and turns it into
//   - events: one-off sounds that should start now (door chime, an announcement), and
//   - levels: how loud the continuous layers should be (motor, wheels, squeal, brake).
// The audio engine (engine.js) only plays what this says. Keeping the decisions
// here, without Web Audio, lets node test them.
//
// The moments follow BART's own sequence:
// doors open -> "now boarding"; before departure -> "The doors are closing",
// then the chime as the doors close; after departure -> "The next station is ..."; on
// approach -> "Arriving at ..."; and on the platform, "... train now approaching". The
// timings were measured in Fleet of the Future rides.
import { AUDIO, MPH, STOP } from '../config.js';
import { platformSideAt } from '../doors.js';
import { platformEnd } from '../track.js';
import { tunnelReflectionScale } from './route.js';

/** @typedef {{type: string, station?: object, shutInS?: number, lateS?: number}} SoundEvent */

export function createCues() {
  return {
    phase: null, // the run phase last frame; null before the first frame
    speed: 0,
    fastestSinceStopMph: 0,
    target: null, // run.target and run.underwayS last frame
    underwayS: 0,
    closing: null, // the last closing of the doors announced: the stop, and how often they were reopened
    said: new Set(), // keys of once-per-stop announcements already made, like "arriving:3"
    nextSaidAt: null, // run.underwayS when "The next station is" was said on this leg
    /** @type {SoundEvent[]} cleared and refilled every frame */
    events: [],
    levels: {
      speedMph: 0,
      accelMphPerS: 0,
      power: 0, // 0..1 traction effort (the traction sound, traction.js)
      electricBrake: 0, // 0..1 braking above the friction hand-over speed (motor whine while braking)
      frictionBrake: 0, // 0..1 friction brake at low speed
      squeal: 0, // 0..1 wheel squeal on tight curves
      stationEntry: 0, // 0..1 from the approach into the next platform
      space: 'tunnel', // the space the train is in
      tube: false, // whether that space is the Transbay Tube, which has its own roar (engine.js rollingTube)
      heardSpace: 'tunnel', // and the listener (listener.js), for the reverb
      tunnelReflection: 1,
      platformOffsetM: null, // metres from the listener to the nearer end of the nearest platform (+ ahead, 0 alongside it), null when none is in earshot
      platformStation: null, // the name of that platform's station, null when none
      platformOutdoors: false, // whether that platform is in the open air (route.spaceAt), which has no hall for the crowd
      platformWaiting: null, // how many people wait on it (sound.js platformWaiting), null when not known
      platformSide: 'left', // which side of the train that platform is on (centerline.json platform_side)
      between: null, // the stations the listener is between, in the order the train meets them: { from, toward, m past from, gapM }
      otherTrack: { shared: true, side: 'left' }, // whether a passing train shares this space (route.otherTrackAt)
    },
  };
}

const ramp = (x, from, to) => Math.min(Math.max((x - from) / (to - from), 0), 1);

/** The two stations s lies between, in the order the train meets them, and how far past the first it is; null past the ends. */
function betweenStations(stations, s) {
  const i = stations.findLastIndex((st) => st.s_center <= s);
  const next = stations[i + 1];
  if (i < 0 || !next) return null;
  return { from: stations[i].name, toward: next.name, m: s - stations[i].s_center, gapM: next.s_center - stations[i].s_center };
}

/** How much louder (dB) the player's train is between these stations than elsewhere at the same speed (AUDIO.stretches), either way. */
export function stretchDb(stretches, between) {
  return stretchBetween(stretches, between)?.db ?? 0;
}

/** The cut (dB, never above 0) at AUDIO.stretchToneHz on the player's train between these stations (AUDIO.stretches), either way. */
export function stretchToneDb(stretches, between) {
  return Math.min(stretchBetween(stretches, between)?.toneDb ?? 0, 0);
}

function stretchBetween(stretches, between) {
  return between ? stretches.find(({ stations }) => stations.includes(between.from) && stations.includes(between.toward)) : undefined;
}

/**
 * Work out this frame's sound events and levels. Changes cues in place (it runs every frame).
 * @param {ReturnType<typeof createCues>} cues
 * @param {object} run from createRun
 * @param {object} track from createTrack
 * @param {ReturnType<import('./route.js').createRoute>} route
 * @param {number} [heardS] the track beside the listener (listener.js); the front of the train when not given
 */
export function updateCues(cues, run, track, route, heardS = run.train.s) {
  const { train } = run;
  cues.events.length = 0;
  const emit = (type, station, extra) => cues.events.push({ type, station, ...extra });
  const once = (key, type, station) => {
    if (cues.said.has(key)) return;
    cues.said.add(key);
    emit(type, station);
  };

  // Door phases. run.target is the next stop, so the station the train stands at is target - 1.
  const previous = cues.phase;
  if (previous !== null && previous !== run.phase) {
    const here = track.stations[run.target - 1];
    const stoppedOk = run.results.at(-1)?.status === 'ok';
    // Reopened before leaving (operation.js reopen): only the doors, nothing announced again.
    const reopened = run.phase === 'dwell' && (run.reopened ?? 0) !== (cues.reopened ?? 0);
    if (reopened) emit('doors_open', here);
    else if (previous === 'running' && stoppedOk && (run.phase === 'dwell' || run.phase === 'finished')) {
      emit('doors_open', here);
      emit(run.phase === 'finished' ? 'train_last_stop' : 'train_now_boarding', here);
      // It carries how soon "The doors are closing" is due (operation.js), so the platform says only what fits before.
      if (run.phase === 'dwell') emit('platform_now_boarding', here, { closingInS: Math.max(0, run.phaseTime - AUDIO.doorsClosingLeadS) });
    }
    // The chime and the door leaves start together; the leaves meet STOP.doorsShutS later.
    // One closing sound: the motors' run, timed by the engine to end as the leaves meet.
    // A frame held up as they began (a hitch): the game has stepped the train on, so both start that far in.
    if (previous === 'dwell' && run.phase === 'doors_closing') {
      const lateS = Math.max(0, STOP.doorCloseS - run.phaseTime);
      emit('door_chime', here, { lateS });
      emit('doors_close', here, { shutInS: STOP.doorsShutS - lateS });
    }
  }
  // The closing sequence starts when the operator (or automatic operation) closes the doors (operation.js).
  const closing = `${run.target}:${run.reopened ?? 0}`;
  if (run.phase === 'dwell' && run.doors === 'closing' && cues.closing !== closing) {
    cues.closing = closing;
    emit('train_doors_closing');
  }

  // Announcements on the way to the next station.
  const next = track.stations[run.target];
  if (run.phase === 'running' && next) {
    // The times are from the train's first movement: in manual it can stand for minutes with its doors shut, and open them again.
    // A new leg counts from 0 however far into it this look is: a hidden tab catches up minutes at once.
    const before = cues.target === run.target ? cues.underwayS : 0;
    const crossed = (t) => before < t && run.underwayS >= t;
    if (run.target === 1 && crossed(AUDIO.nextStationAfterS / 2)) once('welcome', 'train_welcome');
    if (crossed(AUDIO.nextStationAfterS) && !cues.said.has(`next:${run.target}`)) {
      once(`next:${run.target}`, 'train_next_station', next);
      cues.nextSaidAt = run.underwayS;
    }
    const toPlatform = next.s_platform_start - train.s;
    // "Arriving at" always follows "The next station is", even on a leg short enough
    // to be within arriving range as the doors close (Montgomery St to Embarcadero).
    const nextSaid = cues.said.has(`next:${run.target}`);
    const toStop = track.stopPoint(next) - train.s;
    if (nextSaid && train.v > 0 && toStop > 0 && toStop <= AUDIO.arrivingBeforeStopM) once(`arriving:${run.target}`, 'train_arriving', next);
    const approaching = toPlatform <= AUDIO.platformApproachM;
    // The platform's "now approaching" also waits for "The next station is" to have been said
    // and finished: on a short leg the train is within its range before the in-train line is
    // due, and then both started together (Montgomery to Embarcadero).
    const nextDone = nextSaid && run.underwayS - (cues.nextSaidAt ?? -Infinity) >= AUDIO.nextStationLineS;
    if (nextDone && train.v > 0 && toPlatform > 0 && approaching) once(`approaching:${run.target}`, 'platform_approaching', next);
  }
  cues.fastestSinceStopMph = Math.max(cues.fastestSinceStopMph, train.v / MPH);
  if (cues.speed > 0 && train.v === 0) {
    if (cues.fastestSinceStopMph >= AUDIO.airReleaseAfterMph) emit('brakes_stopped');
    cues.fastestSinceStopMph = 0;
  }

  // Continuous layers.
  const mph = train.v / MPH;
  const { squeal } = AUDIO;
  const levels = cues.levels;
  levels.speedMph = mph;
  levels.stationEntry = run.phase === 'running' && next && train.s <= platformEnd(next)
    ? ramp(train.s - next.s_platform_start, -90, 30)
    : 0;
  levels.accelMphPerS = train.a / MPH;
  levels.power = Math.max(train.effort, 0);
  // How the train shares its braking (train.js): the electric brake at speed, the
  // friction brakes for the last few mph. Standing, the friction brakes hold silently.
  levels.electricBrake = train.brakeElectric;
  levels.frictionBrake = train.v > 0 ? train.brakeFriction : 0;
  levels.squeal =
    ramp(squeal.radiusStartM - route.radiusAt(train.s), 0, squeal.radiusStartM - squeal.radiusFullM) *
    ramp(mph, squeal.minMph, squeal.fullMph);
  levels.space = route.spaceAt(train.s);
  levels.tube = route.sectionAt(train.s) === 'transbay_tube';
  levels.heardSpace = route.spaceAt(heardS);
  levels.tunnelReflection = tunnelReflectionScale(levels.heardSpace, route.sectionAt(heardS));
  levels.otherTrack = route.otherTrackAt(heardS);
  const platform = nearestPlatform(track, heardS);
  levels.platformOffsetM = platform?.offset ?? null;
  levels.platformStation = platform?.station.name ?? null;
  levels.platformOutdoors = Boolean(platform) && route.spaceAt(platform.station.s_center) !== 'station';
  levels.platformSide = platformSideAt(platform?.station, heardS) === 'right' ? 'right' : 'left';
  levels.between = betweenStations(track.stations, heardS);

  cues.phase = run.phase;
  cues.speed = train.v;
  cues.target = run.target;
  cues.reopened = run.reopened ?? 0;
  cues.underwayS = run.underwayS;
  return cues;
}

/**
 * The nearest platform within earshot and the metres from s to its nearer end (+ ahead,
 * - behind, 0 alongside it), or null. Measured to the platform's end rather than its
 * middle because the crowd and the PA speakers run its whole length.
 * @returns {{station: object, offset: number} | null}
 */
function nearestPlatform(track, s) {
  let best = null;
  for (const station of track.stations) {
    const end = platformEnd(station);
    const offset = s < station.s_platform_start ? station.s_platform_start - s : s > end ? end - s : 0;
    if (Math.abs(offset) <= AUDIO.platformHearingM && (best === null || Math.abs(offset) < Math.abs(best.offset))) best = { station, offset };
  }
  return best;
}

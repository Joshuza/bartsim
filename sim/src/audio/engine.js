// The sound of the ride, built with the Web Audio API from real recordings.
//
// assets/audio/manifest.json lists every clip with its role: wheel loops, squeal,
// brakes, doors, chime, announcement phrases, platform ambience, and the other
// track's trains arriving and leaving; and it names traction_tones.json, the inverter and
// motor tones measured in real rides, which traction.js resynthesises. Each frame sound.js hands
// this engine the cues from cues.js, and it sets the level of the continuous layers and starts
// the one-off sounds. speech.js says the announcements.
//
// How the sound is routed:
//   own    traction + wheels + body drone + squeal + brake air, at the level the listener has them (listener.js) -> train
//   train  own + trains passing on the other track -> the cab-view balance (cabViewEq; flat in a passenger car,
//          trimmed to as loud), then with the car's own hum
//          (at the listener's level, as recorded), from outside the cars the balance beside the track
//          (createBalance) -> dry, plus a reverb send for the space the listener is in (tunnel, box, station, open
//          cut, open air)
//   horn   the train's own (horn.js) -> straight to the mix and the same reverb sends
//   cab    in-train announcements, door chime and door sounds -> dry
//   platform  the platform voices (George for this train, Gracie for the other track's),
//          the other track's trains arriving, standing and leaving (opposite.js), and
//          the station's crowd, and its own sound where it has one (the freeway at MacArthur), placed
//          at the platform: quieter and muffled from the tunnel or through a car's shut doors, panned to the
//          platform side, always through the station's reverb
//   weather   rain in the cab or by the track, the wiper, thunder (weatherSound.js) -> straight to the mix
//   all of them -> master volume -> limiter -> soft ceiling -> speakers
//
// Browsers only allow sound after the user has clicked or pressed a key, so
// nothing plays until start() is called from such an event.
import { AUDIO, CAR, STOP } from '../config.js';
import { firstClick, holdSound, quietOnLeaving } from './firstClick.js';
import { addCeiling, activeRmsDb, clipGainDb, createClipBank, createGlide, createSleepingLink, dbToGain, glide, glideTailS, impulseResponse, fadeOutOnce, loudestMomentS, pastFastestLoop, playOnce, seamlessLoop, startLoop, within } from './layers.js';
import { AIR_HORN_RELEASE_S, createHorn, createHornEcho } from './horn.js';
import { createBusker } from './busker.js';
import { stretchDb, stretchToneDb } from './cues.js';
import { createEscalatorSound } from './escalator.js';
import { announcerLevel, ARRIVALS_DIP_DB, chimeLevel, CLOSING_OUTSIDE_DB, CROWD_DIP_DB, platformVoiceLevel, THROUGH_THE_CAR } from './listener.js';
import { calledIn, createOppositeCues, leftToStation, nextTrainCue, oppositeCues, oppositeService, recordedSwell, stationTrainLevel } from './opposite.js';
import { createPassingPlayer } from './passing.js';
import { createRollingBy } from './rollingBy.js';
import { asksToStandBack } from './announcements.js';
import { createSpeech } from './speech.js';
import { createPlacedBursts, createSquealBursts } from './squeal.js';
import { createTractionPlayer } from './traction.js';
import { createWeatherSound, isHeardIn } from './weatherSound.js';
import { fetchAsset } from '../fetchAsset.js';
import { createRest, frameRoom, spend } from '../nextFrame.js';
import { TRAINS, familyOf, isCCar, isLegacyAClosing, isSilenced } from '../trains.js';
import { BUSKER_SOUND } from '../peopleStaff.js';

const SPACES = ['tunnel', 'box', 'station', 'cut', 'open'];
const ROLLING_OPEN_SPACES = new Set(['cut', 'open']); // spaces where open-air wheel recordings fit better
const STATION_ENTRY_CUT_DB = { legacy: 4, fotf: 6 };
const STATION_ENTRY_GLIDE_S = 0.5;
const MOTOR_BED_MPH = 20;
// The motor layer under loops recorded under power: as good as silent (-60 dB), without a log of zero.
const MOTOR_GIVE_FLOOR = 0.001;
const START_FADE_S = 0.5; // what always sounds comes up over this long when the sound starts

/** The dB a list of [x, dB] points gives at x: straight between points, flat past the ends. */
function alongDb(points, x) {
  const i = points.findIndex(([at]) => at > x);
  if (i === 0) return points[0][1];
  if (i < 0) return points[points.length - 1][1];
  const [[x0, d0], [x1, d1]] = [points[i - 1], points[i]];
  return d0 + ((d1 - d0) * (x - x0)) / (x1 - x0);
}
// The car body's drone: a subway ride's sound between these frequencies (pipeline/audio/body_loop.py), a low note the
// wheel loops miss. Its level is mixDb.body, set against the film in a bore.
const BODY_BAND_HZ = [100, 250];
const DEPARTURE_PRE_ROLL_S = 0.5; // a departure recording starts this long before its train moves, so the inverter's change is heard
const RESULTS_FADE_S = 1.5; // the ride's sound fades over this behind the results (chosen)
const DOOR_REOPEN_FADE_S = 0.15; // the closing doors' sound fades over this when they open again (chosen)
const AIR_RELEASE_DELAY_S = 0.8; // the brake air vents a moment after the train stands
const PLATFORM_CAPTION = 0.08; // a platform line fainter than this share of its full level gets no caption
const PLATFORM_DRY = 0.35; // the platform's own sound, against its station reverb
// On an open-air platform the echo comes down to the open air's share (AUDIO.reverb) and the dry sound up to this, which
// keeps the platform voice as loud as underground: -27.8 LUFS either way.
const PLATFORM_DRY_OUTDOORS = 0.53;
const PLATFORM_NEAR_M = 30; // closer than this to the platform's end (or alongside it) the platform is at full level
const MUFFLED_HZ = 1400; // platform sounds heard from inside the tunnel
const CLEAR_HZ = 18000;
const PLATFORM_LATERAL_M = 4; // the platform edge is about this far to the side of the track
const PLATFORM_PAN = 0.8;
const OFF_THE_TRACK_M = 30; // a listener this far from the track is in the open air, whatever the train is in
const ANNOUNCER_GLIDE_S = 0.5; // the announcer's level follows the train's speed over about this long
const TUNNEL_HORN_BOOST = dbToGain(3); // the horns carry more in a tunnel
const LISTENER_GLIDE_S = 0.12; // from one view's levels to another's
const STRETCH_FADE_S = 2; // a louder or quieter stretch (AUDIO.stretches) comes in over about this long, leaving a station
const C_CAR_FADE_S = 0.4; // one car's motors give way to the next car's over about this long
const C_CAR_OUTSIDE = 0.7; // from beside the line the cars at either end of it are heard too, about 10 dB down
const SEND_GLIDE_S = 0.8; // a space's reverb comes and goes over this long
const PLATFORM_GLIDE_S = 0.3; // the platform's sound comes and goes over this long
const ARRIVALS_GLIDE_S = 0.15; // its arrival times give way to "The doors are closing" over this long, and come back
const STATION_TRAIN_GLIDE_S = 0.15; // the recording of a train on the other track fades out as that train goes out of hearing
const STATION_TRAIN_END_S = 1; // as that recording ends, the train's own rush takes over this long
const STATION_TRAIN_IN_S = 3; // and as it begins, it takes over from the train's wheels and rush this long
// A train on the other track heard from inside our train with its doors shut: 14 dB under the level it had, so that one
// right beside us is 4 to 8 dB under our own train (chosen low). With our doors open
// it comes in by 10 dB, as before; heard from outside the cars it is as it was.
const OTHER_TRAIN_SHUT = 0.2;
const OTHER_TRAIN_DOORS_OPEN = OTHER_TRAIN_SHUT / THROUGH_THE_CAR;
// The station recordings of that train come through the platform's sound, which a car with its doors shut already takes
// 10 dB off (listener.js THROUGH_THE_CAR): 6 dB more, so the same train is not louder by its recording than by its wheels.
const STATION_TRAIN_SHUT = 0.5;
const OTHER_WAY_FADE_S = 1.5; // from a bore into a space shared with the other track, or out, over this long
const WAKE_HOLD_MS = 1000; // a station sound held while the sound wakes after a pause is played up to this late

const MEASURE_MS = 1; // of a frame's spread-out work: one recording a frame
const PLATFORM_SEED = 99; // the noise the platform's reverb is made from

const isAnnouncement = (clip) => clip.role === 'announcement' || isLegacyAClosing(clip);
// Not heard until the train is under way: the loading screen does not wait for them (loadLater).
const LATER_ROLES = new Set(['other_door_open', 'other_door_chime', 'other_rolling', 'opposite_arrival', 'opposite_departure', 'passing', 'escalator', 'freeway', 'squeal', 'flange', 'horn', 'horn_held', 'air_horn', 'rain', 'wiper', 'thunder']);
const WEATHER_ROLES = new Set(['rain', 'wiper', 'thunder']);
const SPEAKING_DUCKED = 0.95; // trainIn's gain under this: the announcer is speaking (speech.js duckTrainWhile)
const isLater = (clip) => LATER_ROLES.has(clip.role);
/**
 * Wheels recorded in another kind of space than the one the trip starts in: they come later too, up to 1.8 MB a first
 * ride need not wait for. No trip starts in the Transbay Tube, which has no station.
 */
export const isElsewhere = (clip, space) => clip.role === 'rolling' && (clip.space === 'tube' || ROLLING_OPEN_SPACES.has(clip.space) !== ROLLING_OPEN_SPACES.has(space));
const isWeather = (clip) => WEATHER_ROLES.has(clip.role);
// Fetched only when a busker first plays (busker.js): most trips never pass one.
const isBusker = (clip) => clip.role === 'busker';

// Sounds of another train: beside a legacy train run trains of both kinds, each heard as what it is.
const OTHER_TRAIN_ROLES = new Set(['opposite_arrival', 'opposite_departure']);

// The new trains beside a legacy one open and close their doors and roll with their own sounds, kept apart
// from the player's.
const OTHER_KIND = 'other_';
const OTHER_KIND_ROLES = ['door_open', 'door_chime', 'rolling'];
/** Of the wheels one recording for each speed is enough for a train going by, and the Tube's roar is only heard from inside. */
const isSpareWheels = (clip, i, all) => clip.role === 'rolling' && (clip.space === 'tube' || all.findIndex((c) => c.role === 'rolling' && c.space === clip.space && c.speed_mph === clip.speed_mph) !== i);

/**
 * The manifest as one train sounds. A clip may name its train; what has clips of the player's train plays only
 * those, and everything else plays the clips that name none. A voice counts by itself, so the announcements in the train
 * change and the platform's stay. The legacy train meets both kinds, so it keeps both kinds' arrivals and departures.
 * @param {{clips: object[], traction_tones?: string}} manifest
 * @param {string} train its id (trains.js)
 */
export function soundsOf(manifest, train) {
  const kind = (clip) => `${clip.role} ${clip.voice ?? ''}`;
  const heard = manifest.clips.filter((clip) => !isSilenced(clip, train));
  const own = new Set(heard.filter((clip) => clip.train === train).map(kind));
  const theirs = train === 'fotf' ? [] : heard.filter((clip) => !clip.train && OTHER_KIND_ROLES.includes(clip.role));
  const others = theirs.filter((clip, i) => !isSpareWheels(clip, i, theirs)).map((clip) => ({ ...clip, role: OTHER_KIND + clip.role }));
  return {
    ...manifest,
    clips: [...heard.filter((clip) => (own.has(kind(clip)) && !OTHER_TRAIN_ROLES.has(clip.role) ? clip.train === train : !clip.train || clip.train === train)), ...others],
    traction_tones: TRAINS[train].sound?.tractionTones ?? manifest.traction_tones,
  };
}

/** The manifest, or null when there is none (the sim then runs silent). A server that refuses it throws: it may be asked again (sound.js). */
export async function loadAudioManifest() {
  const response = await fetchAsset(AUDIO.manifestUrl);
  if (response.status >= 500) throw new Error(`${AUDIO.manifestUrl} answered ${response.status}`);
  if (!response.ok || !response.headers.get('content-type')?.includes('json')) return null;
  const manifest = await response.json();
  if (!Array.isArray(manifest.clips)) throw new Error(`${AUDIO.manifestUrl} has no "clips" list`);
  return soundsOf(manifest, CAR.train);
}

/** Download one clip of the manifest. */
async function fetchBytes(clip) {
  const response = await fetchAsset(`/${clip.url}`);
  if (!response.ok) throw new Error(`/${clip.url} answered ${response.status}`);
  return response.arrayBuffer();
}

// A browser makes a reverb 3 dB quieter for each doubling of the output's rate (Web Audio spec, ConvolverNode normalize):
// what goes into ours makes up for it, so 24 and 96 kHz sound like the 48 kHz their levels were set at.
const REVERB_RATE = 48000;

/**
 * The reverbs: one for each kind of space, and the platform's own. While driving, one after another over frames: a list of
 * sounds that came late made them all in one, and the picture stood still for 67 ms.
 */
async function makeReverbs(context) {
  const rest = createRest(MEASURE_MS);
  const made = {};
  const wanted = [...SPACES.map((space, i) => [space, AUDIO.reverb[space], i + 1]), ['platform', AUDIO.reverb.station, PLATFORM_SEED]];
  for (const [name, { decayS }, seed] of wanted) {
    const response = impulseResponse(context, decayS, seed);
    await rest();
    const reverb = context.createConvolver();
    reverb.buffer = response;
    made[name] = reverb;
    await rest();
  }
  return made;
}

/**
 * Decode every clip but the announcements and the LATER_ROLES. Call before start(); decoding works before the user's
 * first click. A clip that fails to fetch or decode is left out (and logged); the rest still play.
 * The announcements (speech.js) wait for loadAnnouncements(), which the sim calls once the first
 * view is up, so they do not hold up the loading screen or take its bandwidth.
 * @param {{clips: object[]}} manifest
 * @param {(loadedBytes: number, totalBytes: number) => void} [onProgress] for the loading bar. The
 *   manifest lists no sizes, so the total is estimated from the clips so far and grows as they come.
 * @param {import('./announcements.js').Service} [service] the player's train, for its announcements
 * @param {{name: string}[]} [stations] the trip's stations in order, so each one's announcements are fetched in time
 * @param {string | null} [startSpace] the kind of space it starts in: the wheels of the others come with loadLater. null for all of them now
 */
export async function createAudio(manifest, onProgress = () => {}, service = AUDIO.service, stations = [], startSpace = null) {
  const context = firstClick().context();
  const comesLater = (clip) => isLater(clip) || (startSpace !== null && isElsewhere(clip, startSpace));
  const essential = manifest.clips.filter((clip) => !isAnnouncement(clip) && !comesLater(clip) && !isBusker(clip));
  let loadedBytes = 0;
  let clipsIn = 0;
  const decode = async (clip) => {
    const bytes = await fetchBytes(clip);
    loadedBytes += bytes.byteLength;
    clipsIn += 1;
    onProgress(loadedBytes, (loadedBytes / clipsIn) * essential.length);
    const buffer = await context.decodeAudioData(bytes);
    // Measuring its level reads the whole recording: while driving, no two in one frame, so none of it is a hitch.
    await frameRoom(MEASURE_MS);
    const started = performance.now();
    const rmsDb = activeRmsDb(buffer);
    if (clip.loop) seamlessLoop(buffer); // now, not when a dozen loops start together
    spend(performance.now() - started);
    return { ...clip, buffer, rmsDb };
  };
  const failed = new Set(); // the manifest's clips that are not in: asked for again by retryFailed
  const decodeAll = async (list) => {
    const decoded = await Promise.allSettled(list.map(decode));
    decoded.forEach((d, i) => (d.status === 'rejected' ? failed.add(list[i]) : failed.delete(list[i])));
    // Not an error yet: retryFailed says so once it has given up.
    decoded.filter((d) => d.status === 'rejected').forEach((d) => console.debug('A sound did not load for now', d.reason));
    return decoded.filter((d) => d.status === 'fulfilled').map((d) => d.value);
  };
  const [clips, convolvers] = await Promise.all([decodeAll(essential), makeReverbs(context)]);
  let toneMap = null;
  let tonesMissing = Boolean(manifest.traction_tones);
  /** The measurements the motor's tones are made from: without them the train runs without those. */
  async function loadTones() {
    if (!tonesMissing) return;
    try {
      const response = await fetchAsset(`/${manifest.traction_tones}`);
      if (response.status >= 500) throw new Error(`answered ${response.status}`);
      toneMap = response.ok ? await response.json() : null; // a server that has none will have none later
      tonesMissing = false;
    } catch (error) {
      console.debug('The motor tones did not load for now', error);
    }
  }
  await loadTones();
  const byRole = (role) => clips.filter((clip) => clip.role === role);

  // Buses and the limiter at the end.
  const master = context.createGain();
  master.gain.value = AUDIO.volume;
  quietOnLeaving(context, master.gain);
  const limiter = context.createDynamicsCompressor();
  limiter.threshold.value = -3;
  limiter.knee.value = 0;
  limiter.ratio.value = 20;
  limiter.attack.value = 0.003;
  limiter.release.value = 0.25;
  // A gate of its own after the volume, for pausing: it fades the sound out before the player stops.
  const gate = context.createGain();
  const pausing = holdSound(context, gate.gain);
  const output = addCeiling(context, master.connect(gate).connect(limiter));
  output.connect(context.destination);
  // Every train sound is mixed into trainIn, then shaped toward a cab-view recording's balance
  // (AUDIO.cabViewEq, measured against the film) before it reaches the mix and the reverbs.
  const trainIn = context.createGain();
  // The car's own recordings (the standing car's hum) join past that balance, heard as they were recorded.
  const carIn = context.createGain();
  // In a passenger car the train is heard as the rides were recorded, inside a car: that balance flat, and a trim that
  // keeps it as loud (AUDIO.passengerTrimDb).
  const cabView = createBalance(context, trainIn, cabViewBalance(AUDIO.cabViewEq));
  const passengerTrim = context.createGain();
  cabView.output.connect(passengerTrim).connect(carIn);
  // Heard from outside the cars, it then takes the balance of a train beside the track (AUDIO.outsideEq).
  const outside = createBalance(context, carIn, AUDIO.outsideEq);
  // Every train sound meets here. The horn joins past both balances, which shape recordings made inside a car.
  const trainBus = context.createGain();
  outside.output.connect(trainBus);
  // The player's own train, as far off as the listener is from it: at full level in the cab. Its car's own recordings
  // (ownCar) are as far off, but skip the cab-view balance.
  const stretch = context.createGain(); // louder or quieter between some stations (AUDIO.stretches)
  const stretchTone = context.createBiquadFilter(); // and duller along Market Street; flat elsewhere
  stretchTone.type = 'peaking';
  stretchTone.frequency.value = AUDIO.stretchToneHz;
  stretchTone.Q.value = AUDIO.stretchToneQ;
  stretchTone.gain.value = 0;
  stretch.connect(stretchTone).connect(trainIn);
  const [ownTrain, air] = farOff(context, stretch);
  const [ownCar, carAir] = farOff(context, carIn);
  // Reduce the moving train as it enters a station without lowering its PA, air
  // release, door sounds or horns.
  const rideIn = context.createGain();
  rideIn.connect(ownTrain);
  // Its wheels and the bore's drone. In the Transbay Tube the wheels are the Tube's own recordings (rollingTube).
  const wheelsIn = context.createGain();
  wheelsIn.connect(rideIn);
  // The other track's trains. Their levels were set as heard through a car with its doors shut, as they are between
  // stations, and stand as they were from outside the cars. Inside a car they are OTHER_TRAIN_SHUT of that with its doors
  // shut, and come in by as much as the platform does when the doors stand open (THROUGH_THE_CAR).
  const otherTrackIn = context.createGain();
  otherTrackIn.connect(trainIn);
  const hornOut = context.createGain();
  hornOut.connect(trainBus);
  const hornEchoGates = [];
  if (manifest.clips.some(({ role }) => role === 'horn_held' || role === 'air_horn')) {
    const send = context.createGain();
    const wet = context.createGain();
    send.gain.value = wet.gain.value = 0;
    hornOut.connect(send).connect(createHornEcho(context)).connect(wet).connect(trainBus);
    // Gate both sides so an outdoor blast cannot ring into the tunnel, and a tunnel
    // tail fades away when the train emerges. The direct horn path stays live.
    hornEchoGates.push(send.gain, wet.gain);
  }
  const cabBus = context.createGain(); // the doors and the announcer, each at its own level
  trainBus.connect(master);
  cabBus.connect(master);
  const doorsBus = context.createGain();
  doorsBus.connect(cabBus);
  // The door chime. It warns the platform as "The doors are closing" does, so it goes by the announcer there (chimeLevel), where
  // it stayed as faint as the door leaves when the line was raised and was lost under it.
  const chimeBus = context.createGain();
  chimeBus.connect(cabBus);
  const announcerBus = context.createGain(); // by the train's speed
  const closingBus = context.createGain(); // "The doors are closing", louder than the rest outside
  closingBus.connect(announcerBus);
  const announcerOut = context.createGain(); // and by where it is heard from (listener.js announcerLevel)
  announcerOut.connect(cabBus);
  announcerBus.connect(highPass(context, AUDIO.announcerLowCutHz, announcerOut));

  // One reverb per space for the train and its announcer, fed by a send whose level follows the space.
  const cabVoiceSend = context.createGain();
  cabVoiceSend.gain.value = AUDIO.cabVoiceReverb;
  cabBus.connect(cabVoiceSend);
  const reverbShare = Math.sqrt(context.sampleRate / REVERB_RATE);
  const reverbs = {}; // each space's reverb, joined to the mix only while it can be heard (createSleepingLink)
  const sendTo = Object.fromEntries( // the level of the way into each
    SPACES.map((space) => {
      const convolver = convolvers[space];
      const send = context.createGain();
      send.gain.value = 0;
      trainBus.connect(send).connect(convolver);
      reverbs[space] = createSleepingLink(convolver, master, glideTailS(SEND_GLIDE_S) + AUDIO.reverb[space].decayS);
      cabVoiceSend.connect(send);
      return [space, createGlide(context, send.gain, SEND_GLIDE_S)];
    }),
  );

  // The platform: muffle, distance, pan, then dry plus its own station reverb.
  const platformBus = context.createGain();
  const muffle = context.createBiquadFilter();
  muffle.type = 'lowpass';
  muffle.frequency.value = MUFFLED_HZ;
  const platformDistance = context.createGain();
  platformDistance.gain.value = 0;
  const platformPan = context.createStereoPanner();
  const platformDry = context.createGain();
  platformDry.gain.value = PLATFORM_DRY;
  const platformReverb = convolvers.platform;
  platformBus.connect(muffle).connect(platformDistance).connect(platformPan);
  // Its voice has a muffle and a distance of its own: it is heard in every outside view, the crowd only nearby.
  const platformVoice = context.createBiquadFilter();
  platformVoice.type = 'lowpass';
  platformVoice.frequency.value = MUFFLED_HZ;
  const platformVoiceDistance = context.createGain();
  platformVoiceDistance.gain.value = 0;
  platformVoice.connect(platformVoiceDistance).connect(platformPan);
  const arrivalTimes = context.createGain(); // "... in 5 minute", which gives way to "The doors are closing"
  arrivalTimes.connect(platformVoice);
  const arrivalTimesTo = createGlide(context, arrivalTimes.gain, ARRIVALS_GLIDE_S);
  platformPan.connect(platformDry).connect(master);
  const platformWet = context.createGain();
  platformPan.connect(platformWet).connect(platformReverb);
  const platformWetTo = createGlide(context, platformWet.gain, PLATFORM_GLIDE_S);
  const platformReverbLink = createSleepingLink(platformReverb, master, glideTailS(PLATFORM_GLIDE_S) + AUDIO.reverb.station.decayS);
  // The busker's guitar, past the platform's muffle and pan: it has its own, from where the busker sits.
  const busker = createBusker(context, BUSKER_SOUND, [platformDry, platformWet], async () => {
    const listed = manifest.clips.find(isBusker);
    const clip = listed && (await decode(listed)); // one that fails is asked for again by the busker
    return clip ? { buffer: clip.buffer, gain: levelOf('busker', clip) * dbToGain(BUSKER_SOUND.gainDb) } : null;
  });

  const closingAnnouncement = CAR.kind === 'legacy' ? manifest.clips.find(isLegacyAClosing) : undefined;
  const speech = createSpeech(context, {
    clips: manifest.clips.filter((clip) => clip.role === 'announcement'),
    closingAnnouncement,
    service,
    buses: { cab: announcerBus, closing: closingBus, platform: platformVoice, arrivals: arrivalTimes },
    duck: trainIn,
    ducks: () => inside,
    stations,
    fetchBytes,
  });
  const opposite = createOppositeCues();
  // Seconds from the start of the arrival recording to its stop: the longest, and a shorter one waits (playStationTrain).
  // Before the recording is in (loadLater) no train counts as arriving.
  const arrivalLeadS = () => {
    const leads = byRole('opposite_arrival').map((c) => c.motion_s ?? 0);
    return Math.max(-Infinity, ...leads);
  };
  let layers = null; // built on start()
  const held = []; // station events that fell due while the sound was waking (update)
  let inside = true; // the listener is in a car
  let tubeShare = 0; // how far the Transbay Tube's roar has taken over from the tunnel's wheels, 0 to 1
  let cShare = 0; // how much of the motor sound is a C car's, 0 to 1
  let tubeAt = 0; // the audio clock when tubeShare and cShare were last moved
  let muted = false;
  let volume = AUDIO.volume;

  /** Gain for a clip in a role. Each clip is levelled on its own, never by its bank's average. */
  const levelOf = (role, clip) => dbToGain(clipGainDb(clip, AUDIO.mixDb[role.replace(OTHER_KIND, '')]));

  // A loop with no recorded speed counts as recorded at AUDIO.unlabelledLoopMph, so it
  // still fades out toward standstill instead of playing at full level when stopped.
  function bank(role, list, destination, options) {
    return createClipBank(
      context,
      list.map((clip) => ({ buffer: clip.buffer, speedMph: clip.speed_mph ?? AUDIO.unlabelledLoopMph, gain: levelOf(role, clip), rmsDb: clip.rmsDb, drive: clip.drive })),
      destination,
      options,
    );
  }

  /** The measured inverter and motor tones (traction.js). */
  const traction = (states = toneMap?.states) => (states ? createTractionPlayer(context, { ...toneMap, states }, AUDIO.mixDb.traction, rideIn) : null);

  /**
   * The loops of a role, all playing at once. `add` starts more of them, for recordings that come in later.
   * @param {(level: number, clip: object, ...heard: any[]) => number} levelNow a loop's level this frame, from its own and what update is told
   */
  const loopsOf = (role, destination, levelNow) => {
    const loops = [];
    const add = (more) => loops.push(...more.map((clip) => ({ clip, gain: startLoop(context, clip.buffer, destination).gain.gain, level: levelOf(role, clip) })));
    add(byRole(role));
    return { add, update: (...heard) => loops.forEach(({ clip, gain, level }) => glide(context, gain, levelNow(level, clip, ...heard), START_FADE_S)) };
  };

  // The weather's: each clip at its own level, a variant's where it has one (AUDIO.mixDb rain_heavy, thunder_near).
  const weatherOut = context.createGain();
  weatherOut.connect(master);
  // Thunder is 69 MB unpacked: one near and one far recording wait, and another takes the place of the one heard.
  const thunders = manifest.clips.filter((clip) => clip.role === 'thunder');
  const oneOf = (list) => list[Math.floor(Math.random() * list.length)];
  const firstThunders = new Set([...new Set(thunders.map((clip) => clip.variant))].map((variant) => oneOf(thunders.filter((clip) => clip.variant === variant))));
  async function nextThunder({ variant, url }) {
    const others = thunders.filter((clip) => clip.variant === variant && clip.url !== url);
    if (!others.length) return null;
    const next = await decode(oneOf(others));
    const at = clips.findIndex((clip) => clip.url === url);
    if (at >= 0) clips[at] = next;
    return levelled(next);
  }
  const weather = createWeatherSound(context, weatherOut, [], Math.random, nextThunder);
  const levelled = (clip) => ({ ...clip, gain: levelOf(clip.variant ? `${clip.role}_${clip.variant}` : clip.role, clip) });
  const weatherClips = () => clips.filter(isWeather).map(levelled);
  // The rain and thunder are fetched only for a trip with rain, and of them only what its rain can play:
  // with the later sounds, or as soon as the rain is set.
  let rain = 0; // how hard it rains (weather.js lookOf)
  const isWanted = (clip) => isHeardIn(clip, rain) && (clip.role !== 'thunder' || firstThunders.has(clip));
  let laterIn = false;
  async function loadWeather() {
    const isIn = new Set(clips.map((clip) => clip.url));
    const more = await decodeAll(manifest.clips.filter((clip) => isWeather(clip) && isWanted(clip) && !isIn.has(clip.url)));
    bringIn(more);
    retryFailed(); // these may be asked for after the last retry of the others
  }

  /** The layers made from the sounds that come later; silent until those are in (bringIn). */
  function buildLaterLayers() {
    weather.add(weatherClips());
    const players = [
      ['escalator', 'escalators', (list) => createEscalatorSound(context, list, [platformDry, platformWet])],
      ['passing', 'passing', (list) => createPassingPlayer(context, list, otherTrackIn)],
      ['flange', 'flange', (list) => createPlacedBursts(context, list, rideIn)], // where recorded
      ['squeal', 'squeal', (list) => createSquealBursts(context, list, rideIn)], // now and then, in bursts
    ];
    return {
      // A station's own sound, such as the freeway beside MacArthur: each loop is heard only at the stations it names.
      freeway: loopsOf('freeway', platformBus, (level, clip, station) => (clip.stations?.includes(station) ? level : 0)),
      ...Object.fromEntries(players.map(([role, layer, create]) => [layer, create(byRole(role).map(playable))])),
    };
  }
  const playable = (clip) => ({ buffer: clip.buffer, gain: levelOf(clip.role, clip), place: clip.place });

  /**
   * More recordings are in. Each joins the layer of its role, and what plays already plays on: made afresh, the layer of a
   * passing train left its loop running with nothing to stop it.
   */
  function bringIn(more) {
    clips.push(...more);
    if (!layers) return; // buildLayers takes them all
    const came = (role) => more.filter((clip) => clip.role === role);
    weather.add(more.filter(isWeather).map(levelled));
    for (const role of ['crowd', 'hvac', 'freeway']) layers[role].add(came(role));
    layers.escalators.add(came('escalator').map(playable));
    for (const role of ['passing', 'flange', 'squeal']) layers[role].add(came(role).map(playable));
    for (const [role, layer] of [['motor_bed', 'motorBed'], ['body', 'body']]) {
      if (!came(role).length) continue;
      layers[layer].retire();
      layers[layer] = SINGLE_BANKS[layer]();
    }
    if (came('rolling').length) changeWheels();
    if (came(`${OTHER_KIND}rolling`).length) layers.rollingBy.changeOthers();
  }

  /** The wheel recordings that are in, for each kind of space: one whose own have not come takes another's. */
  function wheelClips(role = 'rolling') {
    const rolling = byRole(role);
    const open = rolling.filter((c) => ROLLING_OPEN_SPACES.has(c.space));
    const tunnel = rolling.filter((c) => !ROLLING_OPEN_SPACES.has(c.space) && c.space !== 'tube');
    const tube = rolling.filter((c) => c.space === 'tube'); // recorded at speed: under it the tunnel's loops come in
    return { open: open.length ? open : tunnel, tunnel: tunnel.length ? tunnel : open, tube: tube.length ? [...tunnel, ...tube] : [] };
  }
  const WHEELS = { open: 'rollingOpen', tunnel: 'rollingTunnel', tube: 'rollingTube' }; // the player's own, in layers
  let wheels = null; // the lists that play now
  const wheelBank = (kind, destination) => bank('rolling', wheels[kind], destination, kind === 'tube' ? { wanderDb: AUDIO.tubeWanderDb } : undefined);

  /** The wheels of the kind of train that is not the player's: empty where none is met, and until they are in. */
  const otherWheelBank = (kind, destination) => bank('rolling', wheelClips(`${OTHER_KIND}rolling`)[kind], destination);
  const isOtherKind = (train) => Boolean(train.kind) && familyOf(train.kind) !== CAR.train;

  function buildWheels() {
    wheels = wheelClips();
    return {
      rollingTunnel: wheelBank('tunnel', wheelsIn),
      rollingOpen: wheelBank('open', wheelsIn),
      rollingTube: wheels.tube.length ? wheelBank('tube', wheelsIn) : null,
      rollingBy: createRollingBy(context, wheelBank, otherWheelBank, otherTrackIn),
    };
  }

  /** More wheel recordings are in: a space whose list grew fades from what plays into it, and the others play on. */
  function changeWheels() {
    const before = wheels;
    wheels = wheelClips();
    for (const [kind, layer] of Object.entries(WHEELS)) {
      if (wheels[kind].length === before[kind].length && wheels[kind].every((clip) => before[kind].includes(clip))) continue;
      layers[layer]?.retire();
      layers[layer] = wheelBank(kind, wheelsIn);
      if (kind !== 'tube') layers.rollingBy.change(kind);
    }
  }

  const SINGLE_BANKS = {
    // The motors' and gears' broadband rumble under the traction tones, measured against the
    // rides powering at 10 to 35 mph, so it counts as recorded at MOTOR_BED_MPH.
    motorBed: () => bank('motor_bed', byRole('motor_bed').map((clip) => ({ ...clip, speed_mph: MOTOR_BED_MPH })), rideIn),
    // The bore's drone under the wheels: rises with speed, silent at a stand
    // and in the open air.
    body: () => bank('body', byRole('body'), bandPass(context, BODY_BAND_HZ, wheelsIn)),
  };

  /** The motors' tones, once their measurements are in. */
  const motorTones = () => ({
    traction: traction(),
    tractionC: CAR.cCars?.length || CAR.kinds[0] === 'c' ? traction(toneMap?.c_car_states ?? null) : null,
  });

  function buildLayers() {
    // The crowd's loops are of a station hall: an open-air platform has none, as the library has no real crowd recorded
    // on one.
    const crowd = loopsOf('crowd', highPass(context, AUDIO.crowdHighpassHz, highPass(context, AUDIO.crowdHighpassHz, platformBus)), (level, clip, share) => level * share);
    // The car's own air conditioning and auxiliary power hum: always on, as on the real car. It
    // is what a standing train sounds like once the wheels and motors fall silent. Moving, it gives way under the
    // ride recordings, which already hold it (AUDIO.hvacDuckDb).
    const hvac = loopsOf('hvac', ownCar, (level, clip, mph) => level * dbToGain(alongDb(AUDIO.hvacDuckDb, mph)));
    return {
      crowd,
      hvac,
      ...motorTones(),
      motorBed: SINGLE_BANKS.motorBed(),
      body: SINGLE_BANKS.body(),
      ...buildWheels(),
      ...buildLaterLayers(),
    };
  }

  // Seconds into a door recording to its thud, found once per recording.
  const thuds = new WeakMap();
  const thudS = (buffer) => {
    if (!thuds.has(buffer)) thuds.set(buffer, loudestMomentS(buffer.getChannelData(0), buffer.sampleRate));
    return thuds.get(buffer);
  };

  /**
   * Play one clip of a role (a random one when there are several), from offset seconds into it.
   * when and offset may be functions of the clip chosen.
   */
  function playRole(role, destination, when, offset = 0, list = byRole(role)) {
    if (!list.length) return;
    const clip = list[Math.floor(Math.random() * list.length)];
    const from = typeof offset === 'function' ? offset(clip) : offset; // read before when(clip), which may go by it
    if (typeof when === 'function') when = when(clip);
    if (from >= clip.buffer.duration) return;
    return playOnce(context, clip.buffer, destination, { when, gain: levelOf(role, clip), offset: Math.max(from, 0) });
  }

  function updateLayers(levels, ear) {
    inside = ear.inside;
    [ownTrain, ownCar].forEach((node) => glide(context, node.gain, ear.train, LISTENER_GLIDE_S));
    [air, carAir].forEach((filter) => glide(context, filter.frequency, ear.trainHz, LISTENER_GLIDE_S));
    glide(context, rideIn.gain, dbToGain(-STATION_ENTRY_CUT_DB[CAR.train] * (levels.stationEntry ?? 0)), STATION_ENTRY_GLIDE_S);
    glide(context, stretch.gain, dbToGain(stretchDb(AUDIO.stretches, levels.between)), STRETCH_FADE_S);
    glide(context, stretchTone.gain, stretchToneDb(AUDIO.stretches, levels.between), STRETCH_FADE_S);
    glide(context, doorsBus.gain, ear.cab, LISTENER_GLIDE_S);
    glide(context, chimeBus.gain, chimeLevel(ear, CAR.train === 'legacy'), LISTENER_GLIDE_S);
    glide(context, announcerOut.gain, announcerLevel(ear), LISTENER_GLIDE_S);
    glide(context, platformBus.gain, !ear.inside && speech.doorsClosing ? dbToGain(-CROWD_DIP_DB) : 1, LISTENER_GLIDE_S);
    arrivalTimesTo(speech.doorsClosing ? dbToGain(-ARRIVALS_DIP_DB) : 1);
    glide(context, closingBus.gain, ear.inside ? 1 : dbToGain(CLOSING_OUTSIDE_DB), LISTENER_GLIDE_S);
    glide(context, otherTrackIn.gain, ear.sealed ? OTHER_TRAIN_SHUT : ear.inside ? OTHER_TRAIN_DOORS_OPEN : 1, PLATFORM_GLIDE_S);
    outside.toward(ear.inside ? 0 : 1, LISTENER_GLIDE_S);
    cabView.toward(ear.passenger ? 0 : 1, LISTENER_GLIDE_S);
    glide(context, passengerTrim.gain, ear.passenger ? dbToGain(AUDIO.passengerTrimDb) : 1, LISTENER_GLIDE_S);
    const { speedMph } = levels;
    // Lower at a stand only on board, where that was measured: on a platform "The doors are closing" was lost.
    glide(context, announcerBus.gain, ear.inside ? dbToGain(alongDb(AUDIO.announcerDb, speedMph)) : 1, ANNOUNCER_GLIDE_S);
    const open = ROLLING_OPEN_SPACES.has(levels.space);
    const hornBoost = levels.space === 'tunnel' || levels.space === 'box' ? TUNNEL_HORN_BOOST : 1;
    glide(context, hornOut.gain, ear.train * hornBoost, LISTENER_GLIDE_S);
    for (const gate of hornEchoGates) glide(context, gate, open ? 0 : 1, LISTENER_GLIDE_S);
    // In the Transbay Tube its own roar takes over from the tunnel's wheels, over AUDIO.tubeFadeS.
    const now = context.currentTime;
    const towardTube = levels.tube && layers.rollingTube ? 1 : 0;
    tubeShare += Math.sign(towardTube - tubeShare) * Math.min(Math.abs(towardTube - tubeShare), Math.max(now - tubeAt, 0) / AUDIO.tubeFadeS);
    const towardC = layers.tractionC && isCCar(CAR, ear.car, CAR.count, ear.setLeads) ? (ear.inside ? 1 : C_CAR_OUTSIDE) : 0;
    cShare += (towardC - cShare) * (1 - Math.exp(-Math.max(now - tubeAt, 0) / C_CAR_FADE_S));
    tubeAt = now;
    // The tones were measured against the whole sound of the rides at each speed; the wheel and
    // rail layer stands for that sound here (each of its clips levelled by measurement).
    const wheels = open ? layers.rollingOpen : tubeShare > 0.5 ? layers.rollingTube : layers.rollingTunnel;
    // Heard inside a car out in the open, the wheels and motors come in quieter (AUDIO.openAirInsideDb).
    const openInsideDb = open && ear.inside ? AUDIO.openAirInsideDb : 0;
    // Wheel loops recorded under power hold the motors already: the tones and the motor bed give way by their share.
    const motorGive = Math.max(1 - (wheels.poweredShare ?? 0), MOTOR_GIVE_FLOOR);
    const wheelsDb = (mph) => wheels.levelDb(mph) + openInsideDb + 20 * Math.log10(motorGive);
    layers.traction?.update(levels, wheelsDb, 1 - cShare);
    layers.tractionC?.update(levels, wheelsDb, cShare);
    layers.motorBed.update(speedMph, ((layers.traction?.level ?? 0) + (layers.tractionC?.level ?? 0)) * dbToGain(openInsideDb) * motorGive);
    layers.hvac.update(speedMph);
    // As loud as the people waiting make it: their power, so the gain goes as the square root of the count.
    const waiting = levels.platformOutdoors ? 0 : levels.platformWaiting ?? AUDIO.crowdUnknownCount;
    const throughDoors = ear.inside ? 10 ** (AUDIO.crowdInCarDb / 20) : 1; // the crowd outside, heard in a car
    layers.crowd.update(Math.sqrt(waiting / AUDIO.crowdRefCount) * throughDoors);
    // The bore's drone is not the Tube's: the Tube's recordings carry their own. So do the subway's, heard in
    // a passenger car as recorded; the cab view keeps the drone, as the film was heard from the cab.
    const [tunnelShare, inTube] = [Math.sqrt(1 - tubeShare), Math.sqrt(tubeShare)]; // equal power: no dip between
    layers.body.update(speedMph, open || ear.passenger ? 0 : tunnelShare);

    const pastLoops = pastFastestLoop(speedMph, wheels.fastestMph);
    // Loops recorded coasting or under power play as the train does the same.
    const drive = levels.power > 0 ? 'power' : 'coast';
    layers.rollingTunnel.update(speedMph, open ? 0 : pastFastestLoop(speedMph, layers.rollingTunnel.fastestMph) * tunnelShare, 1, drive);
    layers.rollingTube?.update(speedMph, open ? 0 : pastFastestLoop(speedMph, layers.rollingTube.fastestMph) * inTube, 1, drive);
    layers.rollingOpen.update(speedMph, open ? pastLoops * dbToGain(openInsideDb) : 0, 1, drive);
    layers.squeal.update(speedMph, levels.squeal);
    layers.flange?.update(levels.between, speedMph);

    const here = !inside && ear.distance(ear.s) > OFF_THE_TRACK_M ? 'open' : levels.heardSpace;
    for (const space of SPACES) {
      sendTo[space](space === here ? AUDIO.reverb[space].wet * reverbShare : 0);
      reverbs[space].update(space === here, context.currentTime);
    }
    updatePlatform(levels, here, ear);
    busker.update(levels.busker ?? null, ear);
    layers.escalators?.update(levels.escalators ?? [], ear); // where they are, on foot only
    // Through open doors it is mostly the rain outside that is heard, not the rain on the roof; on foot at an
    // open-air platform, the rain on its roof overhead. Thunder gives way while the announcer speaks, as the
    // train's own sound does (speech.js ducks trainIn).
    weather.update(ROLLING_OPEN_SPACES.has(here), {
      inside: ear.inside, sealed: ear.sealed, cab: ear.inside && !ear.passenger, speedMph,
      canopy: levels.platformOutdoors && !ear.inside ? platformNear : 0, speaking: trainIn.gain.value < SPEAKING_DUCKED,
    });
  }

  let platformNear = 0; // how near the platform is to the listener, 1 beside it to 0 out of earshot
  let platformHeard = false; // loud enough for its words to be made out
  function updatePlatform({ platformOffsetM: offset, platformSide }, space, ear) {
    const distance = offset === null || ear.inside ? Math.abs(offset) : ear.distance(ear.s + offset);
    const near = offset === null ? 0 : 1 / (1 + Math.max(distance - PLATFORM_NEAR_M, 0) / PLATFORM_NEAR_M);
    const edge = offset === null ? 0 : 1 - Math.min(Math.max((distance - AUDIO.platformHearingM * 0.7) / (AUDIO.platformHearingM * 0.3), 0), 1);
    platformNear = near * edge;
    const voice = platformVoiceLevel(ear, platformNear, offset === null ? Infinity : Math.abs(offset));
    platformHeard = voice >= PLATFORM_CAPTION;
    glide(context, platformVoiceDistance.gain, voice, PLATFORM_GLIDE_S);
    glide(context, platformDistance.gain, platformNear * ear.platform, PLATFORM_GLIDE_S);
    platformReverbLink.update(platformNear > 0 || speech.onPlatform, context.currentTime);
    const outdoors = ROLLING_OPEN_SPACES.has(space);
    platformWetTo((outdoors ? AUDIO.reverb[space].wet / AUDIO.reverb.station.wet : 1) * reverbShare);
    glide(context, platformDry.gain, outdoors ? PLATFORM_DRY_OUTDOORS : PLATFORM_DRY, PLATFORM_GLIDE_S);
    // Muffled only by walls: a tunnel's between a camera and the platform, or the car's with its doors shut.
    const clear = !ear.sealed && (space === 'station' || outdoors);
    glide(context, muffle.frequency, clear ? CLEAR_HZ : MUFFLED_HZ, 0.6);
    glide(context, platformVoice.frequency, clear || !ear.inside ? CLEAR_HZ : MUFFLED_HZ, 0.6);
    const side = offset === null ? 0 : ear.side(ear.s + offset, platformSide === 'right' ? -PLATFORM_LATERAL_M : PLATFORM_LATERAL_M);
    glide(context, platformPan.pan, PLATFORM_PAN * side, 0.3);
  }

  let closingDoor = null; // the doors' closing sound, while they may still open again
  let airVent = null; // the brake air due to vent at a stop, and when: dropped if the train moves off first
  function handle(event, nextTrain, nextOwnTrack) {
    const now = context.currentTime;
    if (event.type === 'doors_open') {
      // Opened again before the leaves met (operation.js reopen): their closing sound, thud and all, goes.
      if (closingDoor) fadeOutOnce(context, closingDoor, DOOR_REOPEN_FADE_S);
      closingDoor = null;
      playRole('door_open', doorsBus, now);
    }
    // The door motors run as the leaves close: the recording's thud, its loudest moment, falls as they meet. Timed by
    // the clip's end before, the thud came about 1.2 s early.
    // After a held frame the leaves may meet sooner than the thud is into its recording: it then starts that far in.
    else if (event.type === 'doors_close') closingDoor = playRole('door_close', doorsBus, (clip) => now + Math.max(0, event.shutInS - thudS(clip.buffer)), (clip) => Math.max(0, thudS(clip.buffer) - event.shutInS));
    else if (event.type === 'train_now_boarding') speech.say(event.type, event.station, { delayS: AUDIO.boardingAfterStopS - STOP.doorWaitS }); // the doors open that long after the stop
    else if (event.type === 'door_chime') {
      // The A-car recording is the warning. The door motors still play as the leaves move.
      if (!closingAnnouncement) playRole('door_chime', chimeBus, now, event.lateS ?? 0);
    }
    else if (event.type === 'brakes_stopped') airVent = { source: playRole('air_release', ownTrain, now + AIR_RELEASE_DELAY_S), at: now + AIR_RELEASE_DELAY_S };
    else {
      // At a stop the platform waits for the train to finish speaking: both used to talk at once
      // for about 6 s. Its line about this train ends before "The doors are closing" is due.
      // Then, while the doors stand open, it gives the next train of another line due on the player's own track
      // and the next on the other track: those not begun when the doors start to close are dropped.
      // At the end of the line "This is the last stop" takes the place of "Now boarding at", and "Attention, end of
      // line" comes on the way in, after "Arriving at", as at Richmond in March 2026. The ride says the last
      // stop 25 s after that line ends; here it comes as the doors open, before the results cover the view 4 s later.
      const delayS = event.type === 'train_last_stop' ? AUDIO.boardingAfterStopS - STOP.doorWaitS : 0;
      speech.say(event.type, event.station, { afterCab: event.type === 'platform_now_boarding', endWithinS: event.closingInS, delayS });
      if (event.type === 'train_arriving' && event.station === stations.at(-1)) speech.say('train_end_of_line', null, { delayS: AUDIO.endOfLineAfterArrivingS });
      if (event.type !== 'platform_now_boarding' && event.type !== 'train_last_stop') return;
      if (event.type === 'platform_now_boarding' && asksToStandBack(stations, event.station)) speech.say('platform_stand_back', event.station, { afterCab: true, endWithinS: event.closingInS });
      const name = event.station?.name;
      const nextOther = nextTrain?.(name);
      for (const due of [nextTrainCue(nextOwnTrack?.(name), service.direction, true), nextOther && calledIn(opposite, name, nextOther) ? null : nextTrainCue(nextOther, service.direction)]) {
        if (due) speech.say(due.type, event.station, { train: due.service, afterCab: true });
      }
    }
  }

  const stationTrains = new Set(); // { id, out, until, startAt, from, swell } of each recording of a train coming in or leaving on the other track
  const swells = new WeakMap(); // buffer -> its recordedSwell
  const cameIn = new Set(); // trains whose arrival recording has come in: the station has their wheels until they leave it
  const swellOf = (buffer) => {
    if (!swells.has(buffer)) swells.set(buffer, recordedSwell(buffer.getChannelData(0), buffer.sampleRate));
    return swells.get(buffer);
  };
  let otherShare = 1; // how far the other track shares the space at the listener, 0 to 1, moving over OTHER_WAY_FADE_S
  let shutShare = 0; // how far the listener is shut in a car, 0 to 1, moving with the platform's sound (PLATFORM_GLIDE_S)
  let sharesAt = 0;
  const toward = (from, to, by) => from + Math.sign(to - from) * Math.min(Math.abs(to - from), by);

  /**
   * A real recording of a train coming into or leaving a station, as loud as this train is near: made beside one spot of
   * a platform and timed to the stop, it roared 9 s before the train reached the player, 18 s at the worst.
   * Its own swell is taken out and the train's distance from the listener put in (opposite.js stationTrainLevel): played
   * at full level while the train was in hearing, it came in suddenly and far too loud for where the train was
   * drawn. It starts from nothing; followStationTrains brings it up.
   */
  function playStationTrain(role, { id, kind }, offset) {
    const ofIts = byRole(role).filter((clip) => (clip.train ?? 'fotf') === familyOf(kind));
    const out = context.createGain();
    out.gain.value = 0;
    out.connect(platformBus);
    const now = context.currentTime;
    let from; // where in the recording it starts, s: below 0 for one that is shorter than the way in, which waits that long
    const source = playRole(role, out, () => now + Math.max(-from, 0), (clip) => (from = offset(clip)), ofIts.length ? ofIts : undefined);
    if (!source) return;
    const playing = { id, out, until: now + source.buffer.duration - from, startAt: now, soundAt: now + Math.max(-from, 0), from, swell: swellOf(source.buffer), arrival: role === 'opposite_arrival' };
    stationTrains.add(playing);
    source.onended = () => {
      stationTrains.delete(playing);
      out.disconnect();
    };
  }

  /**
   * @param {object[]} trains those near the player, with what listener.js toTrain says of each; one that is not among them
   *   any more is out of hearing
   * @param {number} shut how far the listener is shut in a car, 0 to 1
   */
  function followStationTrains(trains, shut) {
    const now = context.currentTime;
    const through = 1 - (1 - STATION_TRAIN_SHUT) * shut;
    for (const playing of stationTrains) {
      const { id, out, startAt, from, swell } = playing;
      if (playing.arrival && comingIn(playing) >= 1) cameIn.add(id);
      const train = trains.find((one) => one.id === id);
      const level = train ? stationTrainLevel(swell, from + now - startAt, train.level) * through * comingIn(playing) : 0;
      glide(context, out.gain, level, STATION_TRAIN_GLIDE_S);
    }
  }

  /** How far a recording has come in since it began to sound, 0 to 1 over STATION_TRAIN_IN_S. */
  const comingIn = ({ soundAt }) => Math.min(Math.max((context.currentTime - soundAt) / STATION_TRAIN_IN_S, 0), 1);

  /** How far a recording of this train is playing: up from 0 over its start, 1, and down to 0 over its end. */
  function recorded({ id }) {
    const now = context.currentTime;
    const shares = [...stationTrains].filter((playing) => playing.id === id).map((playing) => Math.min(comingIn(playing), (playing.until - now) / STATION_TRAIN_END_S, 1));
    return Math.max(0, ...shares);
  }

  /**
   * How far the station sounds stand for this train's wheels, 0 to 1: while a recording of it plays, and for a train whose
   * arrival has come in, until it has left the station as its rush does (opposite.js leftToStation). A recording can end
   * before its train stops (the Powell arrival is cut a second short of its stop), and the wheels came back for that
   * second. A train that came in unheard keeps its wheels as it comes.
   * @param {object} train
   * @param {string | null} heardStation
   */
  function wheelsToStation(train, heardStation) {
    const share = recorded(train);
    if (!cameIn.has(train.id)) return share;
    const left = Math.max(leftToStation(train, heardStation, share), share);
    if (!left && train.nextStop?.name !== heardStation) cameIn.delete(train.id); // it has gone, or the player has
    return left;
  }

  /** A train on the other track at the station the player hears (opposite.js). */
  function handleOpposite(event, heardStation) {
    const now = context.currentTime;
    const { train } = event;
    const doors = isOtherKind(train) ? OTHER_KIND : '';
    if (event.type === 'opposite_arrival') playStationTrain('opposite_arrival', train, (clip) => clip.motion_s - event.stopInS);
    else if (event.type === 'opposite_departure') playStationTrain('opposite_departure', train, (clip) => clip.motion_s - DEPARTURE_PRE_ROLL_S);
    else if (event.type === 'opposite_doors_open') playRole(`${doors}door_open`, platformBus, now);
    else if (event.type === 'opposite_door_chime') playRole(`${doors}door_chime`, platformBus, now);
    else speech.say(event.type, { name: heardStation }, { train: oppositeService(train, service.direction), endWithinS: event.endWithinS });
  }

  const hornClip = (role) => {
    const clip = byRole(role)[0];
    return clip && { buffer: clip.buffer, gain: levelOf(role, clip), loopS: clip.loop_s };
  };
  const horn = createHorn(context, hornOut, hornClip);
  const airHorn = createHorn(context, hornOut, hornClip, { role: 'air_horn', releaseS: AIR_HORN_RELEASE_S });

  const isIncomplete = () => failed.size > 0 || tonesMissing;
  let retrying = false;
  /**
   * Ask again, now and then, for the sounds that did not load: a line or a server that is back brings them.
   */
  async function retryFailed() {
    if (retrying) return;
    retrying = true;
    for (const waitS of AUDIO.retryS) {
      if (!isIncomplete()) break;
      await new Promise((resolve) => setTimeout(resolve, waitS * 1000));
      bringIn(await decodeAll([...failed]));
      if (!tonesMissing) continue;
      await loadTones();
      if (layers && !tonesMissing) Object.assign(layers, motorTones());
    }
    retrying = false;
    if (!isIncomplete()) return;
    const names = [...[...failed].map((clip) => clip.url), ...(tonesMissing ? [manifest.traction_tones] : [])];
    console.error(`${names.length} sound files did not load, and the ride goes on without them: ${names.join(', ')}`);
  }

  return {
    context,
    /** The last node before the speakers, for recording what the sim plays. */
    output,
    /** The three groups of sounds as they reach the mix (the platform after distance and muffling), for recording each on its own (scripts/audio-capture.mjs). */
    buses: { train: trainBus, cab: cabBus, platform: platformPan },
    /** The words of the announcement being said and heard now, or ''. */
    get caption() {
      return speech.captionNow({ platformHeard });
    },
    /** Lines the sim wanted to say but the library has no recordings for. */
    missing: speech.missing,
    /** Say one announcement now, for the check scripts (scripts/speech-mix.mjs). */
    announce: (type, station) => speech.say(type, station),
    /** This frame's station events for trains on the other track (opposite.js), for the check scripts. */
    get oppositeEvents() {
      return opposite.events;
    },
    get running() {
      return context.state === 'running' && layers !== null;
    },
    /** Pause: fade the sound out, then stop the player (firstClick.js holdSound). */
    hold: pausing.hold,
    /** Unpause: start the player again and fade the sound back in. */
    release: pausing.release,
    /** A click or key press: start a player that the browser has stopped, but not a paused one. */
    wake: pausing.wake,
    /** The later sounds are in and playing (loadLater). */
    get laterIn() {
      return laterIn;
    },
    /** Some recordings did not load, or not yet. */
    get incomplete() {
      return isIncomplete();
    },
    /**
     * The ride is over and its results are up: the last announcement is let finish, then the sound fades out over
     * RESULTS_FADE_S and the player stops as for a pause. Leaving the results reloads the page.
     */
    async fadeAfterSpeech() {
      const from = await speech.endsAt();
      gate.gain.setTargetAtTime(0, from, RESULTS_FADE_S / 3);
      setTimeout(pausing.hold, (from - context.currentTime + RESULTS_FADE_S) * 1000);
    },

    /** Fetch the first announcements of the trip now (see createAudio). */
    loadAnnouncements: speech.load,

    /** Fetch the sounds of the ride that the first view did not wait for (LATER_ROLES, isElsewhere), and add them to what plays. */
    async loadLater() {
      onProgress = () => {}; // the loading bar is long gone
      const later = manifest.clips.filter((clip) => comesLater(clip) && (!isWeather(clip) || isWanted(clip)));
      const wheelsComing = decodeAll(later.filter((clip) => clip.role === 'rolling')).then(bringIn); // by themselves: the train may get there soon
      bringIn(await decodeAll(later.filter((clip) => clip.role !== 'rolling')));
      await wheelsComing;
      // Each station recording's swell, one a task, so that the first arrival does not wait for it.
      for (const clip of clips) {
        if (!OTHER_TRAIN_ROLES.has(clip.role) || !clip.buffer) continue;
        swellOf(clip.buffer);
        await new Promise((done) => setTimeout(done, 0));
      }
      laterIn = true;
      if (this.running) [horn, airHorn].forEach((h) => h.recordingsIn());
      retryFailed(); // not waited for
    },

    /** Call from a click or key press: browsers only allow sound after one. */
    async start() {
      await context.resume();
      layers ??= buildLayers();
    },

    /**
     * Apply this frame's cues (from cues.js).
     * @param {object} cues
     * @param {ReturnType<import('./listener.js').createListener>} ear where it is heard from
     * @param {object[]} [nearby] trains on the other track near the player (otherTrains.nearby)
     * @param {(stationName: string) => object | null} [nextTrain] the next train on the other track due at a station (otherTrains.nextArrival)
     * @param {(stationName: string) => object | null} [nextOwnTrack] the next train of another line due there on the player's track (platformTracks.js nextSameWay)
     */
    update(cues, ear, nearby, nextTrain, nextOwnTrack) {
      const now = performance.now();
      if (!this.running) {
        // Waking after a pause takes the browser a few hundredths of a second: a station sound due then
        // waits for it instead of being lost. One older than WAKE_HOLD_MS is left unsaid.
        if (!layers) return;
        while (held.length && now - held[0].atMs >= WAKE_HOLD_MS) held.shift(); // oldest first
        for (const event of cues.events) held.push({ event, atMs: now });
        return;
      }
      updateLayers(cues.levels, ear);
      const trains = (nearby ?? []).map((train) => ({ ...train, ...ear.toTrain(train) }));
      const sinceS = Math.max(context.currentTime - sharesAt, 0); // the first update takes both shares at once
      sharesAt = context.currentTime;
      otherShare = toward(otherShare, cues.levels.otherTrack.shared ? 1 : 0, sinceS / OTHER_WAY_FADE_S);
      shutShare = toward(shutShare, ear.sealed ? 1 : 0, sinceS / PLATFORM_GLIDE_S);
      const shared = otherShare;
      // A station recording of a train has its wheels in it.
      layers.rollingBy.update(trains.map((train) => ({ ...train, otherKind: isOtherKind(train), toStation: platformNear * wheelsToStation(train, cues.levels.platformStation) })), shared, ROLLING_OPEN_SPACES.has(cues.levels.space));
      followStationTrains(trains, shutShare);
      if (held.length) {
        for (const { event, atMs } of held) if (now - atMs < WAKE_HOLD_MS) handle(event, nextTrain, nextOwnTrack);
        held.length = 0;
      }
      for (const event of cues.events) handle(event, nextTrain, nextOwnTrack);
      if (airVent && cues.levels.speedMph > 0 && context.currentTime < airVent.at) {
        if (airVent.source) fadeOutOnce(context, airVent.source, 0.01); // not begun: never heard
        airVent = null;
      }
      for (const event of oppositeCues(opposite, trains, cues.levels.platformStation, arrivalLeadS())) handleOpposite(event, cues.levels.platformStation);
      // After those, so a train that starts in this frame has its recording already.
      const { platformStation } = cues.levels;
      layers.freeway.update(platformStation);
      layers.passing.update(trains.map((train) => ({ ...train, toStation: platformNear * leftToStation(train, platformStation, recorded(train)) })), shared, ear.movingMps);
    },

    /** The trip's weather (weather.js lookOf), for the rain and thunder. */
    setWeather(look) {
      weather.setWeather(look);
      if (look.rain === rain) return;
      rain = look.rain;
      if (laterIn) loadWeather().catch((error) => console.error('The rain and thunder did not load', error));
    },
    /** The cab's wiper starts a wipe. */
    wipe() {
      if (this.running) weather.wipe();
    },
    /** A strike of lightning (lightning.js): its thunder, { near, delayS }. */
    thunder(strike) {
      if (this.running) weather.thunder(strike);
    },

    /** The horn's button, down or up. It comes up in a pause too, when the sound has already stopped. */
    horn(down) {
      if (!down || this.running) horn.press(down);
    },
    /** The air horn's button, down or up, as the horn's. */
    airHorn(down) {
      if (!down || this.running) airHorn.press(down);
    },

    get volume() {
      return volume;
    },
    setVolume(value) {
      volume = Math.min(Math.max(value, 0), 1);
      if (!muted) glide(context, master.gain, volume, 0.05);
    },
    get muted() {
      return muted;
    },
    toggleMute() {
      muted = !muted;
      glide(context, master.gain, muted ? 0 : volume, 0.05);
      return muted;
    },
  };
}

/** A gain and a low-pass into destination, for a sound as far off as the listener is: returns both. */
function farOff(context, destination) {
  const gain = context.createGain();
  const air = context.createBiquadFilter();
  air.type = 'lowpass';
  air.frequency.value = within(air.frequency, CLEAR_HZ);
  gain.connect(air).connect(destination);
  return [gain, air];
}

/** The cab-view balance (AUDIO.cabViewEq) as createBalance takes it: a low shelf, a presence peak and a high shelf. */
function cabViewBalance({ lowShelfHz, lowShelfDb, presenceHz, presenceDb, presenceQ, highShelfHz, highShelfDb, trimDb }) {
  return {
    bands: [
      { type: 'lowshelf', hz: lowShelfHz, db: lowShelfDb },
      { type: 'peaking', hz: presenceHz, db: presenceDb, q: presenceQ },
      { type: 'highshelf', hz: highShelfHz, db: highShelfDb },
    ],
    trimDb,
  };
}

/**
 * A balance that comes and goes (AUDIO.outsideEq): filters and a trim after input, flat until asked.
 * Returns the chain's output and toward(share, seconds), which glides it there: 0 flat, 1 the whole balance.
 * @param {{bands: {type: BiquadFilterType, hz: number, db: number, q?: number}[], trimDb: number}} spec
 */
function createBalance(context, input, { bands, trimDb }) {
  const filters = bands.map(({ type, hz, q }) => {
    const filter = context.createBiquadFilter();
    // Always stereo: the sounds are mono but the other track's trains are panned, and a change while it plays can click.
    filter.channelCount = 2;
    filter.channelCountMode = 'explicit';
    filter.type = type;
    filter.frequency.value = hz;
    if (q) filter.Q.value = q;
    filter.gain.value = 0;
    return filter;
  });
  const trim = context.createGain();
  filters.reduce((node, filter) => node.connect(filter), input).connect(trim);
  return {
    output: trim,
    toward(share, seconds) {
      filters.forEach((filter, i) => glide(context, filter.gain, share * bands[i].db, seconds));
      glide(context, trim.gain, dbToGain(share * trimDb), seconds);
    },
  };
}

const BUTTERWORTH_Q_DB = -3.01; // a high-pass's Q in Web Audio is in decibels: this is 1/sqrt(2), flat to the corner

/** A second-order high-pass into destination; returns its input. */
function highPass(context, hz, destination) {
  const filter = context.createBiquadFilter();
  filter.type = 'highpass';
  filter.frequency.value = hz;
  filter.Q.value = BUTTERWORTH_Q_DB;
  filter.connect(destination);
  return filter;
}

/** A high-pass and a low-pass into destination; returns the input. */
function bandPass(context, [lowHz, highHz], destination) {
  const high = context.createBiquadFilter();
  high.type = 'highpass';
  high.frequency.value = lowHz;
  const low = context.createBiquadFilter();
  low.type = 'lowpass';
  low.frequency.value = highHz;
  high.connect(low).connect(destination);
  return high;
}

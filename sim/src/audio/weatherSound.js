// The weather's sounds, all real recordings (data/audio/extra/library.json, category weather).
//
// The rain is built from layers. Each plays one real recording at a time and every 5 to 10 s crosses over to a random place
// in one of its two, so it never comes round again and single drops stay clear; its level wanders slowly at random:
//   bed       rain all round in the open: small separate drops in Rain, a downpour on hard ground in a Storm
//   roof      rain on the car, heard inside: drops and drips off the roof in Rain, drumming on the metal in a Storm
//   screen    rain driven onto the cab's windscreen; more of it strikes the faster the train goes
//   gust_in   in a Storm, a gale's gusts against the car, heard inside
//   gust_out  in a Storm, blustery wind and rain in the open
//   canopy    rain on a metal roof overhead, for a listener on an open-air platform
//   drip      water dripping and splashing off a roof, at such a platform or through a car's open doors
// Each place has its own mix of them (PLACES), and the mix glides from one to the next. Through glass and the car's body
// the rain outside loses its highs (MUFFLE_HZ). A storm differs from light rain in kind: other recordings for the bed and
// the roof, and gusts that come and go at random.
//
// The thunder comes from the lightning (lightning.js): each strike asks for its clap, near or far, as long after the
// flash as the sound takes to come. Its distance sets how much of the highs the air has taken off (ISO 9613-1 absorbs
// about 20 dB per km at 4 kHz, under 1 dB at 63 Hz), its loudness and where it
// is heard across the stereo picture. Never the same recording twice running. Inside the car only its low roll gets in,
// and it gives way while the train's announcer speaks.
//
// The wiper is played stroke by stroke as weather.js moves the blade (WIPER_STROKES): the rubber's sweep, louder
// and higher as the blade speeds up mid-stroke and soft as it slows to a stop; the thump of the blade turning over at
// each end; now and then in light rain a squeak on glass that is barely wet. Out and back differ, and each stroke takes
// a different recording. Heard in the cab only.
//
// Rain, gusts and thunder are heard only where the train is in the open, and fade in and out at a tunnel's mouth. Nothing
// is asked of the sound in a frame where nothing changes, except a layer's next place and slow wander every few seconds.
import { WIPER_STROKES, wiperAcross } from '../weather.js';
import { dbToGain, fadeOutAndStop, glide, playOnce, startLoop, within } from './layers.js';

const SOUND_MPS = 343;
const OPEN_FADE_S = 1.5; // the rain and thunder come and go over this long at a tunnel's mouth
const PLACE_FADE_S = 0.5; // from one place's mix to the next
const KIND_FADE_S = 2; // from light rain to a storm's, or to none
const SLEEP_S = 12; // a layer silent this long stops, and starts again at a random place when wanted
const STRETCH_S = [5, 10]; // a layer plays on this long from one place in a recording,
const CROSS_S = 0.5; // then crosses over to the next in this time
// The two halves of a crossing, at equal power, as the two places are different noise.
const FADE_IN = Float32Array.from({ length: 33 }, (_, i) => Math.sin((i / 32) * (Math.PI / 2)));
const FADE_OUT = FADE_IN.slice().reverse();
const CROSS_LATE_S = 0.5; // what faded out stops this much later, for a frame that comes late
const ONE_FOR_TWO = Math.SQRT2; // the layers' levels are those of two loops at once (config.js mixDb)
const DRIFT_DB = 2.5; // each layer's level wanders within this of its own, over DRIFT_S at a time
const DRIFT_S = [5, 12];
// A storm's gusts over the gust layers: GUESSES from the gusts in the recordings themselves (BBC 07027049, 07043384).
const GUST = { gapS: [6, 18], riseS: [0.8, 2.2], holdS: [0.3, 1.5], fallS: [2, 5], db: [3, 8] };
// The cab drives into the rain: at SCREEN_FAST_MPH its windscreen is SCREEN_FAST_DB louder, in SPEED_STEPS steps so a
// speed that wobbles asks nothing of the sound. A GUESS: no measurement was found. The roof's rain does not grow with
// speed; at speed the train's own running buries it (research.md, A3).
const SCREEN_FAST_MPH = 70;
const SCREEN_FAST_DB = 6;
const SPEED_STEPS = 12;
const CANOPY_STEPS = 10;
// What reaches the ear of the rain outside: through a car's open doors, or its shut windows and body. GUESSES.
const MUFFLE_HZ = { open: 20000, doors: 5000, sealed: 1200 };
const THUNDER_MUFFLE_HZ = { open: 20000, doors: 4000, sealed: 900 };
const SPEAKING_DB = -9; // thunder under the announcer's words

// Each layer's place in each mix, in dB from its own level (config.js AUDIO.mixDb rain_*); a layer not named is silent.
const PLACES = {
  open: { bed: 0, gust_out: 0 },
  canopy: { canopy: 0, drip: -2, bed: -9, gust_out: -9 }, // under the roof of an open-air platform
  doors: { bed: -4, drip: -6, roof: -17, gust_out: -8 }, // in a car with its doors open: the rain outside
  passenger: { roof: 0, gust_in: 0, bed: -22 },
  cab: { roof: -4, screen: 0, gust_in: -2, bed: -22 },
};
const LAYERS = ['bed', 'roof', 'screen', 'gust_in', 'gust_out', 'canopy', 'drip'];
const KINDED = new Set(['bed', 'roof']); // a recording of its own for light rain and for a storm
const STORM_ONLY = new Set(['gust_in', 'gust_out']);
/** Whether a weather clip can be heard at all in this much rain (0 to 1, a storm): the others are not loaded. */
export function isHeardIn({ role, variant = '' }, rain) {
  if (!(rain > 0)) return false;
  if (rain >= 1) return !variant.endsWith('_light');
  return role !== 'thunder' && !STORM_ONLY.has(variant) && !variant.endsWith('_heavy');
}
const LIGHT_DB = { screen: -3, canopy: -5, drip: -5 }; // the same recordings, quieter in light rain
const MUFFLED = new Set(['bed', 'gust_out']); // the rain outside, heard through the car

// The wiper's strokes as the blade moves: its speed across the pane at STROKE_POINTS moments of each stroke, 0 to 1.
const STROKE_POINTS = 24;
const STROKES = WIPER_STROKES.map(({ startS, endS }, n) => {
  const step = (endS - startS) / STROKE_POINTS;
  const speeds = Array.from({ length: STROKE_POINTS + 1 }, (_, i) => {
    const t = startS + i * step;
    return Math.abs(wiperAcross(Math.min(t + step / 2, endS)) - wiperAcross(Math.max(t - step / 2, startS))) / step;
  });
  const top = Math.max(...speeds);
  return { startS, endS, step, speeds: speeds.map((v) => v / top), back: n === 1 };
});
const SWEEP_RATE = [0.86, 1.1]; // the rubber's pitch, from slow to fastest
const BACK = { rate: 0.95, db: -1.5 }; // the stroke back is a little lower and softer
const STORM_SWEEP_DB = 2; // wetter, heavier on a streaming pane
const SQUEAK_SHARE = 0.3; // of strokes in light rain

/**
 * @param {AudioContext} context
 * @param {AudioNode} destination
 * @param {{role: string, variant?: string, buffer: AudioBuffer, gain: number}[]} clips each at its level (engine.js levelOf)
 * @param {() => number} [random]
 * @param {(heard: object) => Promise<object | null>} [nextThunder] brings the recording that takes the place of a clap
 *   just heard, so that not all of them wait in memory; without it all are kept
 */
export function createWeatherSound(context, destination, clips, random = Math.random, nextThunder = async () => null) {
  const all = [...clips];
  const between = ([low, high]) => low + random() * (high - low);
  const of = (role, variant) => all.filter((clip) => clip.role === role && (variant === undefined || clip.variant === variant));
  const last = new Map(); // the recording each pool played last
  /** One of a pool, never the one it played last while it has another. */
  function pick(role, variant) {
    const pool = of(role, variant);
    const fresh = pool.length > 1 ? pool.filter((clip) => clip !== last.get(`${role}|${variant}`)) : pool;
    const clip = fresh.length ? fresh[Math.floor(random() * fresh.length)] : null;
    if (clip) last.set(`${role}|${variant}`, clip);
    return clip;
  }

  const filter = (type, hz, to) => {
    const node = context.createBiquadFilter();
    node.type = type;
    node.frequency.value = within(node.frequency, hz);
    node.connect(to);
    return node;
  };
  const gainTo = (to, value = 1) => {
    const node = context.createGain();
    node.gain.value = value;
    node.connect(to);
    return node;
  };
  const rainOut = gainTo(destination, 0); // in the open or not
  const muffle = filter('lowpass', MUFFLE_HZ.sealed, rainOut);
  const gustIn = gainTo(rainOut);
  const gustOut = gainTo(muffle);
  const thunderDuck = gainTo(destination);
  const thunderMuffle = filter('lowpass', THUNDER_MUFFLE_HZ.sealed, thunderDuck);
  const thunderOut = gainTo(thunderMuffle, 0);
  const wiperOut = gainTo(destination);

  const layers = LAYERS.map((name) => {
    const to = name === 'gust_in' ? gustIn : name === 'gust_out' ? gustOut : MUFFLED.has(name) ? muffle : rainOut;
    const out = gainTo(to, 0);
    return { name, out, sway: gainTo(out), driftAt: 0, playing: null, variant: null, wanted: 0, quietSince: null };
  });

  let look = { rain: 0 };
  let open = null; // whether the train is in the open air, as last set
  let place = null; // the mix and its steps as last set: 'cab|3|0'
  let speaking = false;
  let inCab = true; // whether the wiper is heard, as last set
  let nextGustAt = Infinity;

  const kind = () => (look.rain > 0 ? (look.rain >= 1 ? 'heavy' : 'light') : null);

  function stopRain(layer, fadeS) {
    if (!layer.playing) return;
    fadeOutAndStop(context, layer.playing.source, layer.playing.level.gain, fadeS);
    layer.playing = null;
  }

  /**
   * Cross a layer over to a random place in one of its recordings, or start it there. What plays loops, so the rain goes on
   * while no frame comes (a hidden tab). The crossing has a gain to itself (cross): nothing else may be asked of a level
   * while a curve runs on it.
   */
  function playOn(layer, now) {
    const list = of('rain', layer.variant);
    if (!list.length) return;
    const clip = list[Math.floor(random() * list.length)];
    const level = gainTo(layer.sway, clip.gain * ONE_FOR_TWO);
    const { source, gain: cross } = startLoop(context, clip.buffer, level);
    const at = context.currentTime; // read after startLoop has set this gain: a curve may not begin before that
    cross.gain.setValueCurveAtTime(FADE_IN, at, CROSS_S);
    source.onended = () => level.disconnect();
    if (layer.playing) {
      layer.playing.cross.gain.setValueCurveAtTime(FADE_OUT, at, CROSS_S);
      layer.playing.source.stop(at + CROSS_S + CROSS_LATE_S);
    }
    layer.playing = { source, cross, level, until: now + between(STRETCH_S) };
  }

  /** How loud a layer is where the listener is, as a gain on its own level: 0 where it is not heard. */
  function wantedOf(layer, placeName, canopy, speedStep) {
    const share = (name) => (PLACES[name][layer.name] === undefined ? 0 : dbToGain(PLACES[name][layer.name]));
    let wanted = placeName === 'outside' ? share('open') * (1 - canopy) + share('canopy') * canopy : share(placeName);
    if (layer.name === 'screen') wanted *= dbToGain((SCREEN_FAST_DB * speedStep) / SPEED_STEPS);
    if (kind() === 'light') wanted *= dbToGain(LIGHT_DB[layer.name] ?? 0);
    return layer.variant ? wanted : 0;
  }

  /** Each layer at its level where the listener is; it plays while it is heard. */
  function mix(placeName, canopy, speedStep, now) {
    const strength = kind();
    for (const layer of layers) {
      const silent = !strength || (STORM_ONLY.has(layer.name) && strength !== 'heavy');
      const variant = silent ? null : KINDED.has(layer.name) ? `${layer.name}_${strength}` : layer.name;
      if (layer.variant !== variant) {
        stopRain(layer, KIND_FADE_S);
        layer.variant = variant;
      }
      const wanted = wantedOf(layer, placeName, canopy, speedStep);
      if (wanted > 0 && !layer.playing) playOn(layer, now);
      if (wanted !== layer.wanted) glide(context, layer.out.gain, wanted, PLACE_FADE_S);
      layer.wanted = wanted;
      layer.quietSince = wanted > 0 ? null : (layer.quietSince ?? now);
    }
  }

  /** Every few seconds: each layer's next place and slow wander, one long silent let go, and a storm's next gust. */
  function wander(now) {
    for (const layer of layers) {
      if (layer.quietSince !== null && now - layer.quietSince > SLEEP_S) stopRain(layer, PLACE_FADE_S);
      if (!layer.playing || !open) continue; // in a tunnel what plays just goes on, unheard
      if (now >= layer.playing.until) playOn(layer, now);
      if (now < layer.driftAt) continue;
      const forS = between(DRIFT_S);
      glide(context, layer.sway.gain, dbToGain((2 * random() - 1) * DRIFT_DB), forS);
      layer.driftAt = now + forS;
    }
    if (kind() !== 'heavy' || !open) {
      nextGustAt = Infinity;
      return;
    }
    if (nextGustAt === Infinity) nextGustAt = now + between(GUST.gapS);
    if (now < nextGustAt) return;
    const [rise, hold, fall] = [between(GUST.riseS), between(GUST.holdS), between(GUST.fallS)];
    const peak = dbToGain(between(GUST.db));
    for (const node of [gustIn, gustOut]) {
      node.gain.setTargetAtTime(peak, now, rise / 3);
      node.gain.setTargetAtTime(1, now + rise + hold, fall / 3);
    }
    nextGustAt = now + rise + hold + fall + between(GUST.gapS);
  }

  /** The rubber's sweep over one stroke: its level and pitch follow the blade's speed. */
  function sweep(clip, wipeAt, { startS, endS, step, speeds, back }) {
    const source = context.createBufferSource();
    source.buffer = clip.buffer; // longer than a stroke, even played fast (cut_weather.py SWEEP_S)
    const level = context.createGain();
    const from = wipeAt + startS;
    const gain = clip.gain * dbToGain((back ? BACK.db : 0) + (kind() === 'heavy' ? STORM_SWEEP_DB : 0));
    const [slow, fast] = SWEEP_RATE.map((rate) => rate * (back ? BACK.rate : 1));
    level.gain.value = 0; // also before `from`: one that starts a sample early must not tick
    level.gain.setValueAtTime(0, from);
    source.playbackRate.setValueAtTime(slow, from);
    speeds.forEach((speed, i) => {
      level.gain.linearRampToValueAtTime(gain * speed, from + i * step);
      source.playbackRate.linearRampToValueAtTime(slow + (fast - slow) * speed, from + i * step);
    });
    source.connect(level).connect(wiperOut);
    source.start(from, random() * Math.max(clip.buffer.duration - (endS - startS), 0));
    source.stop(wipeAt + endS + 0.05);
  }

  /** One stroke of the wiper, for a wipe that set off at wipeAt on the audio clock. */
  function stroke(wipeAt, one) {
    const rubber = pick('wiper', 'sweep');
    if (rubber) sweep(rubber, wipeAt, one);
    const squeak = kind() !== 'heavy' && random() < SQUEAK_SHARE ? pick('wiper', 'squeak') : null;
    if (squeak) {
      const when = wipeAt + one.startS + (one.endS - one.startS) * (0.25 + 0.4 * random());
      playOnce(context, squeak.buffer, wiperOut, { when, gain: squeak.gain * dbToGain(-3 * random()) });
    }
    const turn = pick('wiper', 'turn');
    if (turn) playOnce(context, turn.buffer, wiperOut, { when: wipeAt + one.endS - 0.02, gain: turn.gain * dbToGain((random() - 0.5) * 3), rate: 0.96 + 0.08 * random() });
  }

  return {
    /** The trip's weather (weather.js lookOf): how hard it rains, 1 for a storm. */
    setWeather(next) {
      look = next;
      place = null; // the mix is set again at the next update
    },

    /** Recordings that came in later (engine.js loadLater). */
    add(more) {
      all.push(...more);
      place = null;
    },

    /**
     * Once a frame.
     * @param {boolean} inOpen whether the train is in the open air
     * @param {object} [where]
     * @param {boolean} [where.inside] whether the listener is inside the train
     * @param {boolean} [where.sealed] inside with its doors shut
     * @param {boolean} [where.cab] in the cab
     * @param {number} [where.canopy] on foot under an open-air platform's roof: 1 there, 0 away from it
     * @param {number} [where.speedMph] the train's speed
     * @param {boolean} [where.speaking] whether the train's announcer is speaking
     */
    update(inOpen, { inside = true, sealed = inside, cab = inside, canopy = 0, speedMph = 0, speaking: words = false } = {}) {
      const now = context.currentTime;
      if (inOpen !== open) {
        open = inOpen;
        glide(context, rainOut.gain, open ? 1 : 0, OPEN_FADE_S);
        glide(context, thunderOut.gain, open ? 1 : 0, OPEN_FADE_S);
      }
      if (cab !== inCab) glide(context, wiperOut.gain, cab ? 1 : 0, PLACE_FADE_S);
      inCab = cab;
      if (words !== speaking) glide(context, thunderDuck.gain, words ? dbToGain(SPEAKING_DB) : 1, PLACE_FADE_S);
      speaking = words;
      const placeName = !inside ? 'outside' : !sealed ? 'doors' : cab ? 'cab' : 'passenger';
      const speedStep = cab ? Math.round(Math.min(Math.max(speedMph / SCREEN_FAST_MPH, 0), 1) * SPEED_STEPS) : 0;
      const canopyStep = inside ? 0 : Math.round(Math.min(Math.max(canopy, 0), 1) * CANOPY_STEPS);
      const key = `${placeName}|${speedStep}|${canopyStep}`;
      if (key !== place) {
        if (place?.split('|')[0] !== placeName) {
          const heard = !inside ? 'open' : !sealed ? 'doors' : 'sealed';
          glide(context, muffle.frequency, MUFFLE_HZ[heard], PLACE_FADE_S);
          glide(context, thunderMuffle.frequency, THUNDER_MUFFLE_HZ[heard], PLACE_FADE_S);
        }
        mix(placeName, canopyStep / CANOPY_STEPS, speedStep, now);
        place = key;
      }
      wander(now);
    },

    /**
     * A strike of lightning (lightning.js): its thunder, heard only in the open air.
     * @param {{near: boolean, delayS: number}} strike
     */
    thunder({ near, delayS }) {
      if (!open) return;
      const clip = pick('thunder', near ? 'near' : 'far') ?? pick('thunder', near ? 'far' : 'near') ?? pick('thunder');
      if (!clip) return;
      const distanceM = Math.max(delayS * SOUND_MPS, 100);
      const pan = context.createStereoPanner();
      pan.pan.value = (2 * random() - 1) * 0.6;
      pan.connect(thunderOut);
      const air = filter('lowpass', Math.min(Math.max(2500 * (1000 / distanceM) ** 0.9, 300), 18000), pan);
      const loud = near ? Math.min(Math.max(600 / distanceM, 0.5), 2) : Math.min(Math.max(5000 / distanceM, 0.6), 1.6);
      playOnce(context, clip.buffer, air, { gain: clip.gain * loud, when: context.currentTime + delayS });
      nextThunder(clip).then((next) => {
        const at = all.indexOf(clip);
        if (next && at >= 0) all[at] = next;
      }).catch((error) => console.debug('The next thunder did not load, the last one stays', error));
    },

    /** The cab's wiper sets off on a wipe: its two strokes, as weather.js moves the blade. */
    wipe() {
      const at = context.currentTime;
      if (of('wiper', 'sweep').length || of('wiper', 'turn').length) {
        for (const one of STROKES) stroke(at, one);
        return;
      }
      const clip = pick('wiper'); // a whole wipe in one recording
      if (clip) playOnce(context, clip.buffer, wiperOut, { gain: clip.gain });
    },
  };
}

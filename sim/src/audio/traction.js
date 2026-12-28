// The traction sound: the inverters' switching tones and the motors' whine of a Fleet of the
// Future train, resynthesised as clean tones from measurements of real recordings.
//
// Every real recording of this sound also carries passenger talk, room noise and lossy-codec
// artifacts, so the sim does not play them. pipeline/audio/traction_tones.py measured the
// tones in labelled stretches of real rides (speed and state every 0.1 s, from
// pipeline/audio/label_traction.py) and wrote assets/audio/traction_tones.json:
//   tracks       tones whose frequency and level follow a measured curve against speed: the
//                inverter's steady 1072 Hz from about 1 mph to 22 mph and its harmonics, then the
//                sweep from about 1000 Hz up to 1500 Hz above 22 mph (and back down when braking)
//   motor_lines  tones at a fixed number of Hz per mph: the motors' whine rising with speed,
//                each over the speeds of the ride it was measured in (to 71 mph, from the film's
//                run through the Transbay Tube)
//   cruise_tones steady tones of powered running at speed (1254 Hz, 37 to 51 mph)
// each with its level against the recording's whole level at that speed (rel_db), and
//   ride_level_db  that whole level at each speed up to ride_reference_mph, against the level there
// Here one sine oscillator plays each tone at the measured frequency. Its level is rel_db against
// the sim's own wheel and rail sound at ride_reference_mph, moved by ride_level_db below that
// speed. (The wheel sound itself fades to nothing at a stand. A real car does not, and tones
// that followed the wheels down could not be heard as the train pulled away.) It plays the
// sounds the train is making (power or electric braking), with a slow wander in pitch and level
// as real tones have. Coasting and the friction brakes have no inverter tones (the inverters
// do not switch); the wheel and rail layer carries those.
// The choice of tones is plain arithmetic (no Web Audio), so node can test it.

// Assumptions (not measured): a tone's pitch wanders by up to 0.15 % and its level by up to
// 1 dB, over a few seconds, so the clean tones do not sound fixed like a test signal.
const PITCH_WANDER = 0.0015;
const LEVEL_WANDER_DB = 1;
const WANDER_HZ = [0.13, 0.31]; // slowest and fastest wander rates
const FADE_BANDS = 2; // a track fades in and out over its first and last two half-mph bands
const RANGE_FADE_MPH = 3; // motor lines and cruise tones fade in and out over 3 mph beyond their measured speeds
// A Hann-windowed spectrum bin holds 1/1.5 of a sine's power (the window's noise bandwidth),
// so a tone measured as a bin level is 1.8 dB louder as a whole sine.
const BIN_TO_SINE_DB = 1.8;
const FULL_AT = 0.15; // an effort or brake this large already gives the full sound of that state
const GLIDE_S = 0.06;
// Chosen, not measured: the hum came in within 0.1 s at full level as the brake left 0, so a player tapping the
// first notch switched it on and off. A state now comes and goes over about 0.3 s, and light braking hums less. The rides
// the tones were measured in braked for their stations on automatic, 0.73 (legacy) and 0.9 of full service, so those stay as measured.
const STATE_GLIDE_S = 0.12;
const LIGHT_BRAKE = { effort: 0.2, level: 0.5 }; // the first notch
const BRAKE_FULL_AT = 0.6;

const clamp01 = (x) => Math.min(Math.max(x, 0), 1);

/**
 * How much of each sound the train is making now, 0..1 each.
 * @param {{speedMph: number, power: number, electricBrake: number, frictionBrake?: number}} levels from cues.js
 * @returns {{power: number, coast: number, brake: number}}
 */
export function soundMix({ speedMph, power, electricBrake, frictionBrake = 0 }) {
  const moving = speedMph > 0.2;
  const powering = clamp01(power / FULL_AT);
  // Only the electric brake switches the inverters; the friction brakes are silent here.
  const braking = moving ? clamp01(electricBrake / FULL_AT) : 0;
  // By the whole braking, so a stop keeps its hum as the friction brakes take over: the measured levels hold that fade.
  const firmness = clamp01((electricBrake + frictionBrake - LIGHT_BRAKE.effort) / (BRAKE_FULL_AT - LIGHT_BRAKE.effort));
  const brake = braking * (LIGHT_BRAKE.level + (1 - LIGHT_BRAKE.level) * firmness);
  return { power: powering, coast: moving ? 1 - Math.max(powering, braking) : 0, brake };
}

/**
 * The tones of one state at a speed: [{key, hz, relDb}], each key stable so one oscillator
 * keeps playing the same tone as the speed changes.
 * @param {object} measured traction_tones.json states[state]
 * @param {number} bandMph traction_tones.json band_mph
 * @param {number} mph
 * @param {string} state 'power' | 'brake'
 */
export function tonesAt(measured, bandMph, mph, state) {
  const out = [];
  const band = mph / bandMph;
  measured.tracks.forEach((track, i) => {
    const x = band - track.first_band;
    const last = track.hz.length - 1;
    if (x < 0 || x > last) return;
    const k = Math.min(Math.floor(x), last - 1);
    const f = x - k;
    const at = (list) => list[k] + (list[k + 1] - list[k]) * f;
    const fade = clamp01(Math.min(x, last - x) / FADE_BANDS);
    out.push({ key: `${state}:track${i}`, hz: at(track.hz), relDb: at(track.rel_db) + 20 * Math.log10(Math.max(fade, 1e-4)) });
  });
  (measured.motor_lines ?? []).forEach((line, i) => {
    const fade = withinRange(mph, line.from_mph, line.to_mph);
    if (fade > 0) out.push({ key: `${state}:motor${i}`, hz: line.hz_per_mph * mph, relDb: line.rel_db + 20 * Math.log10(fade) });
  });
  (measured.cruise_tones ?? []).forEach((tone, i) => {
    const fade = withinRange(mph, measured.cruise_from_mph, tone.to_mph);
    if (fade > 0) out.push({ key: `${state}:cruise${i}`, hz: tone.hz, relDb: tone.rel_db + 20 * Math.log10(fade) });
  });
  return out;
}

/**
 * The real rides' whole level at a speed against their level at the map's ride_reference_mph (dB).
 * @param {{ride_level_db?: number[]}} measured traction_tones.json states[state]
 */
export function rideLevelDb(measured, bandMph, mph) {
  const list = measured.ride_level_db;
  if (!list?.length) return 0;
  const x = Math.min(Math.max(mph / bandMph, 0), list.length - 1);
  const k = Math.min(Math.floor(x), list.length - 2);
  return list[k] + (list[k + 1] - list[k]) * (x - k);
}

/** 1 inside [from, to], fading to 0 over RANGE_FADE_MPH beyond either end. */
const withinRange = (mph, from, to) => clamp01((mph - from + RANGE_FADE_MPH) / RANGE_FADE_MPH) * clamp01((to + RANGE_FADE_MPH - mph) / RANGE_FADE_MPH);

/** Every tone key a tone map can produce, for building the oscillators once. */
export function toneKeys(map) {
  return Object.entries(map.states).flatMap(([state, m]) => [
    ...m.tracks.map((_, i) => `${state}:track${i}`),
    ...(m.motor_lines ?? []).map((_, i) => `${state}:motor${i}`),
    ...(m.cruise_tones ?? []).map((_, i) => `${state}:cruise${i}`),
  ]);
}

/**
 * Plays the measured tones into a destination.
 * @param {AudioContext} context
 * @param {object} map traction_tones.json
 * @param {number} mixDb the traction tones' place in the mix (AUDIO.mixDb.traction)
 * @param {AudioNode} destination
 */
export function createTractionPlayer(context, map, mixDb, destination) {
  const voices = new Map(
    toneKeys(map).map((key, i) => {
      const oscillator = context.createOscillator();
      const gain = context.createGain();
      gain.gain.value = 0;
      oscillator.connect(gain).connect(destination);
      oscillator.start();
      // Each tone wanders at its own rate and phase.
      const rate = WANDER_HZ[0] + (WANDER_HZ[1] - WANDER_HZ[0]) * ((i * 0.618) % 1);
      return [key, { oscillator, gain, rate, phase: i * 2.4 }];
    }),
  );
  let level = 0;
  const heard = { power: 0, brake: 0 }; // each state's level, on its way to soundMix's
  let last = context.currentTime;

  return {
    size: voices.size,
    /** 0..1, how much traction sound is playing. */
    get level() {
      return level;
    },

    /**
     * @param {{speedMph: number, power: number, electricBrake: number}} levels from cues.js
     * @param {(mph: number) => number} wheelsDb the level of the wheel and rail sound at a speed
     *   (dBFS RMS): at speed, the whole sound the measured tone levels are relative to
     * @param {number} [share] 0..1, how much of what the listener hears is a car with these motors
     */
    update(levels, wheelsDb, share = 1) {
      const mix = soundMix(levels);
      const referenceDb = wheelsDb(Math.max(levels.speedMph, map.ride_reference_mph ?? 0)) + mixDb;
      const now = context.currentTime;
      const step = 1 - Math.exp(-(now - last) / STATE_GLIDE_S);
      last = now;
      for (const state of Object.keys(heard)) heard[state] += (mix[state] - heard[state]) * step;
      const playing = new Map();
      for (const state of Object.keys(map.states)) {
        if (!(heard[state] > 0.001)) continue;
        const levelDb = referenceDb + rideLevelDb(map.states[state], map.band_mph, levels.speedMph);
        for (const tone of tonesAt(map.states[state], map.band_mph, levels.speedMph, state)) playing.set(tone.key, { ...tone, levelDb, weight: heard[state] * share });
      }
      level = Math.max(heard.power, heard.brake) * share;
      for (const [key, voice] of voices) {
        const tone = playing.get(key);
        if (!tone) {
          voice.gain.gain.setTargetAtTime(0, now, GLIDE_S);
          continue;
        }
        const wander = Math.sin(2 * Math.PI * voice.rate * now + voice.phase);
        const db = tone.levelDb + tone.relDb + BIN_TO_SINE_DB + LEVEL_WANDER_DB * wander;
        voice.oscillator.frequency.setTargetAtTime(tone.hz * (1 + PITCH_WANDER * wander), now, GLIDE_S);
        voice.gain.gain.setTargetAtTime(Math.SQRT2 * 10 ** (db / 20) * tone.weight, now, GLIDE_S);
      }
    },
  };
}

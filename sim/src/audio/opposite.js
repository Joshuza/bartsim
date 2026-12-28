// The station sounds of the trains on the other track (those going the other way
// from the player's), heard while the player's train is near the same station.
//
// A station sounds for every train that uses it, not only the player's. So when an
// opposite train comes into the station the player can hear (cues.js levels.platformStation),
// the same sequence plays for it as for the player's train, from its own platform:
//   approaching   that platform's voice (platforms.js): "Ten-car, Red-Line Millbrae train now approaching, platform-1."
//   arrival       a real recording of a Fleet of the Future train braking into a station,
//                 heard on the platform, started so the recorded train stops when this one does, and
//                 as loud as this one is near the listener (stationTrainLevel, engine.js followStationTrains)
//   doors open    the doors, and "... train now boarding, platform-1."
//   doors close   the chime as its doors close at the end of its stand
//   departure     a real recording of a train leaving a platform, from its first movement
// The platform lines are the Lucent engine's renders (announcements.js), with the train's real
// line, destination and length from the timetable (assets/sf/other_trains_*.json). While the
// player's doors are open, the platform also gives the next train's arrival time (nextTrainCue).
//
// The timing uses what otherTrains.js lists for each nearby train (`nearby`): standing at a
// station (stationName, stoodS, standLeftS) or moving toward its next stop (nextStop.toStopM, and nextStop.inS seconds).
// No Web Audio here, so node can test it; engine.js plays the events.
import { AUDIO, STOP } from '../config.js';
import { doorsOpenAt } from '../otherTrainsSchedule.js';
import { MAX_ARRIVAL_MINUTES } from './announcements.js';
import { oppositeDirection } from './platforms.js';

// Within this far before a stop the station's own sounds stand for the train (leftToStation).
export const STATION_ZONE_M = 300;

export function createOppositeCues() {
  return {
    trains: new Map(), // id -> { standing, open, station, line, destination, said: Set of keys }
    /** @type {{type: string, train: object, stopInS?: number, endWithinS?: number}[]} refilled every frame */
    events: [],
  };
}

const AT_MARK_M = 0.5; // a train this near its mark is still stopping, though otherTrains.js calls that stop its last one

const SWELL_STEP_S = 1; // a recording's own swell, a second a step: what is quicker is the train's own sound
const SWELL_FLOOR = 10 ** (-30 / 20); // a recording's quiet start is not lifted by more than 30 dB
const SWELL_STRIDE = 16; // every 16th sample is enough for a second's level, and is quicker (engine.js loadLater)

/**
 * The swell a station recording has of its own: each second's level against its loudest, 0 to 1. The recorder
 * stood at one spot of a platform, so a recording swells as its train came up to that spot, wherever the train of the
 * game is drawn (stationTrainLevel).
 * @param {Float32Array} samples
 * @param {number} sampleRate
 * @returns {{stepS: number, levels: Float32Array}}
 */
export function recordedSwell(samples, sampleRate) {
  const n = Math.max(Math.round(SWELL_STEP_S * sampleRate), 1);
  const levels = new Float32Array(Math.max(Math.ceil(samples.length / n), 1));
  for (let k = 0; k < levels.length; k++) {
    let [energy, count] = [0, 0];
    const end = Math.min((k + 1) * n, samples.length);
    for (let i = k * n; i < end; i += SWELL_STRIDE, count++) energy += samples[i] * samples[i];
    levels[k] = Math.sqrt(energy / Math.max(count, 1));
  }
  const loudest = Math.max(...levels) || 1;
  for (let k = 0; k < levels.length; k++) levels[k] /= loudest;
  return { stepS: SWELL_STEP_S, levels };
}

/**
 * How loud a station recording of a train on the other track plays, 0 to 1: the recording's own swell taken out and the
 * distance from the listener to that train as drawn put in (listener.js toTrain), never louder than as recorded. Played
 * as recorded it came in from nothing and stood flat at full level while the train was still 150 to 600 m off;
 * had made it so to keep an arrival full on the platform, where a train going by close is still at full level. No
 * wall is taken off: it is heard only near the platform, and some stations whose other track is across the platform
 * have it marked as apart (Powell Street), which took 9 dB off a train going by 12 m from a listener there.
 * @param {{stepS: number, levels: Float32Array}} swell from recordedSwell
 * @param {number} atS where in the recording it is
 * @param {number} heardLevel how loud the train is at the listener by its distance (toTrain level), 0 to 1
 */
export function stationTrainLevel(swell, atS, heardLevel) {
  const last = swell.levels.length - 1;
  const at = Math.min(Math.max(atS / swell.stepS, 0), last);
  const k = Math.min(Math.floor(at), Math.max(last - 1, 0));
  const level = swell.levels[k] + (swell.levels[Math.min(k + 1, last)] - swell.levels[k]) * (at - k);
  return Math.min(heardLevel / Math.max(level, SWELL_FLOOR), 1);
}

/**
 * How far the sounds of the station the player hears stand for a nearby train, 0 to 1, so that its rush (passing.js) is not
 * played as well: all the way as it comes in and stands, and as it leaves for as long as its recording plays. A train that
 * had left before the player came has none, and went by with its wheels alone, 10 dB too quiet.
 * @param {object} train one of otherTrains.nearby
 * @param {string | null} heardStation
 * @param {number} recorded how far a recording of this train is playing, 0 to 1 (engine.js)
 */
export function leftToStation(train, heardStation, recorded) {
  if (!heardStation) return 0;
  if (train.standing) return train.stationName === heardStation ? 1 : 0;
  if (train.nextStop?.name === heardStation && train.nextStop.toStopM < STATION_ZONE_M) return 1;
  if (train.lastStop?.name !== heardStation) return 0;
  return train.lastStop.sinceStopM < AT_MARK_M ? 1 : recorded;
}

/**
 * This frame's station events for the opposite trains. Changes state in place.
 * @param {ReturnType<typeof createOppositeCues>} state
 * @param {object[] | undefined} nearby otherTrains.nearby
 * @param {string | null} heardStation the station whose platform the player hears, or null
 * @param {number} arrivalLeadS seconds from the start of the arrival recording to its stop
 */
export function oppositeCues(state, nearby, heardStation, arrivalLeadS) {
  state.events.length = 0;
  const present = new Set();
  for (const train of nearby ?? []) {
    present.add(train.id);
    const known = state.trains.get(train.id);
    const open = doorsOpenAt(train);
    const record = known ?? { standing: train.standing, open, line: train.line, destination: train.destination, said: new Set() };
    state.trains.set(train.id, record);
    const station = train.standing ? train.stationName : train.nextStop?.name;
    const once = (what, type, extra = {}) => {
      const key = `${what}:${station}`;
      if (record.said.has(key)) return;
      record.said.add(key);
      state.events.push({ type, train, ...extra });
    };

    if (station === heardStation && heardStation) {
      if (!train.standing && train.speedMps > 0) {
        const toPlatform = train.nextStop.toStopM - train.lengthM; // a full train fills the platform
        const approaching = toPlatform <= AUDIO.platformApproachM;
        if (toPlatform > 0 && approaching) once('approaching', 'opposite_approaching');
        const stopInS = train.nextStop.inS;
        if (stopInS <= arrivalLeadS) once('arrival', 'opposite_arrival', { stopInS });
      }
      // Only doors seen opening are heard, not those of a train first met with them open.
      if (open && known && !known.open) {
        once('doors', 'opposite_doors_open');
        // Behind other lines it could start 14 s late and end once this train's doors were shutting.
        once('boarding', 'opposite_now_boarding', { endWithinS: train.standLeftS - (train.doorTimes ?? STOP).doorCloseS });
      }
      if (train.standing && train.standLeftS <= (train.doorTimes ?? STOP).doorCloseS) once('chime', 'opposite_door_chime');
    }
    if (known?.standing && !train.standing && train.lastStop?.name === heardStation && heardStation) {
      state.events.push({ type: 'opposite_departure', train });
    }
    record.standing = train.standing;
    record.station = station;
    record.open = open;
  }
  for (const id of state.trains.keys()) if (!present.has(id)) state.trains.delete(id);
  return state.events;
}

/**
 * Whether the next train due at a station has been called "now approaching" there: its arrival time would come after
 * that line, "in 1 minute" 10 to 34 s later. A train that ends its run there is called too, but the next one due
 * is then another behind it, whose arrival time is still news.
 * @param {ReturnType<typeof createOppositeCues>} state
 * @param {string | undefined} stationName
 * @param {{line: string, destination: string}} next from otherTrains.nextArrival
 */
export function calledIn(state, stationName, next) {
  return [...state.trains.values()].some(({ standing, station, said, line, destination }) => !standing && station === stationName
    && said.has(`approaching:${stationName}`) && line === next.line && destination === next.destination);
}

/**
 * A train on the other track as the announcements describe it: its length, line colour
 * ("Yellow-S" in the timetable is the Yellow Line), destination, and BART's direction, the
 * opposite of the player's.
 * @param {{cars: number, line: string, destination: string}} train from otherTrains.nearby or nextArrival
 * @param {'north' | 'south'} playerDirection
 */
export function oppositeService(train, playerDirection) {
  return { cars: train.cars, line: String(train.line).split('-')[0], destination: train.destination, direction: oppositeDirection(playerDirection) };
}

/**
 * The platform's arrival-time line for the next train on the other track, as heard while the
 * player's doors stand open: "Eight-car, Yellow-Line Train for San-Francisco airport in 4
 * minute." With ownTrack, for the next train of another line due on the player's own track,
 * said on the player's own platform. Null when none is due within MAX_ARRIVAL_MINUTES,
 * or one is already in (the approaching and boarding lines cover that).
 * @param {{cars: number, line: string, destination: string, inS: number} | null | undefined} next from otherTrains.nextArrival, or platformTracks.js nextSameWay
 * @param {'north' | 'south'} playerDirection
 * @param {boolean} [ownTrack]
 * @returns {{type: string, service: object} | null}
 */
export function nextTrainCue(next, playerDirection, ownTrack = false) {
  if (!next) return null;
  const minutes = Math.round(next.inS / 60);
  if (minutes < 1 || minutes > MAX_ARRIVAL_MINUTES) return null;
  const service = oppositeService(next, playerDirection);
  return { type: 'opposite_arrives_in', service: { ...service, direction: ownTrack ? playerDirection : service.direction, minutes } };
}

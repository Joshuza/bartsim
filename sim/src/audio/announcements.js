// What the announcements say, and who says them.
//
// On the platform, BART's George and Gracie announce when a train is due, approaching and
// boarding. They are the Lucent Articulator 4.0 text-to-speech engine (George is Lucent's
// "John", Gracie its "Grace"), and every line is a whole sentence rendered offline by that
// engine (pipeline/render_announcements.py). Which of them speaks, and the platform number,
// depend on the station and the direction (platforms.js). Their text follows the spelling BART
// enthusiasts worked out for this engine ("Ten-car, Yellow-Line San-Francisco airport train now
// approaching, platform-2.").
//
// In the train, the Fleet of the Future's own announcer says the next station, now boarding,
// the doors closing and so on, in the files the real trains play (pipeline/audio/train_lines.py).
//
// Every line is played as one whole recording, found in the manifest
// (assets/audio/manifest.json) by its voice and words. A line with no recording is listed in
// engine.missing while the sim runs, and test/announcements.test.js fails if any line on any
// route lacks one. No Web Audio here, so node can test it.
import { platformAt } from './platforms.js';

const NUMBER_WORDS = ['zero', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten'];
const ORDINAL_WORDS = { '16th': 'sixteenth', '24th': 'twenty fourth', '12th': 'twelfth', '19th': 'nineteenth' };

/** Lowercase words without punctuation, numbers spelled out: "16th Street / Mission" -> "sixteenth street mission". */
export function normalizeWords(text) {
  return String(text)
    .toLowerCase()
    .replace(/[^a-z0-9\s]/g, ' ')
    .split(/\s+/)
    .filter(Boolean)
    .map((word) => ORDINAL_WORDS[word] ?? NUMBER_WORDS[Number(word)] ?? word)
    .join(' ');
}

/** Arrival-time lines are said from 1 minute up to this many. */
export const MAX_ARRIVAL_MINUTES = 20;

const CAR_WORDS = { 3: 'Three', 4: 'Four', 5: 'Five', 6: 'Six', 7: 'Seven', 8: 'Eight', 9: 'Nine', 10: 'Ten' };
// How George and Gracie are made to say a destination, as BART enthusiasts write it for
// this engine. The keys are BART's timetable names.
const PLATFORM_DESTINATION = {
  'SFO Airport': 'San-Francisco airport',
  'Pittsburg / Bay Point': 'Pittsburg-Bay Point',
  'Dublin / Pleasanton': 'Dublin-Pleasanton',
  'Berryessa / North San Jose': 'Berryessa',
};
// How the train's announcer names a station and a destination.
const TRAIN_STATION = {
  '12th Street / Oakland City Center': '12th Street Oakland City Center',
  'Civic Center / UN Plaza': 'Civic Center UN Plaza',
  '16th Street / Mission': '16th Street Mission',
  '24th Street / Mission': '24th Street Mission',
};
// The train names the airport in full: "This is a Yellow Line train to San Francisco International
// Airport" in BHF's rides of December 2025.
const TRAIN_DESTINATION = { 'SFO Airport': 'San Francisco International Airport' };
// The station a destination is. A train ending its run there is not announced on its platform.
const DESTINATION_STATION = { 'SFO Airport': 'San Francisco International Airport' };

/**
 * @typedef {{cars: number, destination: string, line: string, direction: 'north' | 'south', minutes?: number}} Service
 *   a train: its length, where it is going (BART's timetable name), its line colour ("Red"),
 *   BART's direction, and for an arrival-time line the minutes until it arrives
 * @typedef {{voice: 'george' | 'gracie' | 'train', text: string, where: 'cab' | 'platform'}} Announcement
 */

/** "Eight-car, Red-Line" */
const trainWords = (service) => `${CAR_WORDS[service.cars] ?? service.cars}-car, ${service.line}-Line`;

/** What the platform's voice says about a train, or null where it says nothing. */
function platformText(type, station, service) {
  const here = station && platformAt(station.name, service.direction);
  if (!here) return null;
  // George and Gracie call a train by where it is going, so a train that ends its run
  // here is not announced to the people waiting for one.
  if (station.name === (DESTINATION_STATION[service.destination] ?? service.destination)) return null;
  const destination = PLATFORM_DESTINATION[service.destination] ?? service.destination;
  let text;
  if (type.endsWith('approaching')) text = `${trainWords(service)} ${destination} train now approaching, platform-${here.platform}.`;
  else if (type.endsWith('now_boarding')) text = `${trainWords(service)} ${destination} train now boarding, platform-${here.platform}.`;
  else if (type === 'platform_stand_back') text = 'Please stand behind the yellow safety strip.';
  else if (type === 'opposite_arrives_in') {
    const { minutes } = service;
    if (!(minutes >= 1 && minutes <= MAX_ARRIVAL_MINUTES)) return null;
    text = `${trainWords(service)} Train for ${destination} in ${minutes} minute.`; // no plural after any number, as BART's voices say it
  }
  return text ? { voice: here.voice, text, where: 'platform' } : null;
}

/**
 * Whether the platform asks people to stand back at this stop: BART repeats its safety messages between trains, here at
 * every fourth stop. BART's own recordings of them are not free to use, so George or Gracie says the shortest.
 */
export const asksToStandBack = (stations, station) => stations.indexOf(station) % 4 === 2;

/** What the train's own announcer says, or null for an event it has no line for. */
function trainText(type, station, service) {
  const name = station ? TRAIN_STATION[station.name] ?? station.name : '';
  const destination = TRAIN_DESTINATION[service.destination] ?? service.destination;
  const texts = {
    train_welcome: 'Welcome aboard.',
    train_next_station: `The next station is ${name}.`,
    train_arriving: `Arriving at ${name}.`,
    train_now_boarding: `Now boarding at ${name}. This is a ${service.line} Line train to ${destination}.`,
    train_doors_closing: 'The doors are closing. Please stand clear of the doors.',
    train_end_of_line: 'Attention, end of line. All passengers must exit the train.',
    train_last_stop: 'This is the last stop. Please remember to take your belongings when exiting the train.',
  };
  return texts[type] ? { voice: 'train', text: texts[type], where: 'cab' } : null;
}

/**
 * The announcement for a sound event, or null when the event is not one, or when no
 * announcement is made there (a train ending its run, a station with no platform voice).
 * @param {string} type event type from cues.js or opposite.js
 * @param {{name: string} | null | undefined} station
 * @param {Service} service
 * @returns {Announcement | null}
 */
export function announcementFor(type, station, service) {
  return type.startsWith('train_') ? trainText(type, station, service) : platformText(type, station, service);
}

/** A recording's words for the caption: as they are said, without the hyphens written for the Lucent engine. */
export const captionOf = ({ says, words }) =>
  (says ?? words)
    .replace(/-Line Train\b/, ' Line train')
    .replace(/-Line\b/, ' Line')
    .replace(/\bplatform-(?=\d)/, 'platform ')
    .replace('San-Francisco airport', 'San Francisco Airport');

/** How the manifest finds the recording of a line: its voice and its words. */
export const renderKey = ({ voice, text }) => `${voice}|${normalizeWords(text)}`;

/**
 * Every announcement a run along these stations can make, as cues.js fires them: on the
 * way to each station after the first, "the next station", "arriving" and the platform's
 * "now approaching"; at each station between the ends, both "now boarding" lines; and
 * once per run the welcome, the doors closing, the end of the line and the last stop. A trip may start
 * at any station, so every station but the line's first counts as a stop.
 * @param {{name: string}[]} stations in the order the train calls at them
 * @param {Service} service
 * @returns {Announcement[]}
 */
export function announcementsAlong(stations, service) {
  const events = ['train_welcome', 'train_doors_closing', 'train_end_of_line', 'train_last_stop'].map((type) => [type, null]);
  stations.forEach((station, i) => {
    if (i > 0) events.push(...['train_next_station', 'train_arriving', 'platform_approaching'].map((type) => [type, station]));
    if (i > 0 && i < stations.length - 1) events.push(...['train_now_boarding', 'platform_now_boarding', 'platform_stand_back'].map((type) => [type, station]));
  });
  return events.map(([type, station]) => announcementFor(type, station, service)).filter(Boolean);
}

/**
 * Every announcement a train on the other track can make at these stations: approaching,
 * boarding, and its arrival time from 1 minute up to MAX_ARRIVAL_MINUTES.
 * @param {{name: string}[]} stations
 * @param {Service} service
 * @returns {Announcement[]}
 */
export function oppositeAnnouncementsAt(stations, service) {
  const minutes = Array.from({ length: MAX_ARRIVAL_MINUTES }, (_, i) => i + 1);
  return stations.flatMap((station) => [
    announcementFor('opposite_approaching', station, service),
    announcementFor('opposite_now_boarding', station, service),
    ...minutes.map((m) => announcementFor('opposite_arrives_in', station, { ...service, minutes: m })),
  ]).filter(Boolean);
}

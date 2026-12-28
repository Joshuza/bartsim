// What BART's red LED platform signs say, as dots: the words for each page, which page shows when,
// and the dot letters to set them in. Plain arithmetic, so node tests it (test/platformSigns.test.js);
// platformSigns.js puts the dots on the station models.
//
// One board is for one platform. Its pages, as photographed:
// - Arrivals, in small letters: up to two destinations a page, each its name flush left and its minutes flush right
//   over its length and line, "OAK/BERRYESSA 1,20 MIN" / "6-CAR, OR LINE" / "SF/SFO/MILL   4,24 MIN" / "8-CAR, RD LINE"
//   (12th Street, February 2026, youtu.be/kVvuYFA3Uus at 0:12; Downtown Berkeley the day before, youtu.be/lg-DoP68qI4).
//   One destination fills the top half and leaves the bottom dark: "RICHMOND      1,14 MIN" over "5-CAR,OR LINE" (a
//   photo of Platform 1 at Downtown Berkeley, December 2026). A third destination waits for the next page (Civic Center,
//   March 2021, youtu.be/UKNuRf10YCY at 1:49 and 1:57). The two times are split by a comma with no space: "There
//   isn't enough room on the signs to spell out 9 minutes, 14 minutes" (bart.gov/node/16811, 2008). The comma takes a
//   whole letter's room but two dots of ink and hangs below the line, and the small 1 is a bare stem with a flag, so
//   "OAK/BERRYESSA15,34 MIN" fills its 22 letters with no space and still reads apart (the same three frames).
// - One train, centred: its destination large on one or two lines over its length and line, small.
//   "SF/SFO AIRPORT/ MILLBRAE" over "6-CAR, RD LINE" (12th Street, August 2025), "OAK AIRPORT /
//   DUBLIN" over "6-CAR, BL LINE" (Civic Center, January 2026), "SFO AIRPORT" over "9-CAR, YL LINE"
//   (South San Francisco, August 2026).
// - The time, "TIME 7:42 PM", on a platform with no train to announce (North Berkeley, January 2026).
// - At SFO's stub end, where every train stands before it goes back, the boarding train's page gives the time it leaves:
//   "MILLBRAE / CALTRAIN" over "ETD: 2:49 PM", the board beside it "TIME 2:48 PM" (BART's Cab Cam film of the Red Line,
//   youtu.be/75uZBphGvhE at 06:44, and a photo posted on Reddit). The line's other
//   ends keep length and line: Millbrae's standing train has "10-CAR, RD LINE" (August 2026).
// "Train arrival information is now displayed as every-other-message all the time" (bart.gov/node/22581,
// 2015). A train's own page is not in that turn: it shows all the while the train pulls in and stands there. "A flashing
// electronic overhead sign displays the train destination" as the train pulls in (BART Basics, bart.gov, 2023), and
// in every photo above the large page is on the board of the track with a train coming in or boarding, while the
// board beside it shows a list or the time. Which places a destination is announced with
// depends on the station: the stop headsigns of BART's GTFS feed say "SFO / SF / Richmond" at Millbrae
// and SFO, "San Francisco / Richmond" from San Bruno to Colma and "Richmond" from there on, and the photos agree.
// The flashing, measured frame by frame. While a train comes in, a letter board's whole page is lit 2.0 s and dark
// 0.5 s, evenly: Balboa Park, July 2024 (youtu.be/lyFABzAogBw, 0:00 to 0:25), and before it Montgomery, June 2012
// (youtu.be/CeMznqlDInQ, 0:01 to 0:36), SFO Airport and Daly City trains, May 2011 (youtu.be/YkEnRkRbovQ). Civic Center's
// in July 2025 is lit 1.3 s and dark 1.3 s (youtu.be/mo8zN-SY69w, 1:01 to 1:40 and 2:57 to 3:11). A colour screen's name goes
// out for 1 s in every 3, the line's bar staying lit: 24th St Mission, July 2025 (the same film, 9:24 to 9:31). The films'
// boards stand still from about when the doors open; ours from when the train is at rest. A board at Montgomery in 2022 did
// not flash (youtu.be/RQZ6SA3ktCQ, 6:07 to 6:49), but BART's guide of May 2026 still has it: "Message
// signs on the platform level flash the destination of arriving trains" (Accessibility Guide,
// bart.gov/sites/default/files/2026-05/FINAL-Accessibility%20guide-May%202026.pdf).
// A list or clock page shows about 6 s: 12th Street's list from 0:12.5 to 0:16.5, its clock 0:18.5 to 0:22.5 and the list
// again 0:24.5 to 0:28.5 (the film above, read every 2 s). The board there puts the clock between the lists even with
// trains due; ours keeps it for when none is.
// ASSUMED: "ARRIVING" for a train under a minute out, "LEAVING" for one at the platform (BART's real-time
// feed, which drives the signs, says "Leaving": api.bart.gov/docs/overview/glossary.aspx), and the safety message's 4 s a page.

// The dots are measured on the photos: the lit panel is about 3.4 times as wide as it is high, a small line
// holds 22 letters, and a large letter is 1.5 times as high as a small one.
export const SIGN = {
  cols: 136, // dots across
  rows: 40, // dots down
  smallChars: 22, // letters on a small line: 5 x 7 dots, 6 apart
  bigChars: 15, // letters on a large line: 7 x 11 dots, 9 apart ("SF/SFO AIRPORT/" fills one)
  pageS: 4, // ASSUMED: seconds a page shows that gives no time of its own: the safety message's, the colour screens'
  listS: 6, // seconds a list or clock page shows (12th Street, February 2026)
  arrivingS: 60, // under this many seconds out a train is ARRIVING
  maxMinutes: 99, // a time past this is left off
  // The train behind the player's on its own track comes this much later: every Red, Green and
  // Blue train in BART's midday timetable runs 20 minutes behind the last (assets/sf/other_trains_*.json, from GTFS).
  headwayS: 20 * 60,
};
const SMALL = { width: 5, height: 7, pitch: 6 };
const BIG = { width: 7, height: 11, pitch: 9 };
const LEFT = 2; // dots before a small line that starts at the left
// The top of each line, by how many large lines a page has. A list's lines stand 8 dots apart in a destination's pair
// and 10 between pairs, as measured on 12th Street's and Downtown Berkeley's boards (February 2026).
const TOPS = { 0: [3, 11, 21, 29], 1: [8, 27], 2: [2, 15, 30] };
const THREE_SMALL = [3, 16, 29]; // a page of three small lines, as the safety message is set

// The safety message between the train times, small and from the left over three lines, as on the photo of the
// Platform 1 board at Downtown Berkeley:
// "FOR YOUR SAFETY, STAY / OFF THE YELLOW TILES / ON THE EDGE OF THE". Its lower lines are caught half drawn there, so it
// moves up a line at a time. ASSUMED: it ends "PLATFORM", on the next page with the next line. No film or BART page
// found gives the end; bart.gov/safety asks riders to "stay behind the yellow platform edge detection tiles".
const SAFETY = ['FOR YOUR SAFETY, STAY', 'OFF THE YELLOW TILES', 'ON THE EDGE OF THE', 'PLATFORM'];
const SAFETY_PAGES = [SAFETY.slice(0, 3), SAFETY.slice(1, 4)].map((lines) => ({ lines, big: 0, tops: THREE_SMALL }));

/** Whether the player's train stands at a station as its last stop, its doors open. */
const endsAt = (run, station) => run.phase === 'finished' && run.doors === 'open' && run.target - 1 === station;

/**
 * The trains on the player's own track due at one of the trip's stations: the next two, a headway
 * apart. Ahead of the player those are the trains running in front of it until the player's own train
 * is the next one; while it stands there, it and the one a headway behind it.
 * @param {{phase: string, target: number, clock: number}} run
 * @param {{arriveS: number | null, departS: number | null}[]} table the run's timetable (ui/timetable.js)
 * @param {number | null} delayS how late the player's train runs (delaySeconds)
 * @param {number} station index into the trip's stations, or -1 for a station off the trip
 * @param {number | undefined} leftAtS run.clock when the player's train left it, if it has
 * @param {{ahead?: number, behind?: number, aheadCars?: number[], behindCars?: number[]}} [around] how many
 *   trains of its line BART runs in front of the player's that day and behind it, and their cars, nearest first
 *   (otherTrainsSchedule.js ownLineAround); none past them is listed, so the boards show no train before the
 *   day's first or after its last
 * @returns {{inS: number, standing?: boolean, stopped?: boolean, comes?: boolean, cars?: number}[]} at most two, the soonest first;
 *   stopped on a train at rest that is not LEAVING: before its doors open, and at the end of its run;
 *   comes on the player's own train, the one the game runs; cars for the
 *   trains other than the player's, where the timetable gives them
 */
export function ownTrackTrains(run, table, delayS, station, leftAtS, { ahead = Infinity, behind = Infinity, aheadCars = [], behindCars = [] } = {}) {
  const { headwayS } = SIGN;
  // k numbers the trains from the player's own (0): -1 is the one in front of it, 1 the one behind.
  const carsOf = (k) => (k < 0 ? aheadCars[-k - 1] : k > 0 ? behindCars[k - 1] : undefined);
  // Only the player's own train (k 0) comes: the game runs no other on its track.
  const listed = (from, inS, first = {}) =>
    [{ ...first, inS, k: from }, { inS: inS + headwayS, k: from + 1 }]
      .filter((t) => -t.k <= ahead && t.k <= behind)
      .map(({ k, ...t }) => ({ ...t, ...(k === 0 && { comes: true }), ...(carsOf(k) != null && { cars: carsOf(k) }) }));
  const standing = (run.phase === 'dwell' || run.phase === 'doors_closing') && run.target - 1 === station;
  if (standing) return listed(0, 0, { standing: true });
  if (endsAt(run, station)) return listed(0, 0, { stopped: true }); // it leaves for nowhere, so not LEAVING
  if (run.atMark && run.target === station && run.train.v === 0) return listed(0, 0, { stopped: true }); // its doors not open yet
  const row = table[station];
  if (station >= 0 && station >= run.target && run.phase !== 'finished' && row?.arriveS != null) {
    // The trains ahead of the player's, a headway apart, reach it first: a board far ahead shows those.
    const ownS = Math.max(0, row.arriveS + (delayS ?? 0) - run.clock);
    const front = Math.min(ahead, Math.floor(ownS / headwayS));
    return listed(-front, ownS - front * headwayS);
  }
  // Already gone by, or off the trip: the trains behind, a headway apart.
  const left = leftAtS ?? row?.departS ?? 0;
  const gone = run.clock - left;
  const since = ((gone % headwayS) + headwayS) % headwayS;
  return listed(Math.round((gone - since) / headwayS) + 1, headwayS - since);
}

/**
 * When the player's own train is at one of the trip's stations, in seconds from now: { fromS, toS } from its arrival
 * to its leaving, both past once it has gone; null off the trip or with no time for it. Other lines' trains cannot
 * use that platform's track then (platformTracks.js sameWayArrivals). Arguments as for ownTrackTrains.
 */
export function ownTrainAt(run, table, delayS, station, leftAtS) {
  const row = table[station];
  if (station < 0 || !row) return null;
  const late = delayS ?? 0;
  const standing = (run.phase === 'dwell' || run.phase === 'doors_closing') && run.target - 1 === station;
  if (standing) return { fromS: 0, toS: Math.max(0, (row.departS ?? run.clock) + late - run.clock) };
  if (endsAt(run, station)) return { fromS: 0, toS: 0 };
  if (station >= run.target && run.phase !== 'finished') {
    if (row.arriveS == null) return null;
    const fromS = row.arriveS + late - run.clock;
    return { fromS, toS: Math.max(fromS, (row.departS ?? row.arriveS) + late - run.clock) };
  }
  const left = leftAtS ?? row.departS;
  return left == null ? null : { fromS: left - run.clock, toS: left - run.clock };
}

// A 5 x 7 dot font, the shape of the common LED sign character set. Rows top to bottom, 1 lit.
const GLYPHS = {
  A: '01110 10001 10001 11111 10001 10001 10001',
  B: '11110 10001 10001 11110 10001 10001 11110',
  C: '01110 10001 10000 10000 10000 10001 01110',
  D: '11100 10010 10001 10001 10001 10010 11100',
  E: '11111 10000 10000 11110 10000 10000 11111',
  F: '11111 10000 10000 11110 10000 10000 10000',
  G: '01110 10001 10000 10111 10001 10001 01111',
  H: '10001 10001 10001 11111 10001 10001 10001',
  I: '01110 00100 00100 00100 00100 00100 01110',
  J: '00111 00010 00010 00010 00010 10010 01100',
  K: '10001 10010 10100 11000 10100 10010 10001',
  L: '10000 10000 10000 10000 10000 10000 11111',
  M: '10001 11011 10101 10101 10001 10001 10001',
  N: '10001 10001 11001 10101 10011 10001 10001',
  O: '01110 10001 10001 10001 10001 10001 01110',
  P: '11110 10001 10001 11110 10000 10000 10000',
  Q: '01110 10001 10001 10001 10101 10010 01101',
  R: '11110 10001 10001 11110 10100 10010 10001',
  S: '01111 10000 10000 01110 00001 00001 11110',
  T: '11111 00100 00100 00100 00100 00100 00100',
  U: '10001 10001 10001 10001 10001 10001 01110',
  V: '10001 10001 10001 10001 10001 01010 00100',
  W: '10001 10001 10001 10101 10101 10101 01010',
  X: '10001 10001 01010 00100 01010 10001 10001',
  Y: '10001 10001 10001 01010 00100 00100 00100',
  Z: '11111 00001 00010 00100 01000 10000 11111',
  0: '01110 10001 10011 10101 11001 10001 01110',
  1: '00100 01100 00100 00100 00100 00100 01110',
  2: '01110 10001 00001 00010 00100 01000 11111',
  3: '11111 00010 00100 00010 00001 10001 01110',
  4: '00010 00110 01010 10010 11111 00010 00010',
  5: '11111 10000 11110 00001 00001 10001 01110',
  6: '00110 01000 10000 11110 10001 10001 01110',
  7: '11111 00001 00010 00100 01000 01000 01000',
  8: '01110 10001 10001 01110 10001 10001 01110',
  9: '01110 10001 10001 01111 00001 00010 01100',
  ',': '00000 00000 00000 00000 01100 00100 01000',
  ':': '00000 01100 01100 00000 01100 01100 00000',
  '.': '00000 00000 00000 00000 00000 01100 01100',
  '/': '00000 00001 00010 00100 01000 10000 00000',
  '-': '00000 00000 00000 11111 00000 00000 00000',
  "'": '01100 00100 01000 00000 00000 00000 00000',
};
const FONT = new Map(Object.entries(GLYPHS).map(([ch, rows]) => [ch, rows.split(' ')]));
// The small 1 and comma as the boards have them (12th Street and Downtown Berkeley, February 2026, and a photo of December
// 2026): a 1 with no foot, a comma two dots wide that hangs two rows below the line. The large letters keep the shapes above.
const SMALL_ONLY = {
  1: '00100 01100 00100 00100 00100 00100 00100',
  ',': '00000 00000 00000 00000 00000 01100 01100 00100 01000',
};

// The large letters are made from the small: each dot moves out to the larger grid, is joined
// to its neighbours, and every stroke is two dots thick, as the photographed large letters are.
function enlarge(rows) {
  const cells = Array.from({ length: BIG.height }, () => Array(BIG.width).fill(0));
  const at = (x, y) => [Math.round((x * (BIG.width - 2)) / (SMALL.width - 1)), Math.round((y * (BIG.height - 2)) / (SMALL.height - 1))];
  const lit = (x, y) => rows[y]?.[x] === '1';
  const stroke = ([x0, y0], [x1, y1]) => {
    const n = Math.max(Math.abs(x1 - x0), Math.abs(y1 - y0), 1);
    for (let k = 0; k <= n; k++) {
      const x = Math.round(x0 + ((x1 - x0) * k) / n);
      const y = Math.round(y0 + ((y1 - y0) * k) / n);
      for (const [dx, dy] of [[0, 0], [1, 0], [0, 1], [1, 1]]) cells[y + dy][x + dx] = 1;
    }
  };
  for (let y = 0; y < SMALL.height; y++) {
    for (let x = 0; x < SMALL.width; x++) {
      if (!lit(x, y)) continue;
      stroke(at(x, y), at(x, y));
      if (lit(x + 1, y)) stroke(at(x, y), at(x + 1, y));
      if (lit(x, y + 1)) stroke(at(x, y), at(x, y + 1));
      // a diagonal only where no straight stroke already turns that corner
      if (lit(x + 1, y + 1) && !lit(x + 1, y) && !lit(x, y + 1)) stroke(at(x, y), at(x + 1, y + 1));
      if (lit(x - 1, y + 1) && !lit(x - 1, y) && !lit(x, y + 1)) stroke(at(x, y), at(x - 1, y + 1));
    }
  }
  return cells.map((row) => row.join(''));
}
const BIG_FONT = new Map([...FONT].map(([ch, rows]) => [ch, enlarge(rows)]));
for (const [ch, rows] of Object.entries(SMALL_ONLY)) FONT.set(ch, rows.split(' '));

// Where a station lies on the line, for the places its signs announce.
const STUB_ENDS = ['san francisco international', 'sfo']; // where a standing train's page gives its departure time
const SAN_FRANCISCO = ['embarcadero', 'montgomery', 'powell', 'civic center', '16th st', '24th st', 'glen park', 'balboa park', 'daly city'];
const PENINSULA = ['colma', 'south san francisco', 'san bruno', 'san francisco international', 'sfo', 'millbrae'];
const AT_SFO = ['san francisco international', 'sfo', 'millbrae'];
const NORTH_PENINSULA = ['daly city', 'colma', 'south san francisco', 'san bruno']; // where the trains north are "SF RICHMOND"
const among = (station, list) => list.some((name) => station.startsWith(name));
const inEastBay = (station) => !among(station, [...SAN_FRANCISCO, ...PENINSULA]);
const atDalyCity = (station) => station.startsWith('daly city');

// Each destination by the start of its name: small, how a list has it, and big, the large lines of a train's own page,
// both by where the board is.
// Small, read on the boards: in the East Bay RICHMOND (Downtown Berkeley, Ashby, 2026), OAK/BERRYESSA and SF/SFO/MILL
// (12th Street, Downtown and North Berkeley, 2025 and 2026); SF RICHMOND at Colma (April 2026); MILL/CALTRN at San Bruno
// (January 2023); DUBLN PLSTN is BART's own (node/16811) and PTS BAYPOINT was read at SFO in May 2025. ASSUMED, with no frame
// of 2024 or later: ANTIOCH and SF AIRPORT in the East Bay, all of San Francisco's (RICHMOND, ANTIOCH, OAK/BERRYESSA,
// OAK/DUBLIN, DALY CITY, SF AIRPORT, SFO/MILL; Civic Center, Montgomery and Powell showed these or older ones from 2019 to
// 2023), SF ANTIOCH and SF BAY PT north of Daly City (South San Francisco had SF RICHMOND and SF BAY PT in 2021), SFO/MILL
// on the Peninsula, and MILL/CALTRN at SFO itself.
// Big, photographed: "SF/SFO AIRPORT/ MILLBRAE" (Downtown Berkeley, February 2026), "SAN FRANCISCO / SFO AIRPORT" (MacArthur,
// February 2026), "OAK AIRPORT /BERRYESSA" (19th Street and North Berkeley, 2026), "SAN FRANCISCO / DALY CITY" (West Oakland,
// 2020), "SAN FRANCISCO / RICHMOND" (Daly City, August 2026), "SF/OAK AIRPORT /DUBLIN" (Daly City, January 2026).
// Millbrae's board says "SFO AIRPORT / SF / RICHMOND" (Commons, "Platform 3 of Millbrae BART station - north in August 2026").
// ASSUMED: the line breaks nobody has photographed, SAN FRANCISCO / DALY CITY at the East Bay's other stations, and
// Daly City's other lines set as its Richmond and Dublin trains are.
const fromMillbrae = (name) => ['SFO AIRPORT /', `SF / ${name}`.length > SIGN.bigChars ? `SF/${name}` : `SF / ${name}`];
const fromPeninsula = (name) => (station) => {
  if (station.startsWith('millbrae')) return fromMillbrae(name);
  return among(station, PENINSULA) || atDalyCity(station) ? ['SAN FRANCISCO', `/ ${name}`] : [name];
};
const viaOakland = (name, spaced) => (station) => (atDalyCity(station) ? ['SF/OAK AIRPORT', `/${name}`] : ['OAK AIRPORT', spaced ? `/ ${name}` : `/${name}`]);
const toSfo = { small: 'SF AIRPORT', big: (st) => (inEastBay(st) ? ['SAN FRANCISCO', '/ SFO AIRPORT'] : ['SFO AIRPORT']) };
const PLACES = {
  millbrae: {
    small: (st) => (among(st, STUB_ENDS) ? 'MILL/CALTRN' : inEastBay(st) ? 'SF/SFO/MILL' : 'SFO/MILL'),
    big: (st) => (among(st, STUB_ENDS) ? ['MILLBRAE', '/ CALTRAIN'] : among(st, AT_SFO) ? ['MILLBRAE'] : among(st, [...SAN_FRANCISCO, ...PENINSULA]) ? ['SFO AIRPORT /', 'MILLBRAE'] : ['SF/SFO AIRPORT/', 'MILLBRAE']),
  },
  'san francisco international': toSfo,
  'sfo airport': toSfo,
  richmond: { small: (st) => (among(st, NORTH_PENINSULA) ? 'SF RICHMOND' : 'RICHMOND'), big: fromPeninsula('RICHMOND') },
  antioch: { small: (st) => (among(st, NORTH_PENINSULA) ? 'SF ANTIOCH' : 'ANTIOCH'), big: fromPeninsula('ANTIOCH') },
  'pittsburg/bay point': { small: (st) => (among(st, NORTH_PENINSULA) ? 'SF BAY PT' : 'PTS BAYPOINT'), big: fromPeninsula('PTS BAYPOINT') },
  'dublin/pleasanton': { small: (st) => (among(st, SAN_FRANCISCO) ? 'OAK/DUBLIN' : 'DUBLN PLSTN'), big: viaOakland('DUBLIN', true) },
  berryessa: { small: 'OAK/BERRYESSA', big: viaOakland('BERRYESSA', false) },
  'daly city': { small: 'DALY CITY', big: (st) => (inEastBay(st) ? ['SAN FRANCISCO', '/ DALY CITY'] : ['SF / DALY CITY']) },
};
const atStation = (value, station) => (typeof value === 'function' ? value(station) : value);

/** Text broken into at most `count` lines of `width` letters, whole words only; what does not fit is left out. */
function wrap(text, width, count) {
  const lines = [''];
  for (const word of text.split(' ')) {
    const longer = lines.at(-1) ? `${lines.at(-1)} ${word}` : word.slice(0, width);
    if (longer.length <= width) lines[lines.length - 1] = longer;
    else if (lines.length < count) lines.push(word.slice(0, width));
    else break;
  }
  return lines.map((line, i) => (i === lines.length - 1 ? line.replace(/[ /]+$/, '') : line));
}

const plain = (name) => String(name ?? '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').trim();
const NAME_ROOM = SIGN.smallChars - '99,99 MIN'.length - 1; // what the times leave of an arrival line

/**
 * A destination as the signs at a station spell it: small on an arrival line, and big, the large
 * lines of a train's own page.
 * @param {string} destination
 * @param {string} station
 * @returns {{small: string, big: string[]}}
 */
export function signNames(destination, station) {
  const name = plain(destination);
  const key = name.toLowerCase().replace(/\s*\/\s*/g, '/');
  const place = Object.entries(PLACES).find(([start]) => key.startsWith(start))?.[1];
  const where = plain(station).toLowerCase();
  if (place) return { small: atStation(place.small, where), big: atStation(place.big, where) };
  return { small: wrap(name.toUpperCase(), NAME_ROOM, 1)[0], big: wrap(name.toUpperCase(), SIGN.bigChars, 2) };
}

// BART's codes for its lines, as on the signs; GN is ASSUMED from the pattern, the others are in photos.
const LINE_CODES = { red: 'RD', orange: 'OR', yellow: 'YL', green: 'GN', blue: 'BL' };

/**
 * The time words for one destination's trains, soonest first: "LEAVING" while the first stands at
 * the platform, "ARRIVING" under a minute out, else "3,18 MIN" (or "3 MIN" with one train due).
 * @param {{inS: number, standing?: boolean}[]} trains
 */
export function arrivalWords(trains) {
  const [first, second] = trains;
  if (!first) return '';
  if (first.standing) return 'LEAVING';
  if (first.inS < SIGN.arrivingS) return 'ARRIVING';
  const minutes = (t) => Math.max(1, Math.round(t.inS / 60));
  const times = [first, second].filter((t) => t && minutes(t) <= SIGN.maxMinutes).map(minutes);
  return times.length ? `${times.join(',')} MIN` : '';
}

const order = (group) => (group.trains[0].standing ? -1 : group.trains[0].inS);

/** "6-CAR, RD LINE"; the arrival page has no space after the comma. */
function trainWords({ cars, line }, comma) {
  const code = LINE_CODES[String(line ?? '').toLowerCase()];
  return code ? `${cars}-CAR${comma}${code} LINE` : `${cars}-CAR TRAIN`;
}

/** "7:42 PM" for a time of day in seconds after midnight. */
export function clockWords(timeOfDayS) {
  const minutes = Math.floor(timeOfDayS / 60) % (24 * 60);
  const hour = Math.floor(minutes / 60);
  return `${hour % 12 || 12}:${String(minutes % 60).padStart(2, '0')} ${hour < 12 ? 'AM' : 'PM'}`;
}
const timeWords = (timeOfDayS) => `TIME ${clockWords(timeOfDayS)}`;

/** The small line of a train's own page: when it leaves, for one standing at SFO's stub end; else its length and line. */
function trainLine(group, station) {
  const leaves = group.departsS != null && group.trains[0].standing && among(plain(station).toLowerCase(), STUB_ENDS);
  return leaves ? `ETD: ${clockWords(group.departsS)}` : trainWords(group, ', ');
}

const shownS = (page) => page?.s ?? SIGN.pageS;

/**
 * The times, then the safety message's two pages one after the other so the sentence reads as one. The times
 * show at least twice as long as the message: a rider reads the board for them. "Train arrival information is now
 * displayed as every-other-message all the time" (bart.gov/node/22581, 2015). ASSUMED: how often the message comes
 * round, as no film has shown it.
 */
function withMessage(times) {
  const sum = (pages) => pages.reduce((s, page) => s + shownS(page), 0);
  const turns = Math.ceil((2 * sum(SAFETY_PAGES)) / sum(times));
  return [...Array.from({ length: turns }, () => times).flat(), ...SAFETY_PAGES];
}

/**
 * A board's pages: the destinations due, two to a page, each with its arrivals. While a train is arriving or boarding there
 * (pullingIn) its own page alone, so nobody at the platform waits for it to come round. With no
 * train due, the time of day, or a dark page when that is not known. The first `big` lines of a page are
 * large and the rest small; a page with none large starts at the top left, the others are centred.
 * @param {{destination: string, line?: string, cars: number, departsS?: number, trains: {inS: number, standing?: boolean}[]}[]} groups
 *   departsS: when the first train leaves, as a time of day in seconds, for a train page at SFO's stub end
 * @param {string} station
 * @param {number} [timeOfDayS]
 * @returns {{lines: string[], big: number, s?: number}[]} s: how long the page shows, if not SIGN.pageS
 */
export function signPages(groups, station, timeOfDayS) {
  const due = groups.filter((g) => g.trains.length).sort((a, b) => order(a) - order(b));
  if (!due.length) return timeOfDayS == null ? [{ lines: [], big: 0 }] : withMessage([{ lines: [timeWords(timeOfDayS)], big: 1, s: SIGN.listS }]);
  const here = due.find((g) => pullingIn(g.trains[0]));
  if (here) {
    const { big } = signNames(here.destination, station);
    const page = { lines: [...big, trainLine(here, station)], big: big.length };
    return [flashes(here.trains[0]) ? { ...page, flashes: true } : page];
  }
  const listed = due.map((g) => {
    const { small } = signNames(g.destination, station);
    return [small + arrivalWords(g.trains).padStart(SIGN.smallChars - small.length), trainWords(g, ',')];
  });
  // two destinations a page, the soonest first
  const lists = Array.from({ length: Math.ceil(listed.length / 2) }, (_, k) => ({ lines: listed.slice(2 * k, 2 * k + 2).flat(), big: 0, s: SIGN.listS }));
  return withMessage(lists);
}

/** Whether a train is one the game runs and is arriving at the platform or standing there: its page then shows. */
export const pullingIn = (train) => Boolean(train.comes && (train.standing || train.inS < SIGN.arrivingS));

/** How a coming train's page flashes: lit, then dark, in seconds. Letter boards go dark, on colour screens the name goes out. */
export const BLINK = { board: { litS: 2, darkS: 0.5 }, screen: { litS: 2, darkS: 1 } };

/** Whether a train's page flashes: one the game runs, coming in and not yet at rest there. */
export const flashes = (train) => pullingIn(train) && !train.standing && !train.stopped;

/** Whether a flashing page is in its dark part at time t (seconds, any steady clock). */
export function blinkDark(t, { litS, darkS }) {
  const into = t % (litS + darkS);
  return (into < 0 ? into + litS + darkS : into) >= litS;
}

/** The page showing at time t (seconds, any steady clock): they take turns, each for its s, or SIGN.pageS. */
export function pageAt(pages, t) {
  const turn = pages.reduce((sum, page) => sum + shownS(page), 0);
  let into = ((t % turn) + turn) % turn;
  for (const page of pages) {
    if (into < shownS(page)) return page;
    into -= shownS(page);
  }
  return pages.at(-1);
}

/**
 * The lit dots of a page: SIGN.cols x SIGN.rows, row 0 at the top, 255 lit and 0 dark.
 * @param {{lines: string[], big: number}} page
 * @param {Uint8Array} [out]
 */
export function pageDots(page, out = new Uint8Array(SIGN.cols * SIGN.rows)) {
  out.fill(0);
  page.lines.forEach((line, k) => {
    const [size, font] = k < page.big ? [BIG, BIG_FONT] : [SMALL, FONT];
    const top = (page.tops ?? TOPS[page.big])[k];
    const left = page.big ? Math.floor((SIGN.cols - (line.length * size.pitch - (size.pitch - size.width))) / 2) : LEFT;
    [...line].forEach((ch, i) => {
      const glyph = font.get(ch);
      if (!glyph) return; // a space, or a character the font lacks
      glyph.forEach((bits, y) => {
        for (let x = 0; x < size.width; x++) if (bits[x] === '1') out[(top + y) * SIGN.cols + left + i * size.pitch + x] = 255;
      });
    });
  });
  return out;
}

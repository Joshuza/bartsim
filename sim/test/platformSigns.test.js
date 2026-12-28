// The red LED platform signs: what they say and when (src/platformSignText.js), and where their
// lit faces sit on the station models (src/platformSigns.js signFaces). Run with: npm test
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { test } from 'node:test';
import * as THREE from 'three';
import { arrivalWords, BLINK, blinkDark, ownTrackTrains, ownTrainAt, pageAt, pageDots, SIGN, signNames, signPages } from '../src/platformSignText.js';
import { LED_MATERIAL, createPlatformSigns, signFaces, signQuads } from '../src/platformSigns.js';
import { SCREEN_SLOTS, hasScreens, screenPages, screenUv } from '../src/platformScreens.js';
import { boardOf, nextSameWay, patternArrivals, sameWayArrivals, thirdTracks, tracksFor } from '../src/platformTracks.js';

// the times pages of a turn, each once: leaves out the safety message's pages and the times repeated before it
const timesOf = (pages) => [...new Map(pages.filter((p) => !p.tops).map((p) => [JSON.stringify(p), p])).values()];
const millbrae = (trains) => ({ destination: 'Millbrae', line: 'Red', cars: 8, trains });
const richmond = (trains) => ({ destination: 'Richmond', line: 'Orange', cars: 5, trains });
const words = (page) => page.lines.join('|');

test('a line lists the next two trains in minutes, comma-split, as BART does', () => {
  assert.equal(arrivalWords([{ inS: 9 * 60 }, { inS: 14 * 60 }]), '9,14 MIN');
  assert.equal(arrivalWords([{ inS: 200 }]), '3 MIN');
  assert.equal(arrivalWords([]), '');
});

test('a train standing at the platform is LEAVING, one under a minute out is ARRIVING', () => {
  assert.equal(arrivalWords([{ inS: 0, standing: true }, { inS: 1200 }]), 'LEAVING');
  assert.equal(arrivalWords([{ inS: 45 }, { inS: 1245 }]), 'ARRIVING');
});

test('a second time past 99 minutes is left off', () => {
  assert.equal(arrivalWords([{ inS: 300 }, { inS: 200 * 60 }]), '5 MIN');
});

test('an arrival page reads as the sign photographed at Downtown Berkeley in December 2026', () => {
  const [page] = signPages([richmond([{ inS: 120 }, { inS: 15 * 60 }])], 'Downtown Berkeley');
  assert.equal(page.big, 0);
  assert.deepEqual(page.lines, ['RICHMOND      2,15 MIN', '5-CAR,OR LINE']);
});

test('a train page reads as the signs photographed in 2025 and 2026', () => {
  const trainPage = (group, station) => signPages([{ cars: 6, trains: [{ inS: 30, comes: true }], ...group }], station)[0];
  const at = (destination, line, station) => words(trainPage({ destination, line }, station));
  assert.equal(at('Millbrae', 'Red', '12th Street / Oakland City Center'), 'SF/SFO AIRPORT/|MILLBRAE|6-CAR, RD LINE');
  assert.equal(at('Millbrae', 'Red', 'Daly City'), 'SFO AIRPORT /|MILLBRAE|6-CAR, RD LINE');
  assert.equal(at('SFO Airport', 'Yellow', 'South San Francisco'), 'SFO AIRPORT|6-CAR, YL LINE');
  assert.equal(at('Dublin / Pleasanton', 'Blue', 'Civic Center / UN Plaza'), 'OAK AIRPORT|/ DUBLIN|6-CAR, BL LINE');
  assert.equal(at('Richmond', 'Red', 'South San Francisco'), 'SAN FRANCISCO|/ RICHMOND|6-CAR, RD LINE');
  assert.equal(at('Richmond', 'Red', 'Powell Street'), 'RICHMOND|6-CAR, RD LINE');
  assert.equal(at('Richmond', 'Red', 'Millbrae'), 'SFO AIRPORT /|SF / RICHMOND|6-CAR, RD LINE');
  assert.equal(trainPage({ destination: 'Millbrae', line: 'Red' }, 'Ashby').big, 2);
});

// a name flush left and its minutes flush right on one small line
const listLine = (name, times) => name + times.padStart(SIGN.smallChars - name.length);
/** The first row of each run of lit rows, and each run's length. */
const rowRuns = (page) => {
  const dots = pageDots(page);
  const lit = [...Array(SIGN.rows).keys()].map((y) => dots.subarray(y * SIGN.cols, (y + 1) * SIGN.cols).some(Boolean));
  return lit.flatMap((on, y) => (on && !lit[y - 1] ? [[y, lit.slice(y).indexOf(false) < 0 ? SIGN.rows - y : lit.slice(y).indexOf(false)]] : []));
};

test('a list page holds two destinations in four small lines, each name over its train, the soonest first; a third goes on the next page', () => {
  const pages = timesOf(signPages([millbrae([{ inS: 600 }]), richmond([{ inS: 120 }]), { ...richmond([{ inS: 900 }]), destination: 'Antioch' }], 'Ashby'));
  assert.deepEqual(pages.map((p) => p.lines), [
    [listLine('RICHMOND', '2 MIN'), '5-CAR,OR LINE', listLine('SF/SFO/MILL', '10 MIN'), '8-CAR,RD LINE'],
    [listLine('ANTIOCH', '15 MIN'), '5-CAR,OR LINE'],
  ]);
});

test('the lines of a list page stand as on 12th St and Downtown Berkeley in February 2026: 8 dots apart in a pair, 10 between pairs', () => {
  // the line tops measured on TW-12.5 and DB-0.5: 8.4, 8.0 and 7.6, 8.9 apart within a pair, 9.1 and 10.1 between
  assert.deepEqual(rowRuns({ lines: ['H', 'H', 'H', 'H'], big: 0 }), [[3, 7], [11, 7], [21, 7], [29, 7]]);
  // one destination fills the top half and leaves the bottom dark, as a photo of Platform 1 at Downtown Berkeley shows
  const [one] = timesOf(signPages([richmond([{ inS: 120 }, { inS: 15 * 60 }])], 'Downtown Berkeley'));
  assert.ok(rowRuns(one).every(([y, n]) => y + n <= SIGN.rows / 2), JSON.stringify(rowRuns(one)));
});

test('"OAK/BERRYESSA15,34 MIN" fills the line and still reads apart: the comma a full letter wide but two dots of ink, hanging below the line, the 1 with no foot', () => {
  // as on the boards filmed and photographed at 12th Street and Downtown Berkeley: the board prints no space, the 1's bare stem leaves the gap
  const [page] = timesOf(signPages([{ destination: 'Berryessa / North San Jose', line: 'Orange', cars: 6, trains: [{ inS: 15 * 60 }, { inS: 34 * 60 }] }], '12th Street / Oakland City Center'));
  assert.equal(page.lines[0], 'OAK/BERRYESSA15,34 MIN');
  const comma = litBox({ lines: [','], big: 0 });
  assert.deepEqual([comma.x, comma.y], [[3, 4], [8, 11]]); // cell from x 2, line from y 3: ink in its 2nd and 3rd columns, rows 6 to 9 of 9
  const one = litBox({ lines: ['1'], big: 0 });
  assert.equal(one.lit.filter(([, y]) => y === one.y[1]).length, 1); // the foot row is the stem alone
  // between the name's last letter and the 1's stem, at least three dark columns on every row but the flag's
  const dots = pageDots(page);
  const lastA = 2 + 12 * 6 + 4;
  const stem = 2 + 13 * 6 + 2;
  for (let y = 3; y < 10; y++) for (let x = lastA + 1; x < stem; x++) if (y !== 4) assert.equal(dots[y * SIGN.cols + x], 0, `${x},${y}`);
});

test('the small names by where the board is, as filmed and photographed', () => {
  const small = (destination, station) => signNames(destination, station).small;
  const eastBay = ['Richmond', 'Downtown Berkeley', 'MacArthur', '12th Street / Oakland City Center', 'West Oakland'];
  for (const station of eastBay) {
    assert.deepEqual(['Richmond', 'Antioch', 'Berryessa / North San Jose', 'Millbrae', 'SFO Airport', 'Pittsburg / Bay Point'].map((d) => small(d, station)),
      ['RICHMOND', 'ANTIOCH', 'OAK/BERRYESSA', 'SF/SFO/MILL', 'SF AIRPORT', 'PTS BAYPOINT'], station);
  }
  for (const station of ['Embarcadero', 'Civic Center / UN Plaza', '24th Street / Mission', 'Balboa Park']) {
    assert.deepEqual(['Richmond', 'Antioch', 'Berryessa / North San Jose', 'Dublin / Pleasanton', 'Daly City', 'SFO Airport', 'Millbrae', 'Pittsburg / Bay Point'].map((d) => small(d, station)),
      ['RICHMOND', 'ANTIOCH', 'OAK/BERRYESSA', 'OAK/DUBLIN', 'DALY CITY', 'SF AIRPORT', 'SFO/MILL', 'PTS BAYPOINT'], station);
  }
  for (const station of ['Daly City', 'Colma', 'South San Francisco', 'San Bruno']) {
    assert.deepEqual(['Richmond', 'Antioch', 'Pittsburg / Bay Point'].map((d) => small(d, station)), ['SF RICHMOND', 'SF ANTIOCH', 'SF BAY PT'], station);
  }
  assert.equal(small('Millbrae', 'San Francisco International Airport'), 'MILL/CALTRN');
  assert.equal(small('Dublin / Pleasanton', 'Daly City'), 'OAK/DUBLIN');
});

test('the large names by where the board is, as filmed and photographed', () => {
  const big = (destination, station) => signNames(destination, station).big.join('|');
  assert.equal(big('SFO Airport', 'MacArthur'), 'SAN FRANCISCO|/ SFO AIRPORT');
  assert.equal(big('SFO Airport', 'West Oakland'), 'SAN FRANCISCO|/ SFO AIRPORT');
  assert.equal(big('SFO Airport', 'Embarcadero'), 'SFO AIRPORT');
  assert.equal(big('SFO Airport', 'Balboa Park'), 'SFO AIRPORT');
  assert.equal(big('Berryessa / North San Jose', 'North Berkeley'), 'OAK AIRPORT|/BERRYESSA');
  assert.equal(big('Berryessa / North San Jose', 'Balboa Park'), 'OAK AIRPORT|/BERRYESSA');
  assert.equal(big('Daly City', 'West Oakland'), 'SAN FRANCISCO|/ DALY CITY');
  assert.equal(big('Daly City', 'Embarcadero'), 'SF / DALY CITY');
  assert.equal(big('Richmond', 'Daly City'), 'SAN FRANCISCO|/ RICHMOND');
  assert.equal(big('Dublin / Pleasanton', 'Daly City'), 'SF/OAK AIRPORT|/DUBLIN');
  assert.equal(big('Berryessa / North San Jose', 'Daly City'), 'SF/OAK AIRPORT|/BERRYESSA');
  assert.equal(big('Antioch', 'Daly City'), 'SAN FRANCISCO|/ ANTIOCH');
  assert.equal(big('Dublin / Pleasanton', 'Civic Center / UN Plaza'), 'OAK AIRPORT|/ DUBLIN');
  assert.equal(big('Richmond', 'Ashby'), 'RICHMOND');
});

test('the large destination shows only while a train to it is arriving or boarding at that platform', () => {
  // Arrange: a Millbrae train that comes, first minutes out, then under a minute, then standing
  const bigOf = (trains) => signPages([millbrae(trains), richmond([{ inS: 300, comes: true }])], 'Ashby').filter((p) => p.big).map(words);

  // Act, Assert: minutes out, no large page for anyone
  assert.deepEqual(bigOf([{ inS: 600, comes: true }]), []);
  // arriving, and boarding: its own large page and no other, all the while
  assert.deepEqual(bigOf([{ inS: 40, comes: true }]), ['SF/SFO AIRPORT/|MILLBRAE|8-CAR, RD LINE']);
  const boarding = signPages([millbrae([{ inS: 0, standing: true, comes: true }]), richmond([{ inS: 300, comes: true }])], 'Ashby');
  assert.deepEqual(boarding.map((p) => p.big), [2]);
});

test('a train the game does not run never gets the large page, even when the board calls it ARRIVING', () => {
  // Arrange: another line's train listed from BART's timetable, which never pulls in on the player's track
  const pages = timesOf(signPages([{ destination: 'Berryessa', line: 'Orange', cars: 6, trains: [{ inS: 20 }] }], 'Ashby'));

  // Act, Assert
  assert.equal(pages.length, 1);
  assert.match(pages[0].lines[0], /^OAK\/BERRYESSA +ARRIVING$/);
});

test('a standing train comes first, whatever the other times', () => {
  const pages = signPages([richmond([{ inS: 30 }]), millbrae([{ inS: 0, standing: true }])], 'Ashby');
  assert.match(pages[0].lines[0], /^SF\/SFO\/MILL +LEAVING$/);
});

test("at SFO's stub end the boarding train's page gives its departure time, as the Cab Cam filmed in 2025", () => {
  // Arrange: a Red train to Millbrae standing at SFO, leaving at 2:49 pm
  const sfo = 'San Francisco International Airport';
  const leaving = (trains) => [{ destination: 'Millbrae', line: 'Red', cars: 10, departsS: (14 * 60 + 49) * 60, trains }];
  const trainPage = (trains, station) => signPages(leaving(trains), station).find((p) => p.big);

  // Act, Assert: standing there, MILLBRAE / CALTRAIN over its time
  assert.deepEqual(trainPage([{ inS: 0, standing: true, comes: true }], sfo), { lines: ['MILLBRAE', '/ CALTRAIN', 'ETD: 2:49 PM'], big: 2 });
  // still pulling in, its length and line, as everywhere
  assert.equal(words(trainPage([{ inS: 30, comes: true }], sfo)), 'MILLBRAE|/ CALTRAIN|10-CAR, RD LINE');
  // at a through station the boarding page keeps its length and line
  assert.equal(words(trainPage([{ inS: 0, standing: true, comes: true }], 'South San Francisco')), 'SFO AIRPORT /|MILLBRAE|10-CAR, RD LINE');
});

test('with no train due the sign shows the time, as at North Berkeley in January 2026', () => {
  assert.deepEqual(timesOf(signPages([], 'North Berkeley', (19 * 60 + 42) * 60)).map((p) => p.lines), [['TIME 7:42 PM']]);
  assert.deepEqual(signPages([millbrae([])], 'Ashby', 24.5 * 3600)[0].lines, ['TIME 12:30 AM']);
  assert.deepEqual(signPages([], 'Ashby')[0].lines, []); // no clock: dark
});

test('pages take turns, each for the same time', () => {
  const pages = ['arrivals', 'train', 'arrivals 2'];
  assert.deepEqual([0, 1, 2, 3].map((k) => pageAt(pages, k * SIGN.pageS + 0.1)), ['arrivals', 'train', 'arrivals 2', 'arrivals']);
  assert.equal(pageAt(['only'], 123), 'only');
});

test('a list or clock page shows about 6 s, as on 12th St in February 2026, and the safety message keeps its 4 s a page', () => {
  // 12th St (youtu.be/kVvuYFA3Uus): the list from 12.5 s to 16.5 s of the film, the clock 18.5 to 22.5, the list again 24.5 to 28.5
  const showing = (pages) => {
    const seen = [];
    for (let t = 0.05; t < 60; t += 0.1) {
      const page = pageAt(pages, t);
      if (seen.at(-1)?.page !== page) seen.push({ page, from: t });
    }
    return seen.slice(0, -1).map(({ page, from }, k) => [page.tops ? 'message' : page.big ? 'clock' : 'list', Math.round(seen[k + 1].from - from)]);
  };
  const list = showing(signPages([millbrae([{ inS: 600 }])], 'Ashby'));
  assert.deepEqual(list.slice(0, 5), [['list', 18], ['message', 4], ['message', 4], ['list', 18], ['message', 4]]); // 3 turns of 6 s run together
  assert.deepEqual(showing(signPages([], 'Ashby', 12 * 3600)).slice(0, 3), [['clock', 18], ['message', 4], ['message', 4]]);
  for (const page of signPages([millbrae([{ inS: 600 }])], 'Ashby')) assert.equal(page.s ?? SIGN.pageS, page.tops ? 4 : 6);
});

const litBox = (page) => {
  const dots = pageDots(page);
  const lit = [...dots.keys()].filter((k) => dots[k]).map((k) => [k % SIGN.cols, Math.floor(k / SIGN.cols)]);
  const span = (i) => [Math.min(...lit.map((p) => p[i])), Math.max(...lit.map((p) => p[i]))];
  return { lit, x: span(0), y: span(1) };
};

test('small letters are 5 x 7 dots and large ones 7 x 11, as high against each other as in the photos', () => {
  assert.equal(pageDots({ lines: [], big: 0 }).reduce((a, b) => a + b, 0), 0);
  const small = litBox({ lines: ['H'], big: 0 });
  assert.deepEqual([small.x[1] - small.x[0] + 1, small.y[1] - small.y[0] + 1], [5, 7]);
  const big = litBox({ lines: ['H'], big: 1 });
  assert.deepEqual([big.x[1] - big.x[0] + 1, big.y[1] - big.y[0] + 1], [7, 11]);
});

test('a full page fills the board and its lines stand clear of each other', () => {
  const page = { lines: ['SF/SFO AIRPORT/', 'MILLBRAE', '6-CAR, RD LINE'], big: 2 };
  const { x, y } = litBox(page);
  assert.ok(x[0] >= 1 && x[1] <= SIGN.cols - 2 && y[0] >= 1 && y[1] <= SIGN.rows - 2, `${x} ${y}`);
  assert.ok((x[1] - x[0]) / SIGN.cols > 0.9 && (y[1] - y[0]) / SIGN.rows > 0.8);
  const dots = pageDots(page);
  const rowLit = Array.from({ length: SIGN.rows }, (_, r) => dots.subarray(r * SIGN.cols, (r + 1) * SIGN.cols).some((v) => v > 0));
  const runs = rowLit.map(Number).join('').split(/0+/).filter(Boolean).map((r) => r.length);
  assert.deepEqual(runs, [11, 11, 9]); // the small line's comma hangs two dots below it
});

test('every letter that a page uses is in the dot font', () => {
  for (const ch of 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789,:./-') assert.ok(litBox({ lines: [ch], big: 0 }).lit.length > 0, ch);
});

const timetables = ['other_trains_northbound.json', 'other_trains_southbound.json', 'other_trains.json'].map((f) => new URL(`../../assets/sf/${f}`, import.meta.url));
test('no destination of the timetables is cut, at any station', { skip: !timetables.every((f) => existsSync(f)) && 'no timetables' }, () => {
  for (const file of timetables) {
    const { stations, trips } = JSON.parse(readFileSync(file));
    for (const destination of new Set(trips.map((t) => t.destination))) {
      for (const station of stations) {
        const [arrivals] = signPages([{ destination, line: 'Red', cars: 10, trains: [{ inS: 88 * 60 }, { inS: 99 * 60 }] }], station);
        const [train] = signPages([{ destination, line: 'Red', cars: 10, trains: [{ inS: 0, standing: true, comes: true }] }], station);
        const { small, big } = signNames(destination, station);
        assert.equal(arrivals.lines[0], `${small}${'88,99 MIN'.padStart(SIGN.smallChars - small.length)}`);
        assert.ok(arrivals.lines[0].length <= SIGN.smallChars, arrivals.lines[0]);
        for (const line of train.lines.slice(0, train.big)) assert.ok(line.length <= SIGN.bigChars, line);
        assert.ok(!/[/ ]$/.test(small) && !/\/$/.test(big.at(-1)), `${small}, ${big}`);
      }
    }
  }
});

test('a name nobody planned for loses whole words, never half of one', () => {
  const { small, big } = signNames('Warm Springs / South Fremont Extension', 'Ashby');
  assert.ok('WARM SPRINGS / SOUTH FREMONT EXTENSION'.startsWith(small));
  assert.equal(small, 'WARM SPRINGS');
  assert.deepEqual(big, ['WARM SPRINGS /', 'SOUTH FREMONT']);
});

test("the player's own train: due at a station ahead, LEAVING while it stands there, a headway behind once gone", () => {
  const table = [
    { arriveS: null, departS: 5 },
    { arriveS: 125, departS: 150 },
    { arriveS: 270, departS: 295 },
  ];
  const running = { phase: 'running', target: 1, clock: 65 };
  assert.deepEqual(ownTrackTrains(running, table, 0, 1, undefined), [{ inS: 60, comes: true }, { inS: 60 + SIGN.headwayS }]);
  assert.deepEqual(ownTrackTrains(running, table, 30, 2, undefined)[0], { inS: 270 + 30 - 65, comes: true });
  assert.equal(ownTrackTrains({ phase: 'dwell', target: 2, clock: 130 }, table, 0, 1, undefined)[0].standing, true);
  // far ahead, the trains running ahead of the player's, a headway apart, come first, as on a real board:
  // 51 minutes out shows 11 and 31, not 51 and 71
  const far = [{ arriveS: null, departS: 0 }, { arriveS: 51 * 60 + 65, departS: 51 * 60 + 90 }];
  assert.deepEqual(ownTrackTrains(running, far, 0, 1, undefined), [{ inS: 11 * 60 }, { inS: 31 * 60 }]);
  // left station 0 at clock 5, now 65: the next one is a headway after it left
  assert.deepEqual(ownTrackTrains(running, table, 0, 0, 5)[0], { inS: SIGN.headwayS - 60 });
  // a station off the trip still shows trains, a headway apart
  const off = ownTrackTrains(running, table, 0, -1, undefined);
  assert.equal(off[1].inS - off[0].inS, SIGN.headwayS);
});

test("at the trip's last stop the board keeps the player's train while it stands there, not only the next one", () => {
  const table = [{ arriveS: null, departS: 0 }, { arriveS: 125, departS: null }];
  const arrived = { phase: 'finished', doors: 'open', target: 2, clock: 130 };
  assert.deepEqual(ownTrackTrains(arrived, table, 0, 1, undefined), [{ inS: 0, stopped: true, comes: true }, { inS: SIGN.headwayS }]);
  assert.deepEqual(ownTrainAt(arrived, table, 0, 1, undefined), { fromS: 0, toS: 0 });
  // run through or overshot, its doors stay shut and it is gone from the board
  assert.equal(ownTrackTrains({ ...arrived, doors: 'closed' }, table, 0, 1, undefined)[0].comes, undefined);
});

test("the boards list no train of the player's line before BART's first of the day or after its last", () => {
  // Arrange: the player's train is 51 minutes from a station far ahead, and has left station 0 a minute ago
  const table = [{ arriveS: null, departS: 5 }, { arriveS: 125, departS: 150 }];
  const far = [{ arriveS: null, departS: 0 }, { arriveS: 51 * 60 + 65, departS: 51 * 60 + 90 }];
  const running = { phase: 'running', target: 1, clock: 65 };
  const standing = { phase: 'dwell', target: 2, clock: 130 };

  // Act, Assert: the day's first train is itself the next one far ahead, then the one behind it
  assert.deepEqual(ownTrackTrains(running, far, 0, 1, undefined, { ahead: 0, behind: 5 }), [{ inS: 51 * 60, comes: true }, { inS: 71 * 60 }]);
  // with one train in front of it, that one comes first
  assert.deepEqual(ownTrackTrains(running, far, 0, 1, undefined, { ahead: 1, behind: 5 }), [{ inS: 31 * 60 }, { inS: 51 * 60, comes: true }]);
  // the day's last train stands alone, and once it has gone the board lists none of its line
  assert.deepEqual(ownTrackTrains(standing, table, 0, 1, undefined, { ahead: 3, behind: 0 }), [{ inS: 0, standing: true, comes: true }]);
  assert.deepEqual(ownTrackTrains(running, table, 0, 0, 5, { ahead: 3, behind: 0 }), []);
  // the one before the last: the last comes a headway after it left
  assert.deepEqual(ownTrackTrains(running, table, 0, 0, 5, { ahead: 3, behind: 1 }), [{ inS: SIGN.headwayS - 60 }]);
});

test("the trains before and after the player's carry BART's lengths; the player's own carries none", () => {
  // Arrange: the player's train is 51 minutes from a station far ahead; in front of it a 10-car and a 5-car train
  const far = [{ arriveS: null, departS: 0 }, { arriveS: 51 * 60 + 65, departS: 51 * 60 + 90 }];
  const table = [{ arriveS: null, departS: 5 }, { arriveS: 125, departS: 150 }];
  const running = { phase: 'running', target: 1, clock: 65 };
  const around = { ahead: 2, behind: 1, aheadCars: [10, 5], behindCars: [5] };

  // Act, Assert: far ahead the two in front come first, the nearer last
  assert.deepEqual(ownTrackTrains(running, far, 0, 1, undefined, around), [{ inS: 11 * 60, cars: 5 }, { inS: 31 * 60, cars: 10 }]);
  // once it has gone, the one behind it
  assert.deepEqual(ownTrackTrains(running, table, 0, 0, 5, around), [{ inS: SIGN.headwayS - 60, cars: 5 }]);
  // at the next station the player's own train is listed without a length, the board then uses the player's
  assert.deepEqual(ownTrackTrains(running, table, 0, 1, undefined, around), [{ inS: 60, comes: true }, { inS: 60 + SIGN.headwayS, cars: 5 }]);
});

test('the LED materials are found by name, and the ledge sign and departures board are not', () => {
  for (const name of ['stn_mb_led', 'stn_led_red', 'stn_led_sign', 'stn_ecp_led', 'stn_sfo_led']) assert.ok(LED_MATERIAL.test(name), name);
  for (const name of ['stn_ledge_sign.s00310_s00340', 'stn_sfo_departures', 'stn_trim', 'led']) assert.ok(!LED_MATERIAL.test(name), name);
});

/** A closed box's 12 triangles, indexed from `offset`. */
function box([x0, y0, z0], [x1, y1, z1], offset = 0) {
  const p = [];
  for (const x of [x0, x1]) for (const y of [y0, y1]) for (const z of [z0, z1]) p.push(x, y, z);
  const faces = [[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6], [0, 2, 6, 4], [1, 5, 7, 3]];
  return { p, index: faces.flatMap(([a, b, c, d]) => [a, b, c, a, c, d]).map((v) => v + offset) };
}

test("a board's two thin lit faces are one two-sided sign, fitted to the dot grid's shape", () => {
  // station_open.led_board: faces 1 cm thick and 0.19 m apart, 3 m across (x), 0.34 m high, facing along z
  const a = box([0, 3, -0.1], [3, 3.34, -0.09]);
  const b = box([0, 3, 0.09], [3, 3.34, 0.1], 8);
  const faces = [...signFaces([...a.p, ...b.p], [...a.index, ...b.index])];
  assert.equal(faces.length, 1);
  const [face] = faces;
  assert.equal(face.twoSided, true);
  assert.ok(Math.abs(Math.abs(face.normal[2]) - 1) < 1e-9);
  assert.ok(Math.abs(face.height - 0.39) < 1e-6); // 5 cm over the lit face, toward the top of its case
  assert.ok(Math.abs(face.width / face.height - SIGN.cols / SIGN.rows) < 1e-6);
  assert.ok(Math.abs(face.centre[0] - 1.5) < 1e-6 && Math.abs(face.centre[1] - 3.195) < 1e-6);
  const quads = signQuads(face, [0, 1]);
  assert.equal(quads.positions.length, 2 * 6 * 3); // both sides
  assert.equal(quads.uvs.length, 2 * 6 * 2);
});

test('boards a metre apart are separate signs', () => {
  const a = box([0, 3, 0], [2, 3.3, 0.01]);
  const b = box([3, 3, 0], [5, 3.3, 0.01], 8);
  assert.equal([...signFaces([...a.p, ...b.p], [...a.index, ...b.index])].length, 2);
});

test('a flat picture lights one side only, the way it faces', () => {
  // two triangles in the x-y plane, wound to face +z
  const p = [0, 0, 0, 2, 0, 0, 2, 0.3, 0, 0, 0, 0, 2, 0.3, 0, 0, 0.3, 0];
  const [face] = signFaces(p, null);
  assert.equal(face.twoSided, false);
  assert.ok(face.normal[2] > 0.99);
  assert.ok(face.right[0] > 0.99); // right, for someone looking at it from +z
  assert.equal(signQuads(face, [3, 3]).positions.length, 6 * 3);
});

// No station hangs one board in front of another (scripts/sign-audit.mjs reads every
// station model's boards).
const haveStations = existsSync(new URL('../../assets/sf/models.json', import.meta.url));
test('no station hangs two boards one behind the other', { skip: !haveStations && 'no station models' }, async () => {
  const { stationSigns, linedUp } = await import('../scripts/sign-audit.mjs');
  const doubled = stationSigns().flatMap(({ name, faces }) => linedUp(faces).map(([a, , along]) => `${name}: ${along.toFixed(1)} m apart near (${a.centre.map((v) => v.toFixed(0)).join(', ')})`));
  assert.deepEqual(doubled, []);
});

test('no station hangs a board over the middle of its island, where it would serve both tracks', { skip: !haveStations && 'no station models' }, async () => {
  // Arrange, Act: every board of every station model against the two Red Line tracks
  const { middleBoards } = await import('../scripts/sign-audit.mjs');
  const middle = (await middleBoards()).map(({ name, centre, l }) => `${name}: ${l[0].toFixed(1)} m left of the Richmond-bound track, the other at ${l[1].toFixed(1)} (${centre.map((v) => v.toFixed(0)).join(', ')})`);

  // Assert: as at every BART island in the photos, each board hangs over one half (Ashby, March 2018: pairs on frames)
  assert.deepEqual(middle, []);
});

// Which platform a board is for, and that its words fill it on both sides.
const twoTracks = [{ id: 'main', l: 0, y: 0 }, { id: 'other', l: 11.8, y: 0 }];

test('a board over an island lists the trains of the track it hangs beside, never both', () => {
  assert.deepEqual(tracksFor(3.2, 3.6, twoTracks), ['main']);
  assert.deepEqual(tracksFor(8.6, 3.6, twoTracks), ['other']);
});

test('a board over the middle of an island gives each of its faces to one track', () => {
  assert.deepEqual(tracksFor(5.9, 3.6, twoTracks), ['main', 'other']);
});

test("a board belongs to the floor it hangs over, and to a third track's platform where that is nearer", () => {
  const oakland = [{ id: 'main', l: 0, y: 0 }, { id: 'other', l: -3.1, y: -5.5 }, { id: 'third', l: 11.8, y: 0 }];
  assert.deepEqual(tracksFor(3.5, 3.7, oakland), ['main']);
  assert.deepEqual(tracksFor(8.3, 3.7, oakland), ['third']);
  assert.deepEqual(tracksFor(0.4, -1.8, oakland), ['other']);
});

test('the third tracks lie on the same side for a train the other way', () => {
  const [three, four] = thirdTracks('MacArthur', true, 28.9).map((t) => t.l);
  const [threeSouth, fourSouth] = thirdTracks('MacArthur', false, 28.9).map((t) => t.l);
  assert.deepEqual([three, four], [12.3, 16.5]);
  assert.ok(Math.abs(threeSouth - 16.6) < 1e-9 && Math.abs(fourSouth - 12.4) < 1e-9);
  assert.deepEqual(thirdTracks('Ashby', true, 11.8), []);
});

test('trains on a track the game does not run come every 20 minutes, two times for each destination', () => {
  const [antioch] = patternArrivals([{ destination: 'Antioch', minute: 18, line: 'Yellow', cars: 9 }], 12 * 3600 + 10 * 60);
  assert.deepEqual(antioch.trains, [{ inS: 480 }, { inS: 480 + 1200 }]);
});

test('a train the game never runs leaves the boards two minutes out, so none is ever ARRIVING', () => {
  // The Yellow Line to SFO on MacArthur's platform 4, due at 12:14; the one after it at 12:23.
  const yellow = thirdTracks('MacArthur', true, 28.9)[1].trains;
  const words = (h, m, s) => arrivalWords(patternArrivals(yellow, h * 3600 + m * 60 + s)[0].trains);
  assert.equal(words(12, 12, 0), '2,11 MIN');
  for (const [m, s] of [[12, 1], [13, 0], [13, 30], [14, 0]]) assert.doesNotMatch(words(12, m, s), /ARRIVING|LEAVING|^[01],/);
});

test('the Yellow trains on MacArthur\'s other tracks keep to BART\'s first and last: none to Pittsburg / Bay Point after 19:29', () => {
  // Arrange: MacArthur's platform 3 (Antioch at :18, Pittsburg / Bay Point at :09 until 19:29) and 4 (SFO at :03 and :14)
  const [three, four] = thirdTracks('MacArthur', true, 28.9).map((t) => t.trains);
  const at = (trains, h, m) => Object.fromEntries(patternArrivals(trains, h * 3600 + m * 60).map((g) => [g.destination, g.trains.map((t) => t.inS / 60)]));

  // Act, Assert: at 19:20 the 19:29 is the last; at 19:40 only Antioch, and SFO every 20 minutes
  assert.deepEqual(at(three, 19, 20), { Antioch: [18, 38], 'Pittsburg / Bay Point': [9] });
  assert.deepEqual(at(three, 19, 40), { Antioch: [18, 38] });
  assert.deepEqual(at(four, 19, 40), { 'SFO Airport': [3, 23] });
  // the last Yellow trains of the day go on to Millbrae, from 23:23
  assert.deepEqual(at(four, 22, 50), { 'SFO Airport': [13], Millbrae: [33, 53] });
  // before the day's first trains (Antioch 05:18, Pittsburg / Bay Point 05:29, SFO 05:14 and 05:23), none earlier
  assert.deepEqual(at(three, 4, 50), { Antioch: [28, 48], 'Pittsburg / Bay Point': [39, 59] });
  assert.deepEqual(at(four, 5, 0), { 'SFO Airport': [14, 23] });
});

test("SFO's Platform 1 lists the Yellow trains that leave from it, and its other outer track shows the time", () => {
  // Arrange: BART GTFS 2026 v04, weekdays: every Yellow train leaves SFO from track 1 (stop Y10-1), the outer track
  // beside Platform 2's island: Antioch at 8 past each 20 from 05:06, Pittsburg / Bay Point on each 20 until 18:40.
  // Track 3, the other outer track, has no weekday trains.
  const [one, three] = thirdTracks('San Francisco International Airport', true, 0);
  const at = (h, m) => Object.fromEntries(patternArrivals(one.trains, h * 3600 + m * 60).map((g) => [g.destination, g.trains.map((t) => t.inS / 60)]));

  // Act, Assert
  assert.deepEqual([one.l, three.l], [-9.0, 8.85]);
  assert.deepEqual(at(12, 1), { Antioch: [7, 27], 'Pittsburg / Bay Point': [19, 39] });
  assert.deepEqual(at(18, 45), { Antioch: [3, 23] }); // the last to Pittsburg / Bay Point left at 18:40
  assert.deepEqual(three.trains, []);
});

test("SFO's stub-end board over the island at l > 0 is Platform 4's, the empty outer track, both ways, as the Cab Cam filmed it", () => {
  // Arrange: BART's Cab Cam at the stub end (youtu.be/75uZBphGvhE 06:44): left "PLATFORM 2" with the train, right "PLATFORM 4" with the time.
  // SFO is where the Red Line reverses, and the run's track lists it once, at its arrival platform, in both directions
  // (track.js chainCenterlines), so there l is measured facing the bumper either way. Live, a southbound trip from SFO
  // saw the boards at the same l as a northbound one.
  const sfo = 'San Francisco International Airport';
  const [one, four] = thirdTracks(sfo, true, 0);

  // Act
  const south = thirdTracks(sfo, false, 0, true);

  // Assert: the board at l 3 serves track l 8.85 both ways; the one at l -3, nearest our track, does not
  assert.deepEqual(south, [one, four]);
  assert.equal(boardOf(3.05, south), south[1]);
  assert.equal(boardOf(-3.0, south), undefined);
  assert.equal(boardOf(3.0, thirdTracks('MacArthur', true, 0)), undefined);
  // Elsewhere a southbound run's track runs the other way, so the table is mirrored about the Richmond-bound track
  assert.deepEqual(thirdTracks('MacArthur', false, 28.9).map((t) => t.l), thirdTracks('MacArthur', true, 0).map((t) => 28.9 - t.l));
});

const ownWay = (way) => JSON.parse(readFileSync(new URL(`../../assets/sf/other_trains_${way}.json`, import.meta.url)));
test("the board over the player's own platform lists the other lines on that track, as BART's does", { skip: !timetables.every((f) => existsSync(f)) && 'no timetables' }, () => {
  // BART GTFS v05, weekdays at Embarcadero toward Daly City from 12:00: Yellow to SFO Airport at 12:00 and 12:11,
  // Green and Blue to Daly City at 12:04 and 12:16, besides the Red Line, which ownTrackTrains lists.
  const groups = sameWayArrivals(ownWay('southbound'), 'Embarcadero', 12 * 3600 - 120, 'Red');
  const byPlace = Object.fromEntries(groups.map((g) => [g.destination, g.trains.map((t) => t.inS)]));
  assert.deepEqual(byPlace, { 'SFO Airport': [120, 780], 'Daly City': [360, 1080] });
  // A train whose run ends at that platform is not on its board: the Green and Blue Lines at Daly City, the Orange at Richmond.
  const ending = [['southbound', 'Daly City'], ['northbound', 'Richmond']].flatMap(([way, station]) =>
    sameWayArrivals(ownWay(way), station, 12 * 3600, 'Red').filter((g) => g.destination === station));
  assert.deepEqual(ending, []);
});

test("the platform voice's next train on the player's own track is the soonest on its board", { skip: !timetables.every((f) => existsSync(f)) && 'no timetables' }, () => {
  // As above: from 11:58 at Embarcadero toward Daly City the Yellow Line to SFO Airport is due first, at 12:00.
  const [first] = sameWayArrivals(ownWay('southbound'), 'Embarcadero', 12 * 3600 - 120, 'Red');
  assert.deepEqual(nextSameWay(ownWay('southbound'), 'Embarcadero', 12 * 3600 - 120, 'Red'), { cars: first.cars, line: 'Yellow', destination: 'SFO Airport', inS: 120 });
  assert.equal(nextSameWay(ownWay('northbound'), 'MacArthur', 12 * 3600, 'Yellow'), null);
});

test("the boards and the voice list no other line's train on the player's track while its own train holds it", { skip: !timetables.every((f) => existsSync(f)) && 'no timetables' }, () => {
  // BART GTFS v05, weekdays at North Berkeley toward Daly City: the Orange Line to Berryessa at 12:14 and 12:34.
  const at = 12 * 3600 + 12 * 60;
  const inS = (own) => sameWayArrivals(ownWay('southbound'), 'North Berkeley', at, 'Red', 6, own).flatMap((g) => g.trains.map((t) => t.inS));
  assert.deepEqual(inS(), [120, 1320]);
  // The player's train stands there for 30 s more: the train due in two minutes cannot come in behind it.
  assert.deepEqual(inS({ fromS: 0, toS: 30 }), [1320, 2520]);
  // It comes in 5 minutes: a train due three minutes before it is still listed, as it is ahead of it.
  assert.deepEqual(inS({ fromS: 300, toS: 330 }), [120, 1320]);
  // It left 20 s ago: the next can follow no sooner than BART's closest spacing after it.
  assert.deepEqual(inS({ fromS: -20, toS: -20 }), [1320, 2520]);
  assert.equal(nextSameWay(ownWay('southbound'), 'North Berkeley', at, 'Red', { fromS: 0, toS: 30 }).inS, 1320);
});

test("the player's own train holds its platform from arrival to leaving, in seconds from now", () => {
  const table = [{ arriveS: null, departS: 0 }, { arriveS: 100, departS: 130 }, { arriveS: 200, departS: null }];
  // Standing at station 1, 10 s late, at clock 120: it leaves in 20 s.
  assert.deepEqual(ownTrainAt({ phase: 'dwell', target: 2, clock: 120 }, table, 10, 1), { fromS: 0, toS: 20 });
  // Running to station 2 at clock 150, on time: there in 50 s, its last stop.
  assert.deepEqual(ownTrainAt({ phase: 'running', target: 2, clock: 150 }, table, 0, 2), { fromS: 50, toS: 50 });
  // Left station 1 at clock 140, now 150.
  assert.deepEqual(ownTrainAt({ phase: 'running', target: 2, clock: 150 }, table, 0, 1, 140), { fromS: -10, toS: -10 });
  assert.equal(ownTrainAt({ phase: 'running', target: 2, clock: 150 }, table, 0, -1), null);
});

test("a station where the player's line has its own platform lists none of the shared track's trains", { skip: !timetables.every((f) => existsSync(f)) && 'no timetables' }, () => {
  // The Yellow Line stops at MacArthur's platform 3, not on the Red Line's track (pipeline/build_other_trains.py).
  assert.deepEqual(sameWayArrivals(ownWay('northbound'), 'MacArthur', 12 * 3600, 'Yellow'), []);
  assert.ok(sameWayArrivals(ownWay('northbound'), 'West Oakland', 12 * 3600, 'Yellow').length > 0);
});

/** A straight northbound track at x 0 and, 12 m to its left, the southbound one, with one station. */
function straightLine(name) {
  const stations = [{ name, s_center: 100, s_platform_start: 0, s_platform_end: 200 }];
  const main = { stations, at: (s) => [0, 0, -s], length: 200, sections: [] };
  return { main, other: { stations, at: (s) => [-12, 0, s - 200] } };
}

async function boardsAt(name, meshes, sameWay = undefined, phase = { phase: 'running', target: 0 }) {
  const { main, other } = straightLine(name);
  const run = { ...phase, clock: 0, timeOfDayS: 12 * 3600, service: { line: 'Red', destination: 'Richmond', direction: 'north' } };
  const trains = [{ destination: 'Millbrae', line: 'Red', cars: 8, inS: 300, standing: false }];
  const signs = createPlatformSigns(main, run, () => ({ track: other, arrivals: () => trains }), [{ arriveS: 600, departS: 620 }], sameWay);
  const root = new THREE.Group();
  root.add(...meshes);
  const found = await signs.adopt(root);
  signs.update(0, { x: 0, z: -100 });
  return { signs, found, root };
}
const led = (w, h, d, x, y, z) => {
  const mesh = new THREE.Mesh(new THREE.BoxGeometry(w, h, d).toNonIndexed(), new THREE.MeshBasicMaterial({ name: 'stn_x_led' }));
  mesh.position.set(x, y, z);
  return mesh;
};

test('the signs of a station are fitted one a frame when a frame has room for no more', async () => {
  const signs = createPlatformSigns(straightLine('Ashby').main, { phase: 'running', target: 0, clock: 0 }, () => undefined);
  const boards = [-60, -100, -140].map((z) => led(1.4, 0.34, 0.2, -3, 3.6, z));
  const draw = globalThis.requestAnimationFrame;
  const doneAt = []; // how many boards were done as each frame began
  globalThis.requestAnimationFrame = (frame) => setImmediate(() => {
    doneAt.push(boards.filter((mesh) => mesh.material === signs.material).length);
    frame(0);
  });
  try {
    assert.equal(await signs.adopt(new THREE.Group().add(...boards), Number.MIN_VALUE), 3);
  } finally {
    globalThis.requestAnimationFrame = draw;
  }
  for (const done of [1, 2]) assert.ok(doneAt.includes(done), `${doneAt}`);
});

test('boards on the two sides of an island show different platforms, and no board shows both', async () => {
  const { signs, found } = await boardsAt('Ashby', [led(1.4, 0.34, 0.2, -3, 3.6, -100), led(1.4, 0.34, 0.2, -9, 3.6, -100)]);
  assert.equal(found, 2);
  const texts = signs.showing.map((g) => g.text);
  assert.ok(texts.some((t) => t.includes('RICHMOND')) && texts.some((t) => t.includes('SF/SFO/MILL')), texts.join(' / '));
  for (const t of texts) assert.ok(!(t.includes('RICHMOND') && t.includes('SF/SFO/MILL')), t);
});

test('a board over MacArthur platform 3 lists the Antioch trains', async () => {
  const { signs } = await boardsAt('MacArthur', [led(1.4, 0.34, 0.2, -9, 3.6, -100)]);
  assert.ok(signs.showing.some((g) => /ANTIOCH|PTS BAYPOINT/.test(g.text)), JSON.stringify(signs.showing));
});

test("a board over the player's platform names the next train of another line due there", async () => {
  const trip = (line, destination, arriveS) => ({ line, destination, cars: 9, times: [[arriveS, arriveS + 20]] });
  const timetable = { stations: ['West Oakland'], trips: [trip('Red-N', 'Richmond', 12 * 3600 + 600), trip('Yellow-N', 'Antioch', 12 * 3600 + 130)] };
  const { signs } = await boardsAt('West Oakland', [led(1.4, 0.34, 0.2, -3, 3.6, -100)], () => timetable);
  assert.match(signs.showing[0].text, /^ANTIOCH +2 MIN\n9-CAR,YL LINE\nRICHMOND +10,30 MIN\n8-CAR,RD LINE$/); // one page, the soonest first
});

test("while the player's train boards, the board over its platform names only its destination large", async () => {
  // Arrange: the player's Richmond train stands at West Oakland; BART's timetable has an Antioch train due there
  // in 20 seconds on the same track, which the game never runs; across the island a Millbrae train is 5 minutes out
  const trip = (line, destination, arriveS) => ({ line, destination, cars: 9, times: [[arriveS, arriveS + 20]] });
  const timetable = { stations: ['West Oakland'], trips: [trip('Red-N', 'Richmond', 12 * 3600 - 600), trip('Yellow-N', 'Antioch', 12 * 3600 + 20)] };
  const { signs } = await boardsAt('West Oakland', [led(1.4, 0.34, 0.2, -3, 3.6, -100), led(1.4, 0.34, 0.2, -9, 3.6, -100)], () => timetable, { phase: 'dwell', target: 1 });

  // Act: every page of a full turn
  const seen = { main: new Set(), other: new Set() };
  for (let k = 0; k < 8; k++) {
    signs.update(k * SIGN.pageS + 0.1, { x: 0, z: -100 });
    for (const g of signs.showing) seen[g.serves].add(g.text);
  }

  // Assert: the player's side shows RICHMOND large and no other destination large; the far side nothing large yet
  const large = (texts) => [...texts].filter((t) => !/MIN|ARRIVING|LEAVING|SAFETY|YELLOW TILES/.test(t.split('\n')[0]));
  assert.deepEqual(large(seen.main), ['RICHMOND\n8-CAR, RD LINE']);
  assert.deepEqual(large(seen.other), []);
});

/** The quads' extent along z (the way a board across the platform faces) and across. */
function quadBox(root) {
  const box = new THREE.Box3();
  root.traverse((o) => o.isMesh && o.material.userData.shared && box.union(new THREE.Box3().setFromObject(o)));
  return box;
}

test('a board lettered on one side of its case is lit on both', async () => {
  const board = new THREE.Mesh(new THREE.BoxGeometry(1.6, 0.5, 0.18), new THREE.MeshBasicMaterial({ name: 'stn_trim' }));
  board.position.set(-3, 3.6, -100);
  for (const side of [1, -1]) {
    const { root } = await boardsAt('Ashby', [board.clone(), led(1.4, 0.3, 0.01, -3, 3.6, -100 + side * 0.095)]);
    const { min, max } = quadBox(root);
    assert.ok(max.z > -100 + 0.09 && min.z < -100 - 0.09, `${min.z} to ${max.z}`);
  }
});

test("every board's case is found while the game's quick rays still sort the model's triangles", async (t) => {
  // fastRays.js lets rays pass a big mesh from its second ray until its tree is built (19th Street's second board had a dark side).
  const plain = THREE.Mesh.prototype.raycast;
  const asked = new Set();
  t.after(() => (THREE.Mesh.prototype.raycast = plain));
  THREE.Mesh.prototype.raycast = function raycast(raycaster, hits) {
    if (asked.has(this)) return;
    asked.add(this);
    plain.call(this, raycaster, hits);
  };
  const boardZ = [-120, -80];
  const boxes = boardZ.map((z) => new THREE.Mesh(new THREE.BoxGeometry(1.6, 0.5, 0.18).toNonIndexed(), new THREE.MeshBasicMaterial()).translateX(-3).translateY(3.6).translateZ(z));
  const cases = mergeLetters(boxes, 'stn_plain'); // one mesh holds every board's case, as in the station files
  const faces = boardZ.map((z) => led(1.4, 0.3, 0.01, -3, 3.6, z + 0.095));
  await boardsAt('Ashby', [cases, ...faces]);
  for (const [k, z] of boardZ.entries()) {
    const { min } = new THREE.Box3().setFromObject(faces[k]);
    assert.ok(min.z < z - 0.09, `the board at ${z} is lit at ${min.z.toFixed(3)}, inside its case`);
  }
});

test('a board drawn as one flat picture on its case is lit on both sides too', async () => {
  const board = new THREE.Mesh(new THREE.BoxGeometry(1.8, 0.5, 0.2), new THREE.MeshBasicMaterial({ name: 'stn_trim' }));
  board.position.set(-3, 3.6, -100);
  const picture = new THREE.Mesh(new THREE.PlaneGeometry(1.7, 0.42).toNonIndexed(), new THREE.MeshBasicMaterial({ name: 'stn_led_sign' }));
  picture.position.set(-3, 3.6, -99.895); // it faces +z
  const { min, max } = quadBox((await boardsAt('Balboa Park', [board, picture])).root);
  assert.ok(max.z > -99.9 && min.z < -100.1, `${min.z} to ${max.z}`);
});

test('words that a builder set as letters on both faces take the whole board, not the size of the word', async () => {
  const letters = [];
  for (const side of [1, -1]) for (let k = 0; k < 6; k++) letters.push(led(0.08, 0.14, 0.001, -3.25 + 0.1 * k, 3.6, -100 + side * 0.085));
  const merged = mergeLetters(letters);
  const { root, found } = await boardsAt('Ashby', [merged]);
  assert.equal(found, 1);
  const { min, max } = quadBox(root);
  assert.ok(max.x - min.x > 1.4, `${max.x - min.x} m wide`);
});

function mergeLetters(meshes, name = 'stn_led_red') {
  const positions = meshes.flatMap((m) => (m.updateMatrixWorld(), [...m.geometry.clone().applyMatrix4(m.matrixWorld).attributes.position.array]));
  const geometry = new THREE.BufferGeometry().setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
  return new THREE.Mesh(geometry, new THREE.MeshBasicMaterial({ name }));
}

test("Daly City: the board of platform 1 is for the middle track alone, platform 3's for the west one", () => {
  const tracks = [{ id: 'own', l: 0, y: 0 }, { id: 'other', l: 10.6, y: 0 }, ...thirdTracks('Daly City', true, 10.6).map((t) => ({ ...t, y: 0 }))];
  assert.deepEqual(tracksFor(8.4, 4, tracks), ['other']);
  assert.deepEqual(tracksFor(17.3, 4, tracks), ['third 0']);
});

// The colour screens at 16th St, 24th St and Glen Park (src/platformScreens.js).
test('a colour screen lists trains one by one, two to a page, as filmed at 24th St Mission in May 2023', () => {
  // Arrange: the film's page at 5:47 pm, "Richmond 9 min" over "OAK / Dublin 13 min", and a second Richmond train
  const groups = [
    { destination: 'Richmond', line: 'Red', cars: 10, trains: [{ inS: 540 }, { inS: 1740, cars: 8 }] },
    { destination: 'Dublin / Pleasanton', line: 'Blue', cars: 10, trains: [{ inS: 780 }] },
  ];

  // Act
  const pages = screenPages(groups, (17 * 60 + 47) * 60);

  // Assert
  assert.deepEqual(pages.map((p) => p.trains.map((t) => `${t.name}|${t.words}|${t.line}|${t.cars}`)), [
    ['Richmond|9 min|red|10', 'OAK / Dublin|13 min|blue|10'],
    ['Richmond|29 min|red|8'],
  ]);
  assert.equal(pages[0].clock, '5:47 pm');
});

test('a colour screen names only the train that pulls in or stands there', () => {
  const at = (first) => screenPages([richmond([{ inS: 200, comes: true }]), { destination: 'Daly City', line: 'Green', cars: 6, trains: [first] }], 0);
  for (const first of [{ inS: 30, comes: true }, { inS: 0, standing: true, comes: true }]) {
    const pages = at(first);
    assert.equal(pages.length, 1);
    assert.equal(pages[0].alone, true);
    assert.deepEqual([pages[0].trains[0].name, pages[0].trains[0].cars], ['Daly City', 6]);
  }
  assert.equal(at({ inS: 30 })[0].alone, false); // a train the game does not run
  assert.deepEqual(screenPages([], 0).map((p) => p.trains), [[]]); // nothing due: the notice and the time stay
});

test('only the stations photographed with colour screens have them, each platform its own picture', async () => {
  assert.deepEqual(['16th Street / Mission', '24th Street / Mission', 'Glen Park', 'Civic Center / UN Plaza', '19th Street / Oakland'].map(hasScreens), [true, true, true, false, false]);
  const corners = Array.from({ length: SCREEN_SLOTS }, (_, k) => screenUv(k));
  assert.equal(new Set(corners.map(String)).size, SCREEN_SLOTS);
  for (const uv of corners) for (const v of uv) assert.ok(v >= 0 && v <= 1);

  // A canvas that takes every call stands in for the browser's.
  const context = new Proxy({ measureText: (s) => ({ width: 8 * s.length }) }, { get: (o, k) => o[k] ?? (() => {}) });
  globalThis.document = { createElement: () => ({ getContext: () => context }) };
  try {
    const { signs, found, root } = await boardsAt('Glen Park', [led(1.4, 0.34, 0.2, -3, 3.6, -100), led(1.4, 0.34, 0.2, -9, 3.6, -100)]);
    assert.equal(found, 2);
    assert.equal(root.children[0].material, signs.screenMaterial);
    const texts = signs.showing.map((g) => g.text);
    assert.equal(texts.length, 2); // one picture for both faces of a board
    assert.ok(texts.some((t) => t.includes('Richmond 10 min')) && texts.some((t) => t.includes('SFO / Millbrae 5 min')), texts.join(' / '));
  } finally {
    delete globalThis.document;
  }
});

test('a coming train flashes as the films show: board lit 2 s and dark 0.5 s, screen name out 1 s in 3, steady once it stands', () => {
  const darkOf = (blink, from, to) => {
    let dark = 0;
    for (let t = from; t < to; t += 0.01) dark += blinkDark(t, blink) ? 0.01 : 0;
    return dark;
  };
  assert.ok(Math.abs(darkOf(BLINK.board, 0, 25) - 5) < 0.05); // 10 periods of 2.5 s, 0.5 s dark each
  assert.ok(Math.abs(darkOf(BLINK.screen, 0, 30) - 10) < 0.05);
  assert.deepEqual([1.9, 2.1, 2.4, 2.6].map((t) => blinkDark(t, BLINK.board)), [false, true, true, false]);
  assert.equal(blinkDark(-0.2, BLINK.board), true); // a clock before zero still turns
  for (const blink of Object.values(BLINK)) assert.ok(blink.litS + blink.darkS >= 1 / 3); // nothing faster than three a second
  const page = (train) => signPages([millbrae([train])], 'Ashby')[0];
  assert.equal(page({ inS: 40, comes: true }).flashes, true);
  assert.equal(page({ inS: 0, standing: true, comes: true }).flashes, undefined); // stopped: steady
  assert.equal(page({ inS: 0, stopped: true, comes: true }).flashes, undefined); // at rest, its doors still shut: steady
  const table = [{ arriveS: null, departS: 0 }, { arriveS: 120, departS: 150 }];
  const at = (run) => ownTrackTrains({ target: 1, clock: 121, train: { v: 0 }, ...run }, table, 0, 1, undefined)[0];
  assert.equal(at({ phase: 'running', atMark: true }).stopped, true);
  assert.equal(at({ phase: 'running', atMark: false, train: { v: 3 } }).stopped, undefined);
  assert.equal(at({ phase: 'finished', doors: 'open', target: 2 }).stopped, true); // the end of the run
  assert.equal(page({ inS: 40 }).flashes, undefined); // a train the game does not run has no page of its own
  const screen = (train) => screenPages([millbrae([train])], 0)[0];
  assert.deepEqual([screen({ inS: 40, comes: true }).flashes, screen({ inS: 0, standing: true, comes: true }).flashes], [true, false]);
});

test('the safety message takes its turn after the times, never while a train pulls in or stands', () => {
  const words = (pages) => pages.filter((p) => p.tops).map((p) => p.lines.join(' / '));
  const message = ['FOR YOUR SAFETY, STAY / OFF THE YELLOW TILES / ON THE EDGE OF THE', 'OFF THE YELLOW TILES / ON THE EDGE OF THE / PLATFORM'];
  assert.deepEqual(words(signPages([millbrae([{ inS: 600 }])], 'Ashby')), message);
  assert.deepEqual(words(signPages([], 'Ashby', 12 * 3600)), message);
  assert.deepEqual(words(signPages([], 'Ashby')), []); // no clock: dark
  // the message's two pages one after the other, the times at least twice as long before it comes round again
  const kinds = (groups, clock) => signPages(groups, 'Ashby', clock).map((p) => (p.tops ? 'message' : 'times'));
  const turn = ['times', 'times', 'times', 'message', 'message'];
  assert.deepEqual(kinds([millbrae([{ inS: 600 }])]), turn);
  assert.deepEqual(kinds([millbrae([{ inS: 600 }]), richmond([{ inS: 120 }])]), turn); // two destinations share a page
  assert.deepEqual(kinds([], 0), turn);
  const three = [millbrae([{ inS: 600 }]), richmond([{ inS: 120 }]), { ...richmond([{ inS: 900 }]), destination: 'Antioch' }];
  assert.deepEqual(kinds(three), ['times', 'times', 'times', 'times', 'message', 'message']); // two pages of 6 s, twice
  assert.deepEqual(words(signPages([millbrae([{ inS: 40, comes: true }])], 'Ashby')), []); // The train's page alone
  assert.deepEqual(words(signPages([millbrae([{ inS: 0, standing: true, comes: true }])], 'Ashby')), []);
  // set small from the left over three lines, each line inside the board
  for (const page of signPages([], 'Ashby', 0).filter((p) => p.tops)) {
    const dots = pageDots(page);
    const rows = [...Array(SIGN.rows).keys()].filter((y) => dots.subarray(y * SIGN.cols, (y + 1) * SIGN.cols).some(Boolean));
    assert.equal(rows.length, page.lines[0].includes(',') ? 23 : 21); // three lines of 7 dots, and a first line's comma two below it
    assert.ok(page.lines.every((line) => line.length <= SIGN.smallChars));
  }
});

test('the words lean with a case that is wider at its top (North Berkeley)', () => {
  // two flat faces, 0.12 m from the middle at the foot and 0.14 m at the top
  const low = 0.12;
  const high = 0.14;
  const [w, h] = [0.63, 0.35];
  const quad = (f) => {
    const at = (x, y) => [f * x, y, f * (y ? high : low)];
    return [at(-w, 0), at(w, 0), at(w, h), at(-w, 0), at(w, h), at(-w, h)].flat();
  };
  const faces = [...signFaces([...quad(1), ...quad(-1)], null)];
  assert.equal(faces.length, 1);
  assert.equal(faces[0].twoSided, true);
  const { positions } = signQuads(faces[0], [0, 1]);
  for (let i = 0; i < positions.length; i += 3) {
    const face = low + ((high - low) * positions[i + 1]) / h;
    assert.ok(Math.abs(Math.abs(positions[i + 2]) - face - 0.002) < 1e-4, `${positions[i + 2]} at height ${positions[i + 1]}`);
  }
});

// Run with: npm test   (node --test)
// A leg that ends in a reversal, chained onto the line the run carries on along:
// track.js chainCenterlines and the turn round in run.js.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createCues, updateCues } from '../src/audio/cues.js';
import { createRoute } from '../src/audio/route.js';
import { chainCenterlines, createTrack, loadChained, platformEnd, reversedFront, sectionsAlong } from '../src/track.js';
import { createRun, finishEndChange, stepRun } from '../src/run.js';
import { stoppingDistance, stoppingSpeed } from '../src/ato.js';
import { CAR, ATC, MPH, STOP, TRAIN } from '../src/config.js';
import { closeDoors, moveHandle, openDoors } from '../src/operation.js';
import { leaveFirst } from './firstStation.js';

// A made-up stub terminal: the leg runs east up to a bumper at x 100 (s 0, the fold), and the line
// runs back west from it, so a point at s on the leg is the point at -s on the line.
const FOLD = 0;
const platform = (name, a, extra = {}) => ({ name, s_platform_start: a, s_platform_end: a + 213.36, s_center: a + 106.68, platform_side: 'left', ...extra });
const leg = {
  points: Array.from({ length: 101 }, (_, i) => [-2000 + 20 * i, -1900 + 20 * i, 0, 0]).filter((p) => p[0] <= -10),
  stations: [platform('Start', -1900), platform('Stub', -300)],
  segments: [{ s0: -2000, s1: -10, kind: 'bridge' }],
  speed_limits: [{ s0: -2000, s1: -10, kmh: 80 }],
  scheduled_run_times_s: [{ from: 'Start', to: 'Stub', seconds: 150 }],
  continues: { centerline: 'line.json', at_station: 'Stub', reverse: true, scheduled_dwell_s: 30, fold_s: FOLD, shared_from_s: -500 },
};
const line = {
  points: Array.from({ length: 201 }, (_, i) => [20 * i, 100 - 20 * i, 0, 0]),
  stations: [platform('Stub', 86.64), platform('End', 3000)],
  segments: [{ s0: 0, s1: 4000, kind: 'at_grade' }],
  speed_limits: [{ s0: 0, s1: 4000, kmh: 100 }],
  scheduled_run_times_s: [{ from: 'Stub', to: 'End', seconds: 200 }],
};

test('the chained line keeps both arclengths and lists the reversal station once', () => {
  const data = chainCenterlines(leg, line);
  assert.equal(data.points[0][0], -2000);
  assert.ok(data.points.every((p, i) => i === 0 || p[0] > data.points[i - 1][0]), 's only grows');
  assert.deepEqual(data.stations.map((st) => st.name), ['Start', 'Stub', 'End']);
  assert.deepEqual(data.stations[1].reverse, { fold_s: FOLD, dwell_s: 30, shared_m: 500 });
  assert.equal(data.speed_limits.at(-1).kmh, 100);
  assert.equal(createTrack(data).dwellSeconds(data.stations[1]), 30);
  const long = { ...data, stations: data.stations.map((st, i) => (i === 1 ? { ...st, reverse: { ...st.reverse, dwell_s: 120 } } : st)) };
  assert.equal(createTrack(long).dwellSeconds(long.stations[1]), STOP.turnaroundMaxS, 'a 120 s turnaround is cut short for play');
});

test('spans of the next line that start before the fold are clipped to it', () => {
  // A reversed line's spans can start at 0, far before the fold, as Red toward Millbrae's SFO to
  // Millbrae piece does: unclipped, its first "bridge" span made the whole line open air.
  const early = { ...line, segments: [{ s0: -5000, s1: 4000, kind: 'at_grade' }], speed_limits: [{ s0: -5000, s1: 4000, kmh: 29 }] };
  const data = chainCenterlines(leg, early);
  assert.deepEqual(data.segments.map((g) => [g.s0, g.s1, g.kind]), [[-2000, -10, 'bridge'], [FOLD, 4000, 'at_grade']]);
  assert.equal(data.speed_limits.at(-1).s0, FOLD);
});

test('a centerline without a fold cannot be chained', () => {
  assert.throws(() => chainCenterlines({ ...leg, continues: undefined }, line), /fold_s/);
});

test('turning round puts the new front where the old back stood', () => {
  const track = createTrack(chainCenterlines(leg, line));
  const s = track.stopPoint(track.stations[1]);
  const back = track.at(s - (TRAIN.lengthM - 2 * CAR.noseOverhangM)); // the back nose, not its coupler
  const front = track.at(reversedFront(s, FOLD));
  back.forEach((v, k) => assert.ok(Math.abs(v - front[k]) < 1e-6, `axis ${k}: ${v} vs ${front[k]}`));
});

test('a run from the start turns round at the stub and carries on to the end', () => {
  const track = createTrack(chainCenterlines(leg, line));
  const run = createRun(track, { operation: 'auto' });
  let arrivedAt = null;
  for (let i = 0; i < 20000 && run.phase !== 'finished'; i += 1) {
    const before = run.target;
    const s = run.train.s;
    stepRun(run, track, 0.1);
    if (before === 1 && run.target === 2) arrivedAt = s;
  }
  assert.ok(arrivedAt != null, 'the train reached the stub');
  assert.deepEqual(run.results.map((r) => [r.station, r.status]), [['Stub', 'ok'], ['End', 'ok']]);
  assert.ok(Math.abs(run.train.s - track.stopPoint(track.stations[2])) < 1, 'stopped at the end');
});

test('turned round at the stub, the train still stands at its platform', () => {
  const data = chainCenterlines(leg, line);
  const track = createTrack(data);
  const stub = track.stations[1];
  const turned = reversedFront(track.stopPoint(stub), FOLD);
  assert.ok(turned > stub.s_platform_end, 'past the platform by its first arclength');
  assert.ok(turned < platformEnd(stub), 'but not by its second');
  assert.equal(platformEnd(track.stations[2]), track.stations[2].s_platform_end, 'a through station has one');
  // What follows from it: the platform's sounds, the station's echo and the light in the cab.
  const run = { ...createRun(track), phase: 'dwell' };
  run.train.s = turned;
  const route = createRoute(track, data, null);
  const { levels } = updateCues(createCues(), run, track, route);
  assert.equal(levels.platformOffsetM, 0);
  assert.equal(levels.platformStation, 'Stub');
  assert.equal(route.spaceAt(turned), 'open', 'this stub is at grade, so its platform is heard as the open air');
  const underground = createTrack({ ...data, segments: [] });
  assert.equal(createRoute(underground, data, null).spaceAt(turned), 'station', 'the same stub underground rings as a station');
});

test('stopping itself at the end of the track, the train is never over the command it shows', () => {
  const track = createTrack(chainCenterlines(leg, line));
  const run = createRun(track, { operation: 'auto' });
  let worst = { over: -Infinity };
  while (run.phase !== 'finished') {
    stepRun(run, track, 0.05);
    const over = (run.train.v - run.speedCommand) / MPH;
    if (run.endInForce && over > worst.over) worst = { over, left: track.endAhead(run.train.s) - run.train.s };
  }
  assert.ok(worst.over < 0.3, `${worst.over.toFixed(2)} mph over, ${worst.left?.toFixed(1)} m from the end`);
});

test('the speed a train can still stop from counts the braking it already has', () => {
  for (const a of [0, -0.4, -0.9, -ATC.brakeRate]) {
    const v = stoppingSpeed(40, ATC.brakeRate, a);
    assert.ok(Math.abs(stoppingDistance(v, a, ATC.brakeRate) - 40) < 1e-6, `from ${a} m/s²`);
  }
  assert.equal(stoppingSpeed(40, ATC.brakeRate, 1), stoppingSpeed(40, ATC.brakeRate), 'a train under power counts as coasting');
});

test('a trip that starts at the reversal station leaves from the line side', () => {
  const data = chainCenterlines(leg, line);
  const track = createTrack({ ...data, stations: data.stations.slice(1) });
  const run = createRun(track);
  assert.equal(run.train.s, reversedFront(track.stopPoint(track.stations[0]), FOLD));
  assert.ok(run.train.s > FOLD, 'on the line, not the leg');
});

test('the Red Line from Millbrae turns round at SFO onto the SFO to Richmond line', async (t) => {
  const { existsSync, readFileSync } = await import('node:fs');
  const path = (url) => new URL(`../../assets${url}`, import.meta.url);
  if (!existsSync(path('/sf/centerline_red_millbrae.json'))) return t.skip('centerlines not built');
  const data = await loadChained('/sf/centerline_red_millbrae.json', async (url) => JSON.parse(readFileSync(path(url), 'utf8')));
  const track = createTrack(data);
  const red = createTrack(JSON.parse(readFileSync(path('/sf/centerline_red.json'), 'utf8')));
  const names = track.stations.map((st) => st.name);
  assert.deepEqual(names.slice(0, 3), ['Millbrae', 'San Francisco International Airport', 'San Bruno']);
  assert.equal(names.length, red.stations.length + 1);
  const sfo = track.stations[1];
  // The train turned round at SFO stands on the Red Line's own SFO mark, where a trip from SFO starts.
  const turned = reversedFront(track.stopPoint(sfo), sfo.reverse.fold_s);
  assert.ok(Math.abs(turned - red.stopPoint(red.stations[0])) < 1, `turned round at ${turned}`);
  const there = track.at(turned);
  const oldBack = track.at(track.stopPoint(sfo) - (TRAIN.lengthM - 2 * CAR.noseOverhangM));
  there.forEach((v, k) => assert.ok(Math.abs(v - oldBack[k]) < 0.5, `old back axis ${k}: ${v} vs ${oldBack[k]}`));
});

test('a folded line knows the other arclength of each place, a plain one does not', () => {
  const track = createTrack(chainCenterlines(leg, line));
  assert.equal(track.mirror(-150), 150);
  assert.equal(track.mirror(-1500), null, 'off the shared stub the other arclength is somewhere else');
  assert.equal(track.mirror(2000), null);
  const past = 2 * track.mirror(-150) + 900; // past the shared stub
  assert.equal(track.mirror(past), null);
  assert.equal(track.mirror(past, 5000), -past, 'the point as far along the other leg, for what is still in sight');
  const a = track.at(-150);
  track.at(track.mirror(-150)).forEach((v, k) => assert.ok(Math.abs(v - a[k]) < 1e-6));
  assert.equal(createTrack(line).mirror(100), null);
});

test('the route strip starts from the turned train past a reversal', () => {
  const track = createTrack(chainCenterlines(leg, line));
  const sfo = track.stations[1];
  assert.equal(track.departurePoint(sfo), reversedFront(track.stopPoint(sfo), FOLD));
  assert.equal(track.departurePoint(track.stations[0]), track.stopPoint(track.stations[0]));
});

test('before the reversal nothing past the bumper counts as ahead', () => {
  const slow = { ...line, speed_limits: [{ s0: 0, s1: 500, kmh: 100 }, { s0: 500, s1: 4000, kmh: 40 }] };
  const track = createTrack(chainCenterlines(leg, slow));
  assert.equal(track.nextLowerLimit(-300), null);
  assert.deepEqual(track.commandsAhead(-300, 5000), []);
  assert.equal(track.nextLowerLimit(100).s0, 500);
});

test('the Red Line toward Millbrae runs the other track, turns at SFO and ends at Millbrae', async (t) => {
  const { existsSync, readFileSync } = await import('node:fs');
  const path = (url) => new URL(`../../assets${url}`, import.meta.url);
  if (!existsSync(path('/sf/centerline_red_toward_millbrae.json'))) return t.skip('centerlines not built');
  const data = await loadChained('/sf/centerline_red_toward_millbrae.json', async (url) => JSON.parse(readFileSync(path(url), 'utf8')));
  const track = createTrack(data);
  const names = track.stations.map((st) => st.name);
  assert.equal(names[0], 'Richmond');
  assert.deepEqual(names.slice(-2), ['San Francisco International Airport', 'Millbrae']);
  assert.equal(track.modelDir, -1, 'the models are placed by the forward s, which falls this way');
  assert.ok(Math.abs(track.modelS(track.stations[0].s_center) - 41877) < 50, 'Richmond beside its forward place');
  const sfo = track.stations.at(-2);
  assert.ok(sfo.reverse, 'SFO turns the train round');
  // After the turn the train leaves on the leg, which the Millbrae models are placed along.
  const turned = reversedFront(track.stopPoint(sfo), sfo.reverse.fold_s);
  assert.ok(track.modelS(turned) < -15648 && track.modelS(turned) > -16200, `model s ${track.modelS(turned)}`);
  assert.equal(track.stations.at(-1).platform_side, 'right', 'Millbrae met southbound');
});

test('the film sections land on a line driven the other way at its own arclength', async (t) => {
  const reverse = { model_s: 's_main', points: Array.from({ length: 101 }, (_, i) => [10 * i, 0, 0, 0, 1000 - 10 * i]) };
  const film = { sections: [{ type: 'transbay_tube', s0: 100, s1: 300 }, { type: 'at_grade', s0: 900, s1: 2000 }], landmarks: [{ type: 'switch', s: 250 }] };
  const mapped = sectionsAlong(film, reverse);
  assert.deepEqual(mapped.sections.map((r) => [r.type, r.s0, r.s1]), [['at_grade', 0, 100], ['transbay_tube', 700, 900]]);
  assert.deepEqual(mapped.landmarks.map((l) => l.s), [750]);
  assert.equal(sectionsAlong(film, { points: reverse.points }), film, 'a forward line keeps them as they are');

  const { existsSync, readFileSync } = await import('node:fs');
  const path = (url) => new URL(`../../assets${url}`, import.meta.url);
  if (!existsSync(path('/sf/centerline_red_toward_millbrae.json'))) return t.skip('centerlines not built');
  const data = await loadChained('/sf/centerline_red_toward_millbrae.json', async (url) => JSON.parse(readFileSync(path(url), 'utf8')));
  const sections = sectionsAlong(JSON.parse(readFileSync(path('/sf/sections.json'), 'utf8')), data);
  const track = createTrack(data);
  const at = (s) => sections.sections.find((r) => s >= r.s0 && s < r.s1)?.type;
  const near = (sMain) => data.points.reduce((best, p) => (Math.abs(p[4] - sMain) < Math.abs(best[4] - sMain) ? p : best))[0];
  assert.equal(at(near(25700)), undefined, 'approaching MacArthur, north of the film, is not in the Transbay Tube');
  assert.equal(at(near(13000)), 'transbay_tube');
  assert.ok(Math.abs(track.modelS(near(13000)) - 13000) < 2);
});

test('a ?s= start inside the fold past SFO begins turned round at SFO', async (t) => {
  const { existsSync, readFileSync } = await import('node:fs');
  const path = (url) => new URL(`../../assets${url}`, import.meta.url);
  if (!existsSync(path('/sf/centerline_red_millbrae.json'))) return t.skip('centerlines not built');
  const track = createTrack(await loadChained('/sf/centerline_red_millbrae.json', async (url) => JSON.parse(readFileSync(path(url), 'utf8'))));
  const sfo = track.stations[1];
  const stop = track.stopPoint(sfo);
  const turned = reversedFront(stop, sfo.reverse.fold_s);

  const run = createRun(track, { startS: (stop + turned) / 2 });
  assert.equal(run.train.s, turned);
  assert.equal(track.stations[run.target].name, 'San Bruno');
  assert.equal(createRun(track, { startS: turned + 100 }).train.s, turned + 100, 'a start past the fold is left alone');
});

test('automatic operation stops on SFO\'s mark from Millbrae and from San Bruno, at the gameplay codes', async (t) => {
  const { existsSync, readFileSync } = await import('node:fs');
  const path = (url) => new URL(`../../assets${url}`, import.meta.url);
  if (!existsSync(path('/sf/centerline_red_toward_millbrae.json'))) return t.skip('centerlines not built');
  const load = async (url) => JSON.parse(readFileSync(path(url), 'utf8'));
  const DT = 1 / 60;
  for (const [file, from] of [['/sf/centerline_red_millbrae.json', 'Millbrae'], ['/sf/centerline_red_toward_millbrae.json', 'San Bruno']]) {
    const data = await loadChained(file, load);
    const i = data.stations.findIndex((st) => st.name === from);
    const track = createTrack({ ...data, stations: data.stations.slice(i, i + 2) });
    const run = createRun(track, { mode: 'auto' });
    let clock = 0;
    for (; clock < 600 && run.results.length === 0; clock += DT) stepRun(run, track, DT);
    const [r] = run.results;
    assert.equal(r?.status, 'ok', `${from} to SFO: ${JSON.stringify(r)}`);
    assert.ok(Math.abs(r.errorM) < 0.5, `${from} to SFO stopped ${r.errorM.toFixed(2)} m off the mark`);
    // The train used to crawl into SFO. The leg now runs well inside the timetable's 4 or 5 min.
    assert.ok(r.legS < 230, `${from} to SFO took ${r.legS.toFixed(0)} s`);
  }
});

// The end of the track at a stub. SFO is a dead end, so no train can run through it. A driver who never lets go of full power is
// braked onto the mark in every mode, as gently as automatic operation does it.
const FULL_POWER = 5;
const OPERATIONS = [['manual', false], ['manual', true], ['semi', false], ['semi', true], ['auto', false]];

/** Drive the first leg of `track` into its reversal; returns the furthest the front got and the run. */
function driveIntoStub(track, operation, limits, service) {
  const run = createRun(track, { operation, limits, service });
  const DT = 1 / 60;
  if (operation !== 'auto') leaveFirst(run, track); // doors shut, and it leaves
  if (operation !== 'auto') moveHandle(run, 1);
  let furthest = -Infinity;
  let alarms = 0;
  let hardest = 0;
  for (let t = 0; t < 900 && run.target === 1 && !(run.atMark && operation !== 'auto'); t += DT) {
    // With speed limits on, full power also draws the over-limit penalty brake on the way; that one needs the handle let go.
    if (operation !== 'auto' && run.phase === 'running') run.train.handle = run.train.penalty ? 0 : FULL_POWER;
    stepRun(run, track, DT);
    furthest = Math.max(furthest, run.train.s);
    if (run.train.penalty || run.overspeed) alarms += 1;
    if (run.endStopping) hardest = Math.min(hardest, run.train.a);
    if (operation !== 'auto' && run.train.v === 0 && run.phase === 'running' && run.train.s > track.stopPoint(track.stations[1]) - 30) break;
  }
  return { run, furthest, alarms, hardest };
}

test('the track ahead ends at the stub before the reversal and at the end of the line after it', () => {
  const track = createTrack(chainCenterlines(leg, line));
  assert.equal(track.endAhead(-500), track.stations[1].s_platform_end, 'the platform ends before the bumper');
  assert.equal(track.endAhead(100), track.length);
  assert.equal(createTrack(line).endAhead(0), createTrack(line).length);
});

test('a train at full power into a stub stops before the platform end, in every mode', () => {
  const track = createTrack(chainCenterlines(leg, line));
  const end = track.endAhead(-500);
  for (const [operation, limits] of OPERATIONS) {
    const { run, furthest } = driveIntoStub(track, operation, limits);
    assert.ok(furthest <= end, `${operation} limits ${limits}: front ${(furthest - end).toFixed(2)} m past the platform end`);
    assert.ok(run.results.every((r) => r.status !== 'ran_through'), `${operation} limits ${limits}: ran through the stub`);
  }
});

test('the end of the track lowers the cab speed command and is in force with limits off', () => {
  const track = createTrack(chainCenterlines(leg, line));
  const run = createRun(track, { operation: 'manual', limits: false });
  run.train.s = track.endAhead(-500) - 30;
  stepRun(run, track, 1 / 60);
  assert.ok(run.endInForce, 'the curve is the command 30 m from the end');
  assert.ok(run.speedCommand < 9 && run.speedCommand > 6, `command ${run.speedCommand.toFixed(2)} m/s 30 m from the end`);
});

test('a stub on the real Red Line: full power into SFO is braked onto the mark, with no penalty brake, in every mode', async (t) => {
  const { existsSync, readFileSync } = await import('node:fs');
  const path = (url) => new URL(`../../assets${url}`, import.meta.url);
  if (!existsSync(path('/sf/centerline_red_toward_millbrae.json'))) return t.skip('centerlines not built');
  const load = async (url) => JSON.parse(readFileSync(path(url), 'utf8'));
  for (const [file, from] of [['/sf/centerline_red_millbrae.json', 'Millbrae'], ['/sf/centerline_red_toward_millbrae.json', 'San Bruno']]) {
    const data = await loadChained(file, load);
    const i = data.stations.findIndex((st) => st.name === from);
    const track = createTrack({ ...data, stations: data.stations.slice(i, i + 3) });
    const sfo = track.stations[1];
    const end = track.endAhead(track.stopPoint(sfo));
    assert.ok(Math.abs(end - sfo.s_platform_end) < 0.5, `${from}: the stub ends at SFO's platform end`);
    for (const [operation, limits] of OPERATIONS) {
      const { run, furthest, alarms, hardest } = driveIntoStub(track, operation, limits);
      const label = `${from} to SFO, ${operation} limits ${limits}`;
      assert.ok(furthest <= end, `${label}: front ${(furthest - end).toFixed(2)} m past the platform end`);
      assert.equal(run.train.v, 0, `${label}: stopped`);
      if (!limits) {
        assert.equal(alarms, 0, `${label}: a penalty brake or a warning`);
        assert.ok(hardest > -1.15 * ATC.brakeRate, `${label}: braked at ${(-hardest).toFixed(2)} m/s2`);
      }
      if (operation === 'auto') assert.equal(run.results[0]?.status, 'ok', label);
      // Held by the end of the track, full power or not, the train stands on SFO's mark.
      const offMark = run.train.s - track.stopPoint(sfo);
      assert.ok(Math.abs(offMark) < 0.5, `${label}: stopped ${offMark.toFixed(2)} m from the mark`);
    }
  }
});

test('a manual driver who stops short at a stub can pull forward, and is still stopped on the mark', () => {
  const track = createTrack(chainCenterlines(leg, line));
  const run = createRun(track, { operation: 'manual' });
  const stop = track.stopPoint(track.stations[1]);
  const DT = 1 / 60;
  leaveFirst(run, track, DT);
  const drive = (handle, until) => { for (let t = 0; t < 300 && !until(); t += DT) { run.train.handle = handle; stepRun(run, track, DT); } };
  drive(FULL_POWER, () => run.train.s > stop - 200);
  drive(-5, () => run.train.v === 0);
  assert.ok(run.train.s < stop - 5, 'stopped short by choice');
  drive(FULL_POWER, () => run.atMark);
  assert.ok(Math.abs(run.train.s - stop) < 0.5, `${(run.train.s - stop).toFixed(2)} m off`);
});

test('changing ends at a stub: doors open, a short glide to the other cab, then the train turns round and leaves for the next stop', () => {
  const track = createTrack(chainCenterlines(leg, line));
  const run = createRun(track, { operation: 'auto', service: { line: 'Red', destination: 'End' } });
  const stop = track.stopPoint(track.stations[1]);
  const DT = 1 / 60;
  let t = 0;
  while (run.results.length === 0 && t < 600) {
    stepRun(run, track, DT);
    t += DT;
  }
  assert.equal(run.results[0].status, 'ok');
  assert.ok(run.endChange, 'changing ends has begun');
  assert.ok(Math.abs(run.train.s - stop) < 0.5, 'still at the old front while the doors open');
  let sawMessage = false;
  while (run.endChange && t < 700) {
    stepRun(run, track, DT);
    t += DT;
    if (run.endChange?.leftS < STOP.changeEndsS && run.doors !== 'opening') sawMessage ||= run.message.startsWith('Changing ends');
    assert.equal(run.train.v, 0, 'held while changing ends');
  }
  assert.ok(sawMessage, 'said it is changing ends');
  assert.ok(t < STOP.doorOpenS + STOP.changeEndsS + 200, 'changing ends is short');
  // The cab, and so the camera, is now at the old back: the new front.
  assert.ok(Math.abs(run.train.s - reversedFront(stop, FOLD)) < 0.5, `front at ${run.train.s}`);
  track.at(run.train.s).forEach((v, k) => assert.ok(Math.abs(v - track.at(stop - (TRAIN.lengthM - 2 * CAR.noseOverhangM))[k]) < 0.5));
  assert.equal(track.stations[run.target].name, 'End', 'the next stop is the one beyond the stub');
  assert.match(run.message, /runs to End/);
  assert.equal(run.phase, 'dwell', 'the doors are still open');
  while (run.phase !== 'running' && t < 900) {
    stepRun(run, track, DT);
    t += DT;
  }
  for (let i = 0; i < 600; i += 1) stepRun(run, track, DT);
  assert.ok(run.train.s > reversedFront(stop, FOLD) + 1, 'and it leaves toward the next stop');
});

test('the operator cannot close the doors while changing ends', async () => {
  const track = createTrack(chainCenterlines(leg, line));
  const run = createRun(track, { operation: 'semi' });
  leaveFirst(run, track);
  moveHandle(run, 1);
  const DT = 1 / 60;
  for (let t = 0; t < 600 && !run.atMark; t += DT) stepRun(run, track, DT);
  assert.equal(openDoors(run), false, 'semi-automatic opens them itself');
  for (let t = 0; t < STOP.doorWaitS + STOP.doorOpenS + 0.5; t += DT) stepRun(run, track, DT);
  assert.ok(run.endChange && run.doors === 'open');
  assert.equal(closeDoors(run), false);
  for (let t = 0; t < STOP.changeEndsS; t += DT) stepRun(run, track, DT);
  assert.equal(run.endChange, null);
  assert.ok(closeDoors(run), 'once in the other cab the doors close');
});

test('once the walk to the other cab is skipped the doors close at the first press', () => {
  const track = createTrack(chainCenterlines(leg, line));
  const run = createRun(track, { operation: 'semi' });
  leaveFirst(run, track);
  for (let t = 0; t < 600 && !(run.endChange?.leftS < STOP.changeEndsS); t += 1 / 60) stepRun(run, track, 1 / 60);
  assert.equal(finishEndChange(run), true);
  assert.equal(closeDoors(run), true, run.message);
});

test('a key skips the changing of ends: the train turns round at once, and not before the doors are open', () => {
  const track = createTrack(chainCenterlines(leg, line));
  const run = createRun(track, { operation: 'auto', service: { line: 'Red', destination: 'End' } });
  const stop = track.stopPoint(track.stations[1]);
  const DT = 1 / 60;
  for (let t = 0; t < 600 && run.results.length === 0; t += DT) stepRun(run, track, DT);
  assert.ok(run.endChange && run.doors === 'opening');
  assert.equal(finishEndChange(run), false, 'nothing to skip while the doors open');
  assert.ok(run.endChange);
  for (let t = 0; t < STOP.doorOpenS + 0.5; t += DT) stepRun(run, track, DT);
  assert.ok(run.endChange && !run.endChange.turned);
  assert.equal(finishEndChange(run), true);
  assert.equal(run.endChange, null);
  assert.ok(Math.abs(run.train.s - reversedFront(stop, FOLD)) < 0.5, `front at ${run.train.s}`);
  assert.match(run.message, /runs to End/);
  assert.equal(finishEndChange(run), false, 'and only once');
});

test('at a stub the train stops STOP.stubStopM short of the buffers, and through stations keep the one-car rule', async (t) => {
  const { existsSync, readFileSync } = await import('node:fs');
  const path = (url) => new URL(`../../assets${url}`, import.meta.url);
  // The made-up stub: its platform ends 86.64 m before the bumper, so the platform end is the buffer end.
  const stub = createTrack(chainCenterlines(leg, line));
  assert.equal(stub.stopPoint(stub.stations[1]), stub.stations[1].s_platform_end - STOP.stubStopM);
  assert.ok(stub.stopPoint(stub.stations[1]) < stub.endAhead(-500) - 2, 'the mark stands before the end-of-track curve aims');
  assert.equal(stub.stopPoint(stub.stations[0]), stub.stations[0].s_platform_end - (STOP.fullTrainM - TRAIN.lengthM) / 2);
  const full = STOP.fullTrainM;
  const off = stub.stations[1].s_platform_start - (stub.stopPoint(stub.stations[1], full) - full);
  assert.ok(Math.abs(off - CAR.backOffM) < 1e-6 && off < CAR.leadDoorsM[0] - 0.7, 'a 10-car train has its back off the platform, and every doorway on it');
  if (!existsSync(path('/sf/centerline_red_toward_millbrae.json'))) return t.skip('centerlines not built');
  const load = async (url) => JSON.parse(readFileSync(path(url), 'utf8'));
  for (const file of ['/sf/centerline_red_millbrae.json', '/sf/centerline_red_toward_millbrae.json']) {
    const track = createTrack(await loadChained(file, load));
    const sfo = track.stations.find((st) => st.reverse);
    const short = sfo.reverse.fold_s - track.stopPoint(sfo);
    assert.ok(short >= STOP.stubStopM && short < STOP.stubStopM + 0.5, `${file}: SFO's mark ${short.toFixed(2)} m short of the buffers`);
    const millbrae = track.stations.find((st) => st.name === 'Millbrae');
    const back = track.stopPoint(millbrae) - (TRAIN.lengthM - 2 * CAR.noseOverhangM);
    const buffers = millbrae.s_platform_start <= track.start + 1 ? millbrae.s_platform_start : millbrae.s_platform_end;
    const gap = buffers === millbrae.s_platform_start ? back - buffers : buffers - track.stopPoint(millbrae);
    assert.ok(Math.abs(gap - STOP.stubStopM) < 0.5, `${file}: Millbrae ${gap.toFixed(2)} m off its buffers`);
  }
  // The train turned round at SFO stands exactly on the Red Line's own SFO mark.
  const chained = createTrack(await loadChained('/sf/centerline_red_millbrae.json', load));
  const sfo = chained.stations[1];
  const red = createTrack(await load('/sf/centerline_red.json'));
  assert.ok(Math.abs(reversedFront(chained.stopPoint(sfo), sfo.reverse.fold_s) - red.stopPoint(red.stations[0])) < 0.01);
});

test('a run-through at the last stop brakes the train to a stand instead of freezing it', () => {
  const track = createTrack(line); // ends 787 m past End's platform: a through station, the last of the trip
  const run = createRun(track, { operation: 'manual', limits: false });
  const DT = 1 / 60;
  leaveFirst(run, track, DT);
  for (let t = 0; t < 600 && run.phase !== 'finished'; t += DT) {
    run.train.handle = 5;
    stepRun(run, track, DT);
  }
  assert.equal(run.results.at(-1).status, 'ran_through');
  const { s, v } = run.train;
  assert.ok(v > 5, `running through at ${v.toFixed(1)} m/s`);
  for (let t = 0; t < 2; t += DT) stepRun(run, track, DT);
  assert.ok(run.train.s > s && run.train.v < v, 'still moving, and slowing');
  for (let t = 0; t < 120; t += DT) stepRun(run, track, DT);
  assert.equal(run.train.v, 0, 'stopped');
});

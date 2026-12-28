// Checks for the HUD's arithmetic: the track-ahead strip and the maps (ui/mapGeometry.js), the
// doors panel's state (ui/driverControls.js) and the instrument cluster's
// helpers (hud.js). Run with `npm test` in sim/.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import * as hud from '../src/hud.js';
import { commandInForce, effortWords, inUnits, limitNote, notchWords, steadyLabel } from '../src/hud.js';
import { controlsState } from '../src/ui/driverControls.js';
import { BAND_GAP_PX, beside, corners, diagramLayout, diagramU, STEP_PX } from '../src/ui/lineDiagram.js';
import {
  distanceTicks,
  gradeSections,
  gradeWords,
  otherTrainSpans,
  scaleBar,
  sectionRuns,
  shortName,
  stepZoom,
  stripWindow,
  ZOOMS,
} from '../src/ui/mapGeometry.js';

// The San Francisco stations and West Oakland, at their arclengths in centerline_west_oakland.json.
const STATIONS = [
  ['Balboa Park', 'M80-2', 407],
  ['Glen Park', 'M70-2', 2256],
  ['24th Street / Mission', 'M60-2', 4928],
  ['16th Street / Mission', 'M50-2', 6351],
  ['Civic Center / UN Plaza', 'M40-2', 8138],
  ['Powell Street', 'M30-2', 8952],
  ['Montgomery Street', 'M20-2', 9665],
  ['Embarcadero', 'M16-2', 10236],
  ['West Oakland', 'M10-2', 19659],
].map(([name, gtfs_stop_id, s_center]) => ({ name, gtfs_stop_id, s_center }));

// The Red line from Millbrae, turning round at SFO, to Richmond, at their arclengths in
// centerline_red_millbrae.json and centerline_red.json chained (track.js chainCenterlines).
const RED = [
  ['Millbrae', 'W40-3', -18474.7],
  ['San Francisco International Airport', 'Y10-2', -15826.97],
  ['San Bruno', 'W30-2', -11980],
  ['South San Francisco', 'W20-2', -8074],
  ['Colma', 'W10-2', -5032],
  ['Daly City', 'M90-2', -2478],
  ...STATIONS.slice(0, -1).map((st) => [st.name, st.gtfs_stop_id, st.s_center]),
  ['West Oakland', 'M10-2', 19659],
  ['12th Street / Oakland City Center', 'K10-2', 22208],
  ['19th Street Oakland', 'K20-2', 22789],
  ['MacArthur', 'K30-2', 25213],
  ['Ashby', 'R10-2', 28007],
  ['Downtown Berkeley', 'R20-2', 29965],
  ['North Berkeley', 'R30-2', 31643],
  ['El Cerrito Plaza', 'R40-2', 35180],
  ['El Cerrito Del Norte', 'R50-2', 38144],
  ['Richmond', 'R60-2', 41877],
].map(([name, gtfs_stop_id, s_center]) => ({ name, gtfs_stop_id, s_center }));
const DEG = Math.PI / 180;
const near = (a, b, eps = 1e-9) => Math.abs(a - b) < eps;

/** The layout's stop for a BART station code, and the direction of travel there in degrees (up is 90). */
const stopOf = (layout, code) => layout.stops.find((stop) => stop.code === code);
const degreesAt = (layout, code) => (-layout.pointAt(stopOf(layout, code).u).angle * 180) / Math.PI;

test('the route map shows the whole line, spaces the stations evenly and draws the tube longer', () => {
  const layout = diagramLayout(STATIONS, 'yellow');
  // The Yellow line from SFO: SFO, San Bruno, South San Francisco, Colma and Daly City come before Balboa Park.
  assert.equal(layout.stops[0].code, 'Y10');
  assert.equal(layout.stops.at(-1).code, 'E30'); // on to Antioch, past the trip's end
  // One step apart, but for Daly City to Balboa Park, which lies round the turn there.
  layout.stationU.slice(0, 8).forEach((u, i) => assert.ok(near(u, (5 + i) * STEP_PX + 16), `station ${i} at ${u / STEP_PX} steps`));
  assert.equal(layout.stationU[8] - layout.stationU[7], 4.5 * STEP_PX); // Embarcadero to West Oakland, under the bay
  assert.deepEqual(layout.stops.filter((s) => s.trip !== -1).map((s) => s.trip), [0, 1, 2, 3, 4, 5, 6, 7, 8]);
  const glen = layout.pointAt(layout.stationU[1]);
  const balboa = layout.pointAt(layout.stationU[0]);
  assert.ok(glen.x > balboa.x && glen.y < balboa.y, 'up and to the right');
  assert.ok(near(degreesAt(layout, 'M70'), 45) && near(degreesAt(layout, 'M16'), 45), 'the diagonal through San Francisco');
  // After Embarcadero the line turns toward the bay, runs level under it, and turns up again at
  // West Oakland; both turns lie in the tube's leg, so its end stations stay on the diagonal.
  assert.ok(near(-layout.pointAt((layout.stationU[7] + layout.stationU[8]) / 2).angle * (180 / Math.PI), 0));
  assert.ok(near(degreesAt(layout, 'M10'), 45));
  const tubeBends = layout.bends.filter((b) => b.lo >= layout.stationU[7] - 1e-9 && b.lo + b.arc <= layout.stationU[8] + 1e-9);
  assert.equal(tubeBends.length, 2);
});

test('the Yellow line keeps its four bands as far as West Oakland, where Blue and Green turn off', () => {
  const layout = diagramLayout(STATIONS, 'yellow');
  const tripLegs = layout.stops.flatMap((stop, k) => (stop.trip > 0 ? [layout.legLines[k]] : []));
  for (const lines of tripLegs) assert.deepEqual(lines, ['red', 'yellow', 'blue', 'green']);
  assert.deepEqual(layout.legLines[layout.stops.indexOf(stopOf(layout, 'K10'))], ['red', 'yellow']); // on toward 12th Street
  assert.deepEqual(layout.branches.map((b) => [b.line, layout.stops[b.stop].code, b.leaving]), [
    ['blue', 'M10', true],
    ['green', 'M10', true],
    ['orange', 'K10', false],
    ['red', 'K30', true], // Red and Orange go on to Richmond at MacArthur
    ['orange', 'K30', true],
  ]);
  // The band being driven runs down the middle, here with Red to its left and Blue to its right.
  assert.equal(layout.offsetAt('yellow', layout.stationU[3]), 0);
  assert.equal(layout.offsetAt('red', layout.stationU[3]), BAND_GAP_PX);
  assert.equal(layout.offsetAt('blue', layout.stationU[3]), -BAND_GAP_PX);
});

test('the Red line map draws only the lines on each stretch, joining and leaving at the right stations', () => {
  const layout = diagramLayout(RED, 'red');
  const between = (a, b) => {
    const k = layout.stops.findIndex((stop) => stop.code === b);
    assert.equal(layout.stops[k - 1].code, a);
    return layout.legLines[k];
  };
  assert.equal(layout.stops[0].code, 'W40'); // Millbrae is the end of the Red line
  assert.deepEqual(between('W40', 'Y10'), ['red', 'yellow']);
  assert.deepEqual(between('W10', 'M90'), ['red', 'yellow']);
  assert.deepEqual(between('M90', 'M80'), ['red', 'yellow', 'blue', 'green']); // Green and Blue start at Daly City
  assert.deepEqual(between('M16', 'M10'), ['red', 'yellow', 'blue', 'green']);
  assert.deepEqual(between('M10', 'K10'), ['red', 'yellow']);
  assert.deepEqual(between('K10', 'K20'), ['red', 'orange', 'yellow']);
  assert.deepEqual(between('K30', 'R10'), ['red', 'orange']);
  assert.deepEqual(between('R50', 'R60'), ['red', 'orange']);
  assert.equal(layout.stops.at(-1).code, 'R60'); // Richmond is the end of the line
  assert.deepEqual(layout.branches.map((b) => [b.line, layout.stops[b.stop].code, b.leaving]), [
    ['blue', 'M10', true],
    ['green', 'M10', true],
    ['orange', 'K10', false],
    ['yellow', 'K30', true],
  ]);
  // The train rides the Red band the whole way.
  for (let u = layout.start; u <= layout.end; u += 1) assert.notEqual(layout.offsetAt('red', u), null, `no red band at u ${u}`);
});

test('the Red line map follows the map: up the Peninsula, the diagonal through San Francisco, north through the East Bay', () => {
  const layout = diagramLayout(RED, 'red');
  assert.ok(near(degreesAt(layout, 'W30'), 135)); // San Bruno, up and to the left
  assert.ok(near(degreesAt(layout, 'M70'), 45)); // Glen Park, as on the Yellow line
  assert.ok(near(degreesAt(layout, 'M30'), 45)); // Powell Street
  const tube = layout.pointAt(0.4 * layout.stationU[13] + 0.6 * layout.stationU[14]); // Embarcadero to West Oakland; the bend at the first ends about halfway
  assert.ok(near(-tube.angle * (180 / Math.PI), 0)); // the one level stretch, with no station on it
  assert.ok(near(degreesAt(layout, 'K10'), 45)); // 12th Street
  assert.ok(near(degreesAt(layout, 'R40'), 135)); // El Cerrito Plaza: up and to the left toward Richmond
  // Every station sits where the line is at least 45 degrees steep, so the names stack beside it.
  for (const stop of layout.stops) {
    const angle = degreesAt(layout, stop.code);
    assert.ok(angle >= 45 - 1e-9 && angle <= 135 + 1e-9, `${stop.code} at ${angle} degrees`);
  }
});

test('the line is thinned to its corners, a station counting only when it is well off the straight line', () => {
  assert.deepEqual(corners([[0, 0], [1000, 100], [2000, 0]]), [0, 2]);
  assert.deepEqual(corners([[0, 0], [1000, 2000], [2000, 0]]), [0, 1, 2]);
});

test('the train holds at a station where it turns round, and leaves from its departure point', () => {
  const stations = [
    { s_center: 0 },
    { s_center: 1000, s_depart: 1400 },
    { s_center: 2400 },
  ];
  const stationU = [0, 28, 56];
  assert.equal(diagramU(stations, stationU, 1200), 28);
  assert.equal(diagramU(stations, stationU, 1900), 42);
});

test('the train falls between stations in proportion, and runs on past the ends', () => {
  const { stationU } = diagramLayout(STATIONS, 'yellow');
  assert.equal(diagramU(STATIONS, stationU, 407), stationU[0]);
  assert.ok(Math.abs(diagramU(STATIONS, stationU, (2256 + 407) / 2) - stationU[0] - STEP_PX / 2) < 1e-9);
  assert.ok(diagramU(STATIONS, stationU, 0) < stationU[0]);
  assert.ok(diagramU(STATIONS, stationU, 20000) > stationU.at(-1));
});

test('the bands sit side by side, the first on the left of the direction of travel', () => {
  const left = beside({ x: 0, y: 0, angle: 0 }, 10); // travelling right, left is up
  assert.ok(Math.abs(left.x) < 1e-9 && Math.abs(left.y + 10) < 1e-9);
});

test('the track-ahead strip closes in on the mark as the train runs in', () => {
  const brake = 1.3;
  assert.equal(stripWindow(25, 1500, false, brake), 2000);
  assert.equal(stripWindow(20, 600, false, brake), 1000);
  assert.equal(stripWindow(12, 300, false, brake), 500);
  assert.equal(stripWindow(5, 100, false, brake), 250);
  assert.equal(stripWindow(0, -10, false, brake), 250); // a little past the mark
  assert.equal(stripWindow(0, 0, true, brake), 500); // standing at a platform
  // Far from the next stop it looks four service stops ahead, at most 2 km.
  assert.equal(stripWindow(31, 5000, false, brake), 2000);
  assert.equal(stripWindow(10, 5000, false, brake), 250);
  assert.equal(stripWindow(10, null, false, brake), 250); // after the last station
  assert.equal(stepZoom(2000, 1), 1000);
  assert.equal(stepZoom(2000, -1), ZOOMS[0]);
  assert.equal(stepZoom(250, 1), 250);
});

test('the distance scale ticks round distances and names the unit once', () => {
  const ticks = distanceTicks(2000, 'metric');
  assert.deepEqual(ticks.map((t) => t.m), [0, 200, 400, 600, 800, 1000, 1200, 1400, 1600]);
  assert.equal(ticks.at(-1).label, '1.6 km');
  assert.equal(ticks[1].label, '0.2');
  const feet = distanceTicks(1000, 'imperial');
  assert.equal(feet[1].label, '500');
  assert.equal(feet.at(-1).label, '2,500 ft');
});

test('the strip splits the track into tunnel and open runs', () => {
  const kindAt = (s) => (s >= 100 && s < 300 ? 'at_grade' : 'tunnel');
  assert.deepEqual(sectionRuns(kindAt, 0, 400, 50), [
    { from: 0, to: 100, open: false },
    { from: 100, to: 300, open: true },
    { from: 300, to: 400, open: false },
  ]);
});

test('the strip reads the grade off the rail heights', () => {
  const heightAt = (s) => (s < 500 ? s * 0.02 : 10); // 2% up, then level
  const parts = gradeSections(heightAt, 0, 1000, 2);
  assert.ok(Math.abs(parts[0].grade - 0.02) < 1e-9);
  assert.equal(parts[1].grade, 0);
  assert.equal(gradeWords(0.02), '2.0% up');
  assert.equal(gradeWords(-0.014), '1.4% down');
  assert.equal(gradeWords(0.001), 'Level');
});

test('trains on the other track become spans on the player arclengths', () => {
  const running = [{ train: { trip: { id: 'a', cars: 10 }, lengthM: 200 }, s: 1000, standing: false }];
  const spans = otherTrainSpans(running, (s) => 5000 - s); // the other track runs the other way
  assert.deepEqual(spans, [{ id: 'a', front: 4000, rear: 4200, cars: 10, standing: false }]);
});

test('the scale picks a round length in the player units', () => {
  assert.deepEqual(scaleBar(130, 'metric'), { metres: 100, label: '100 m' });
  assert.equal(scaleBar(130, 'imperial').label, '200 ft');
  assert.equal(scaleBar(2500, 'metric').label, '2 km');
});

test('station names shorten as on the BART system map', () => {
  assert.equal(shortName('24th Street / Mission'), '24th St Mission', 'as BART\'s own map writes it');
  assert.equal(shortName('16th Street / Mission'), '16th St Mission');
  assert.equal(shortName('19th Street Oakland'), '19th St/Oakland');
  assert.equal(shortName('12th Street / Oakland City Center'), '12th St/Oakland City Center');
  assert.equal(shortName('West Dublin / Pleasanton'), 'West Dublin/Pleasanton'); // the slash stays
  assert.equal(shortName('Civic Center / UN Plaza'), 'Civic Center/UN Plaza');
  assert.equal(shortName('Montgomery Street'), 'Montgomery St');
  assert.equal(shortName('El Cerrito Del Norte'), 'El Cerrito del Norte', 'as BART writes it');
  assert.equal(shortName('Embarcadero'), 'Embarcadero');
  assert.equal(shortName('San Francisco International Airport'), 'SFO Airport');
});

test('the doors panel shows what the operation allows', () => {
  const dwelling = {
    operation: 'semi',
    phase: 'dwell',
    phaseTime: 20,
    doors: 'open',
    canOpenDoors: false,
    canCloseDoors: true,
  };
  const state = controlsState(dwelling, { platform_side: 'left' });
  assert.equal(state.doorsWord, 'Open');
  assert.equal(state.side, 'Left side');
  assert.equal(state.canClose, true);
  assert.equal(state.note, '16 s of dwell left'); // 20 s less the 4.4 s from the closing announcement to the chime
  assert.equal(controlsState({ ...dwelling, phaseTime: 4 }).note, 'Close the doors to leave'); // boarding is over
  const closing = controlsState({ operation: 'manual', phase: 'doors_closing', doors: 'closing' });
  assert.equal(closing.note, 'Power available once they are closed', 'in manual the train waits for the player');
  assert.equal(controlsState({ operation: 'semi', phase: 'doors_closing', doors: 'closing' }).note, 'The train leaves once the doors are shut');
  assert.equal(controlsState({ operation: 'semi', phase: 'running', doors: 'closed', atMark: true }).note, '', 'the action line asks for the doors');
  const running = { operation: 'semi', phase: 'running', doors: 'closed' };
  assert.equal(controlsState(running, undefined, { platform_side: 'left' }).note, 'Next platform on the left');
  assert.equal(controlsState(running, undefined, { platform_side: 'left' }, true).note, 'Platform on the left', 'arriving');
  assert.equal(controlsState(running, undefined, { platform_side: 'both' }, true).note, 'Platform on both sides');
  assert.equal(controlsState({ ...closing, doors: 'closed' }).side, '');
  assert.equal(controlsState({ operation: 'semi', phase: 'doors_closing', doors: 'closed' }).note, 'Doors closed. The train is about to leave');
  assert.equal(controlsState({ doors: 'nonsense' }).doors, 'closed');
  assert.equal(controlsState({ operation: 'manual', phase: 'doors_closing', held: true, doors: 'closed', canReopenDoors: true }).note, 'Doors closed. Power when ready', '#1779');
});

test('the doors panel lights the one button that is the next step', () => {
  const onMark = { operation: 'semi', phase: 'running', doors: 'closed', atMark: true, canOpenDoors: true };
  assert.equal(controlsState(onMark).next, 'open');
  const dwelling = { operation: 'semi', phase: 'dwell', phaseTime: 20, doors: 'open', canCloseDoors: true };
  assert.equal(controlsState(dwelling).next, null); // the dwell is not up yet
  assert.equal(controlsState({ ...dwelling, phaseTime: 4 }).next, 'close');
  assert.equal(controlsState({ ...onMark, operation: 'auto' }).next, null); // automatic works the doors itself
  assert.equal(controlsState({ phase: 'running', doors: 'closed' }).next, null);
});

test('the instrument cluster helpers', () => {
  assert.equal(notchWords(3), 'Power 3');
  assert.equal(notchWords(0), 'Coast');
  assert.equal(notchWords(-5), 'Brake 5');
  assert.equal(commandInForce({ limits: false, operation: 'manual' }), false);
  assert.equal(commandInForce({ limits: false, operation: 'semi' }), true);
  assert.equal(commandInForce({ limits: true, operation: 'manual' }), true);
});

test('the train reads as power, coast, brake, holding, or the brake that has acted', () => {
  const train = (more) => ({ v: 20, effort: 0, brakeElectric: 0, brakeFriction: 0, ...more });
  assert.equal(effortWords(train({ effort: 0.62 })), 'Power 60%'); // to the nearest 5, so the figure holds still
  assert.equal(effortWords(train({ effort: 0.01 })), 'Power 5%'); // never "Power 0%"
  assert.equal(effortWords(train()), 'Coasting');
  assert.equal(effortWords(train({ effort: -0.4, brakeElectric: 0.4 })), 'Brake 40%');
  assert.equal(effortWords(train({ effort: -0.8, brakeElectric: 0.5, brakeFriction: 0.3 })), 'Brake 80%');
  assert.equal(effortWords(train({ v: 0, effort: -1, brakeFriction: 1 })), 'Holding');
  assert.equal(effortWords(train({ v: 0 })), 'Stopped');
  assert.equal(effortWords(train({ penalty: true, brakeFriction: 1 })), 'Penalty brake');
  assert.equal(effortWords(train({ emergency: true, brakeFriction: 1 })), 'Emergency brake');
});

test('run messages give stop distances in the player\'s units', () => {
  assert.equal(inUnits('Doors open at Ashby. Stopped 0.3 m past the mark.', 'imperial'), 'Doors open at Ashby. Stopped 1.0 ft past the mark.');
  // The run gives the stop to the millimetre, so that these are the feet the results show for it.
  assert.equal(inUnits('Stopped 0.125 m short of the mark.', 'imperial'), 'Stopped 0.4 ft short of the mark.');
  assert.equal(inUnits('Stopped 0.125 m short of the mark.', 'metric'), 'Stopped 0.1 m short of the mark.');
  assert.equal(inUnits('Overshot Ashby by 2.5 m. Doors stay closed.', 'metric'), 'Overshot Ashby by 2.5 m. Doors stay closed.');
  assert.equal(inUnits('Doors closed. You have the train.', 'imperial'), 'Doors closed. You have the train.');
});

test('the automatic operation label waits for a new state to hold, but shows a stop or a hold at once', () => {
  const label = steadyLabel(0.5, new Set(['Station stop', 'Holding']));
  const frame = 1 / 60;
  assert.equal(label('Coasting', frame), 'Coasting');
  for (let i = 0; i < 6; i++) assert.equal(label('Braking', frame), 'Coasting', 'a tenth of a second of Braking does not show');
  assert.equal(label('Coasting', frame), 'Coasting');
  let shown;
  for (let i = 0; i < 31; i++) shown = label('Braking', frame);
  assert.equal(shown, 'Braking', 'half a second of Braking does');
  assert.equal(label('Station stop', frame), 'Station stop', 'a station stop shows at once');
  assert.equal(label('Holding', frame), 'Holding');
});

test('nothing on the HUD or the results judges the player\'s train against the timetable', () => {
  const page = readFileSync(new URL('../index.html', import.meta.url), 'utf8');
  for (const id of ['delay', 'next-due']) assert.ok(!page.includes(`id="${id}"`), id);
  assert.ok(!/<th[^>]*>Timetable<\/th>/.test(page), 'no timetable column in the results');
  assert.equal(hud.delayWords, undefined);
  const source = readFileSync(new URL('../src/hud.js', import.meta.url), 'utf8');
  assert.ok(!/'On time'|\b(late|early)'|Due \$\{|Expected/.test(source));
  // BART's times are information, headed as the timetable they are, and no column asks for a time (checker).
  assert.ok(!/'Due'/.test(source), 'no Due heading');
  assert.match(source, /setText\(head\.name, 'BART timetable'\)/);
  // The stopwatch says what it counts.
  assert.match(source, /running \? 'Since the last stop' : 'Trip so far'/);
});

test('the doors panel names the side once the train is close to the platform', () => {
  const running = { phase: 'running', doors: 'closed', operation: 'semi' };
  assert.equal(controlsState(running, undefined, { platform_side: 'left' }).note, 'Next platform on the left');
  assert.equal(controlsState(running, undefined, { platform_side: 'both' }).note, 'Next platform on both sides');
});

test('the line under the speed limit gives its reason, at the end of the track too', () => {
  const run = { train: { s: 1000 }, limits: false, operation: 'manual', endInForce: false, speedCommand: 16 };
  const lower = { s0: 1140, words: '18' };
  assert.match(limitNote(run, lower, 'imperial'), /^18 in \d+ ft$/);
  assert.equal(limitNote(run, null, 'imperial'), 'Advice only');
  assert.equal(limitNote({ ...run, limits: true }, null, 'imperial'), '');
  // At the SFO mark the limit was 0 on screen and a little more than 0 in the run.
  assert.equal(limitNote({ ...run, endInForce: true, speedCommand: 0.1 }, null, 'imperial'), 'End of track ahead');
});

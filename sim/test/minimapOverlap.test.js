// The route map (ui/lineDiagram.js) must never draw one thing over another: no name over a
// band, a branch, the other trains' lane or another name, no distance over any of those, and
// no two bands that touch, cross or fold over themselves on a tight curve. Checked for both
// drivable lines in both directions, over the whole line, whichever station the trip starts
// from. Run with `npm test` in sim/.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { LINES } from '../src/ui/bartNetwork.js';
import {
  BAND_PX,
  beside,
  boxesMeet,
  boxMeetsStrokes,
  diagramLayout,
  EDGE_PX,
  LINE_ORDER,
  placeLabels,
  straightStretches,
  strokeSamples,
} from '../src/ui/lineDiagram.js';
import { typeWidth } from './mapType.js';

const MARK_RADIUS_PX = 2.4; // another train's dot (minimap.js OTHER_DOT_PX)
const MARGIN = 1.03; // over the measured widths, for kerning and rounding
const wrap = (a) => Math.atan2(Math.sin(a), Math.cos(a));
const measure = (text, bold, size) => typeWidth(text, size) * MARGIN;

/** A trip along a line: its stations from `from` to `to` in LINES order (reversed when from > to). */
function trip(line, from, to) {
  const codes = LINES[line];
  const picked = from <= to ? codes.slice(from, to + 1) : codes.slice(to, from + 1).reverse();
  return picked.map((code, i) => ({ name: code, gtfs_stop_id: `${code}-1`, s_center: i * 1000 }));
}

const TRIPS = [
  ['Red toward Richmond', 'red', 0, LINES.red.length - 1],
  ['Red toward Millbrae', 'red', LINES.red.length - 1, 0],
  ['Yellow toward Antioch', 'yellow', 0, LINES.yellow.length - 1],
  ['Yellow toward SFO', 'yellow', LINES.yellow.length - 1, 0],
];

for (const [name, line, from, to] of TRIPS) {
  const layout = diagramLayout(trip(line, from, to), line);
  const labels = placeLabels(layout, measure);
  const samples = strokeSamples(layout);

  test(`${name}: every station is named, and no name or distance touches a line or another name`, () => {
    const names = labels.map((l) => l.name);
    layout.stops.forEach((stop, i) => assert.ok(names[i], `${stop.label} has no name`));
    for (const [i, box] of names.entries()) {
      assert.ok(!boxMeetsStrokes(box, samples), `${layout.stops[i].label}'s name touches a line`);
      for (let j = i + 1; j < names.length; j++) assert.ok(!boxesMeet(box, names[j]), `${layout.stops[i].label} and ${layout.stops[j].label} overlap`);
    }
    for (const [i, { tag }] of labels.entries()) {
      if (!tag) continue; // no room for the distance: the next stop sign shows it
      assert.ok(!boxMeetsStrokes(tag, samples), `the distance to ${layout.stops[i].label} touches a line`);
      for (const [j, box] of names.entries()) assert.ok(!boxesMeet(tag, box), `the distance to ${layout.stops[i].label} covers ${layout.stops[j].label}`);
    }
    // At most a few stations go without a distance beside them (where a curve leaves no room).
    assert.ok(labels.filter((l) => !l.tag).length <= 2, 'too many stations without room for the distance');
  });

  // The row of dots is square to the line, and the name must not sit level with another station's dot,
  // so it is at the height of the dot at its own end of the row.
  test(`${name}: a station's dots stand square to the line, each on its band, and its name is level with the dot beside it`, () => {
    layout.stops.forEach((stop, i) => {
      const { name: box, side } = labels[i];
      const dots = layout.dotsAt(i);
      const point = layout.pointAt(stop.u);
      assert.deepEqual(dots.map((dot) => dot.line), layout.linesAt(i), `${stop.label}: a dot for each line`);
      for (const dot of dots) {
        const along = (dot.x - point.x) * Math.cos(point.angle) + (dot.y - point.y) * Math.sin(point.angle);
        assert.ok(Math.abs(along) < 0.1, `${stop.label}: the ${dot.line} dot is ${along} px along the line from the row`);
        const onBand = beside(point, layout.offsetAt(dot.line, stop.u));
        assert.ok(Math.hypot(dot.x - onBand.x, dot.y - onBand.y) < 0.1, `${stop.label}: the ${dot.line} dot is off its band`);
      }
      assert.ok(side === 'left' || side === 'right', `${stop.label} is named ${side}`);
      const nearest = dots.reduce((a, b) => ((side === 'left' ? b.x < a.x : b.x > a.x) ? b : a));
      assert.ok(Math.abs(nearest.y - (box.y0 + box.y1) / 2) < 1, `${stop.label}: its name is not level with its ${nearest.line} dot`);
    });
  });

  test(`${name}: two stations' dots never crowd together, not even inside a turn`, () => {
    for (let i = 1; i < layout.stops.length; i++) {
      const apart = Math.min(...layout.dotsAt(i - 1).flatMap((a) => layout.dotsAt(i).map((b) => Math.hypot(a.x - b.x, a.y - b.y))));
      assert.ok(apart >= 18, `${layout.stops[i - 1].label} and ${layout.stops[i].label}: dots ${apart.toFixed(1)} px apart`);
    }
  });

  // Names alternated sides along a straight stretch. They now change side only where the line bends.
  test(`${name}: a train on the other track is never drawn on a band, not even where a line ends`, () => {
    const bands = [];
    for (let u = layout.start; u <= layout.end; u += 1) {
      for (const band of LINE_ORDER) {
        const offset = layout.offsetAt(band, u);
        if (offset !== null) bands.push(beside(layout.pointAt(u), offset));
      }
    }
    let last = null;
    for (let u = layout.start; u <= layout.end; u += 1) {
      const mark = beside(layout.pointAt(u), layout.laneOffset(u));
      const gap = Math.min(...bands.map((p) => Math.hypot(p.x - mark.x, p.y - mark.y))) - EDGE_PX - MARK_RADIUS_PX;
      assert.ok(gap > 0, `${gap.toFixed(1)} px between a train and a band at u ${u.toFixed(0)}`);
      if (last) assert.ok(Math.hypot(mark.x - last.x, mark.y - last.y) < 4, `the lane jumps at u ${u.toFixed(0)}`);
      last = mark;
    }
  });

  test(`${name}: along each straight stretch every name is on the same side`, () => {
    for (const stretch of straightStretches(layout)) {
      const sides = new Set(stretch.map((i) => labels[i].side));
      assert.equal(sides.size, 1, `${stretch.map((i) => layout.stops[i].label).join(', ')} are named on ${[...sides].join(' and ')}`);
    }
  });

  test(`${name}: the bands keep their order, never touch, and never fold over on a curve`, () => {
    for (let u = layout.start; u <= layout.end; u += 1) {
      const offsets = LINE_ORDER.map((band) => layout.offsetAt(band, u)).filter((d) => d !== null);
      // In LINE_ORDER the offsets fall (or, on a line run south, rise) steadily: no two cross.
      const steps = offsets.slice(1).map((d, k) => offsets[k] - d);
      assert.ok(steps.every((s) => s > 0) || steps.every((s) => s < 0), `bands cross at u ${u}`);
      assert.ok(steps.every((s) => Math.abs(s) >= BAND_PX + 1), `bands touch at u ${u}`);
      // The inner edge of the outermost band on the inside of a curve keeps a real radius.
      const turn = wrap(layout.pointAt(u + 0.5).angle - layout.pointAt(u - 0.5).angle);
      if (Math.abs(turn) > 1e-9) {
        const radius = 1 / turn; // positive turning right (y down), where the bands left of travel are outside
        const inside = turn > 0 ? Math.min(...offsets) : Math.max(...offsets);
        assert.ok((radius + inside) * Math.sign(radius) > EDGE_PX + 2, `the bands fold over at u ${u}`);
      }
    }
  });
}

test('the map is the same whatever station the trip starts from', () => {
  const whole = diagramLayout(trip('red', 0, LINES.red.length - 1), 'red');
  const part = diagramLayout(trip('red', LINES.red.indexOf('M10'), LINES.red.length - 1), 'red');
  assert.deepEqual(part.stops.map((s) => s.u), whole.stops.map((s) => s.u));
  assert.deepEqual(part.pointAt(500), whole.pointAt(500));
  assert.deepEqual(part.stationU, whole.stationU.slice(LINES.red.indexOf('M10')));
});

// West Oakland and 12th Street are one step apart and the lines change at both, and the bands jumped sideways between them.
test('a band that carries on never jumps sideways', () => {
  for (const [name, line, from, to] of TRIPS) {
    const layout = diagramLayout(trip(line, from, to), line);
    for (const band of LINE_ORDER) {
      for (let u = layout.start; u < layout.end; u += 0.5) {
        const [a, b] = [layout.offsetAt(band, u), layout.offsetAt(band, u + 0.5)];
        if (a !== null && b !== null) assert.ok(Math.abs(a - b) < 1, `${name}: the ${band} band jumps ${Math.abs(a - b)} px at u ${u}`);
      }
    }
  }
});

test('a turn is an arc, not a kink', () => {
  for (const line of ['red', 'yellow']) {
    const layout = diagramLayout(trip(line, 0, LINES[line].length - 1), line);
    for (const bend of layout.bends) assert.ok(bend.arc >= 28 - 1e-9, `a ${line} bend turns in ${bend.arc} px`);
    // Direction never jumps between two points 1 px apart.
    for (let u = layout.start; u < layout.end; u += 1) assert.ok(Math.abs(wrap(layout.pointAt(u + 1).angle - layout.pointAt(u).angle)) < 0.03, `kink at u ${u}`);
  }
});

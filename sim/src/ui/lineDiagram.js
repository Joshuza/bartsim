// The layout of the route map (ui/minimap.js), with no DOM, so node tests it
// (test/hud.test.js and test/minimapOverlap.test.js).
//
// The map's design follows the route-map graphic in the corner of a cab-view film:
// BART's lines as parallel coloured bands, the station names stacked beside
// them, a marker for the train, and the whole map scrolling along with the ride. Like that
// graphic, and like BART's own system map (https://www.bart.gov/system-map), it is a diagram,
// not a street map: stations are evenly spaced along the line (but for the long legs, one between two
// stations where lines change, and one round a tight turn), the line runs in a few straight stretches, and it turns from one to the next through a small arc. The map on the screens beside
// the doors of BART's newer cars is drawn this way, with every stretch level, upright or at 45 degrees
// (photo: https://www.bart.gov/sites/default/files/images/basic_page/PassengerInformationScreens.jpg).
//
// The map always shows the whole line being driven, end to end, in the order the train runs
// (bartNetwork.js LINES), whichever station the trip starts from, so its shape never changes
// with the trip. Stations outside the trip are drawn too: the line carries on past them.
//
// The shape comes from the stations' places (bartNetwork.js, from BART's GTFS feed): the
// line's stations are thinned to the few corners where it changes direction (SIMPLIFY_M),
// and each stretch between corners is turned to the nearest multiple of 45 degrees: up and to
// the left on the Peninsula, up and to the right through San Francisco, level through the
// Transbay Tube, up through Oakland and Berkeley. A stretch of stations is never level, so its
// names stack in a column beside it; only a long leg inside the line (the tube) is, and its ends
// are always corners. At each corner the line turns
// through an arc of BEND_RADIUS_PX, at least MIN_ARC_PX long, as wide as the room to the
// next corner allows; a corner beside a long leg turns inside that leg, so the stations at
// its ends sit on their steep stretches.
//
// A station's dots stand in a row square to the line, one on each band, as on BART's own map. On a slanted stretch the
// row slants too, so the name goes at the height of the dot nearest to it, the end of the row on its side.
//
// Which lines' bands run along each stretch comes from the same feed: the lines whose
// trains run between those two stations. Where the lines change at a station, the bands
// that carry on close up or spread out just before or after it, a line that leaves turns off after its dot
// toward where it goes next, and one that joins comes in from where it came from.
//
// placeLabels() then puts each station's name, and the distance shown beside the next stop,
// where nothing else is drawn: beside the bands on the station's row, on whichever side is
// clear, and never over a band, a branch, the other trains' lane or another name.
//
// Distances along the diagram are "u", in diagram pixels from the line's first station. A
// point of the diagram is { x, y, angle } in diagram pixels (y down), angle the direction of travel.
import { LEGS, LINES, STATIONS } from './bartNetwork.js';
import { shortName } from './mapGeometry.js';

export const STEP_PX = 28; // between two stations, along the line
const LONG_LEG_M = 8000; // a leg longer than this in a straight line (the Transbay Tube is 9.1 km) is drawn longer...
const LONG_LEG_STEPS = 4.5; // ...this many steps: its two ends and their names just fit across the map together (mapWindow.js)
const CHANGE_LEG_STEPS = 2; // from a station where a line leaves to one where another joins: room for the first to go before the bands move over
const TURN_LEG_STEPS = 44 / STEP_PX; // a leg on a turn that would bring its two stations' dots closer than DOT_ROOM_PX on the inside bands
const DOT_ROOM_PX = 18;
export const BAND_PX = 8; // each band's width
export const BAND_GAP_PX = 10; // between the middles of two bands side by side
export const EDGE_PX = BAND_PX / 2 + 1.5; // from the middle of a band to the outer edge of its dark edge
const LANE_PX = BAND_GAP_PX + 8; // the other trains' lane, outside the bands on the right
const LANE_MARK_PX = 8; // the other trains' marks are this wide
const LANE_CLEAR_PX = 14; // the lane is already clear of a band this far before the band starts or after it ends
const LANE_MOVE_PX = 36; // and moves in or out over this much more
// The bands from left to right across the line, as in the film's graphic, with Orange beside
// Red: north of MacArthur they share the Richmond line and Yellow turns off to the right.
export const LINE_ORDER = ['red', 'orange', 'yellow', 'blue', 'green'];
const SIMPLIFY_M = 1500; // a station this close to the straight line between two corners is not a corner
const ANGLE_STEP = Math.PI / 4; // directions are multiples of 45 degrees
const STEEPEST_SIN = Math.sin(Math.PI / 4) - 1e-9; // a stretch of stations is at least 45 degrees steep
const BEND_RADIUS_PX = 48; // a corner is a circular arc of this radius...
const MIN_ARC_PX = STEP_PX / 2; // ...and at least this long
const END_PX = 10; // the bands run on this far past the line's end stations
const CHANGE_PX = 22; // bands close up or spread out over this much line at a station where the lines change
const BRANCH_PX = 28; // a line that leaves or joins is drawn this far off the route
const BRANCH_TURN_PX = 18; // turning off over this much of it
const BRANCH_ANGLE = Math.PI / 4; // to this angle from the route, on the side where it really goes
const SAMPLE_PX = 2;
const M_PER_DEG_LAT = 110540;
const M_PER_DEG_LON_EQUATOR = 111320;

// Labels.
export const NAME_PX = 14; // the names' type size; the next stop's is bold
export const TAG_PX = 12; // the distance to the next stop
const NAME_BOX_PX = NAME_PX + 2; // a name's box, top to bottom, with its dark outline
export const TAG_PAD_PX = 5; // between the distance and the sides of its plate
const TAG_BOX_PX = TAG_PX + 6;
const TAG_SAMPLES = ['00.0 km', '00.0 mi', '000 ft', '000 m', '00.0 ft']; // the widest distances it shows
const NAME_GAP_PX = 6; // between a label and the bands
const LABEL_PAD_PX = 2; // labels keep this far from each other and from any line
const NEAR_NAME_PX = 48; // a name further than this from its station's nearest dot reads as another's
const LOCAL_PX = 2 * STEP_PX; // the bands this far along the line either way decide where a label's row starts

/** The BART station a centerline station is: its code is its platform's GTFS stop id before the dash. */
function networkStation(station) {
  const code = station.gtfs_stop_id?.split('-')[0];
  if (!STATIONS[code]) throw new Error(`The route map has no place for ${station.name} (GTFS stop ${station.gtfs_stop_id})`);
  return code;
}

/** Each station's place in metres east and north, flat over the few tens of kilometres of the map. */
function placesM(codes) {
  const lat0 = (STATIONS[codes[0]].lat * Math.PI) / 180;
  return codes.map((code) => [STATIONS[code].lon * M_PER_DEG_LON_EQUATOR * Math.cos(lat0), STATIONS[code].lat * M_PER_DEG_LAT]);
}

/** The direction on screen (y down) from one place to another, east and north in metres. */
const screenAngle = ([x0, y0], [x1, y1]) => -Math.atan2(y1 - y0, x1 - x0);
/** An angle brought into -pi..pi. */
const wrap = (a) => Math.atan2(Math.sin(a), Math.cos(a));

/**
 * The corners of a line through points: Ramer-Douglas-Peucker, keeping the first and last
 * and any in `fixed`.
 */
export function corners(points, toleranceM = SIMPLIFY_M, fixed = []) {
  const keep = (i, j) => {
    const [ax, ay] = points[i];
    const [dx, dy] = [points[j][0] - ax, points[j][1] - ay];
    const length = Math.hypot(dx, dy) || 1;
    let far = -1;
    let farM = toleranceM;
    for (let k = i + 1; k < j; k++) {
      const off = Math.abs(dx * (points[k][1] - ay) - dy * (points[k][0] - ax)) / length;
      if (off > farM) [far, farM] = [k, off];
    }
    return far === -1 ? [i, j] : [...keep(i, far).slice(0, -1), ...keep(far, j)];
  };
  if (points.length < 2) return [0];
  const ends = [...new Set([0, ...fixed, points.length - 1])].sort((a, b) => a - b);
  return [0, ...ends.slice(1).flatMap((j, k) => keep(ends[k], j).slice(1))];
}

/** A direction made at least 45 degrees steep, keeping whether it heads up or down, left or right. */
function steepened(angle) {
  if (Math.abs(Math.sin(angle)) >= STEEPEST_SIN) return angle;
  const quarter = Math.cos(angle) >= 0 ? Math.PI / 4 : (3 * Math.PI) / 4;
  return Math.sin(angle) <= 0 ? -quarter : quarter;
}

/** The lines whose trains run between two BART stations, in LINE_ORDER. */
function linesBetween(a, b) {
  const leg = LEGS.find(([x, y]) => (x === a && y === b) || (x === b && y === a));
  return LINE_ORDER.filter((line) => leg?.[2].includes(line));
}

/** The station a line goes to from code, other than any in `not`, or null where it ends. */
function onwardStation(code, line, not) {
  const leg = LEGS.find(([a, b, lines]) => lines.includes(line) && (a === code || b === code) && !not.includes(a === code ? b : a));
  return leg ? (leg[0] === code ? leg[1] : leg[0]) : null;
}

/**
 * The whole line's stations in the order the trip runs: LINES[line], turned round when the
 * trip's stations come in the other order.
 */
function lineStations(line, tripCodes) {
  const stops = LINES[line];
  if (!stops) throw new Error(`The route map knows no ${line} line`);
  const at = tripCodes.map((code) => stops.indexOf(code));
  const missing = tripCodes.find((code, i) => at[i] === -1);
  if (missing) throw new Error(`The ${line} line does not call at ${STATIONS[missing]?.name ?? missing}`);
  return at.at(-1) < at[0] ? [...stops].reverse() : [...stops];
}

/** Where a band sits sideways among the lines on a stretch: positive is left of the direction of travel. */
function bandOffset(lines, line) {
  return ((lines.length - 1) / 2 - lines.indexOf(line)) * BAND_GAP_PX;
}

/** From 0 to 1 as t does, starting and ending gently, and level before and after. */
const smoothstep = (t) => {
  const held = Math.min(1, Math.max(0, t));
  return held * held * (3 - 2 * held);
};

/**
 * Changes that run into each other, made one: the bands that carry on move straight from
 * their places before the first to their places after the last.
 * @param {{from: number, to: number, holdFrom: number, holdTo: number, was: string[], now: string[]}[]} changes in order along the line:
 *   the move runs from `from` to `to`, and the change rules the bands' places from holdFrom to holdTo
 */
function mergeOverlaps(changes) {
  return changes.reduce((merged, change) => {
    const last = merged.at(-1);
    if (!last || change.from >= last.to) return [...merged, change];
    return [...merged.slice(0, -1), { ...last, to: change.to, holdTo: change.holdTo, now: change.now }];
  }, []);
}

/**
 * Each corner's arc: as long as BEND_RADIUS_PX asks, or MIN_ARC_PX for a small turn, but no
 * longer than the room to the corners either side (each arc takes at most half of the line
 * between it and the next) or past the line's ends. A corner beside a long leg turns inside
 * that leg, taking at most half of it, so the station at its end stays on its steep stretch.
 */
function placeBends(cornerAt, stationU, stretches, isLong, endU) {
  const bends = [];
  let from = stretches[0].angle; // each turn starts where the last one ended, never a whole turn away
  cornerAt.slice(1, -1).forEach((i, k) => {
    const turn = wrap(stretches[k + 1].angle - stretches[k].angle);
    if (Math.abs(turn) < 1e-9) return;
    const anchor = isLong(i) ? 'after' : isLong(i - 1) ? 'before' : 'centre';
    bends.push({ at: stationU[i], anchor, from, turn, want: Math.max(MIN_ARC_PX, BEND_RADIUS_PX * Math.abs(turn)) });
    from += turn;
  });
  return bends.map((bend, k) => {
    const before = bend.at - (bends[k - 1]?.at ?? 0);
    const after = (bends[k + 1]?.at ?? endU) - bend.at;
    const room = {
      after: after / 2,
      before: before / 2,
      centre: Math.min(k > 0 ? before : 2 * before, k < bends.length - 1 ? after : 2 * after),
    }[bend.anchor];
    const arc = Math.min(bend.want, room);
    const lo = { after: bend.at, before: bend.at - arc, centre: bend.at - arc / 2 }[bend.anchor];
    return { u: lo + arc / 2, lo, arc, from: bend.from, turn: bend.turn };
  });
}

/**
 * The route map's layout for a trip.
 * @param {{name: string, s_center: number, gtfs_stop_id: string}[]} stations the trip's stations, in route order
 * @param {string} line the line being driven ('red', 'yellow')
 * @returns the layout: `stops` every station of the line [{ code, label, u, trip }] (trip: the
 *   station's index among `stations`, or -1), `stationU` the trip's stations' u, the bends, the
 *   branches, the lines on each leg (legLines[k] runs from stop k - 1 to k), and pointAt, offsetAt and dotsAt
 */
export function diagramLayout(stations, line) {
  const tripCodes = stations.map(networkStation);
  const codes = lineStations(line, tripCodes);
  const places = placesM(codes);
  // The bands keep their order on the map whichever way the train runs: Red on the west side.
  // Offsets are to the left of the direction of travel, so a line run south has them mirrored.
  // The line being driven runs down the middle, so where others join or leave they move over, not it.
  const mirror = places.at(-1)[1] < places[0][1] ? -1 : 1;
  const offsetIn = (lines, band) => mirror * (bandOffset(lines, band) - bandOffset(lines, line));

  // The lines on each leg: legLines[k] runs from stop k - 1 to k. The short ends past the
  // line's first and last stations carry the lines of the leg beside them.
  const inner = codes.slice(1).map((code, i) => linesBetween(codes[i], code));
  const legLines = [inner[0], ...inner, inner.at(-1)];
  const leavingAt = (i) => legLines[i].filter((l) => !legLines[i + 1].includes(l));
  const joiningAt = (i) => legLines[i + 1].filter((l) => !legLines[i].includes(l));

  const legM = (i) => Math.hypot(places[i + 1][0] - places[i][0], places[i + 1][1] - places[i][1]);
  const isLong = (i) => i >= 0 && i < codes.length - 1 && legM(i) > LONG_LEG_M; // the leg from stop i to i + 1
  // The straight stretches between corners, each at its direction, and the arcs between them.
  const longLegEnds = codes.flatMap((_, i) => (isLong(i) ? [i, i + 1] : []));
  const cornerAt = corners(places, SIMPLIFY_M, longLegEnds);
  const stretches = cornerAt.slice(0, -1).map((i, k) => {
    const angle = Math.round(screenAngle(places[i], places[cornerAt[k + 1]]) / ANGLE_STEP) * ANGLE_STEP;
    // Only a long leg inside the line may run level (the tube): at the line's ends a station needs a steep stretch for its name.
    const mayBeLevel = isLong(i) && cornerAt[k + 1] === i + 1 && i > 0 && i + 1 < codes.length - 1;
    return { angle: mayBeLevel ? angle : steepened(angle) };
  });
  /** How much shorter the leg from stop i to i + 1 is on its innermost band than on the driven line, where the line turns at one of its ends. */
  const squeezePx = (i) => Math.max(...[i, i + 1].map((corner) => {
    const k = cornerAt.indexOf(corner);
    if (k < 1 || k >= stretches.length) return 0;
    const turn = wrap(stretches[k].angle - stretches[k - 1].angle);
    const inside = Math.max(0, ...legLines[i + 1].map((band) => -Math.sign(turn) * offsetIn(legLines[i + 1], band))); // turning right, the bands right of travel
    return (inside / BEND_RADIUS_PX) * Math.min(STEP_PX, (BEND_RADIUS_PX * Math.abs(turn)) / 2);
  }));
  const legSteps = (i) => {
    if (isLong(i)) return LONG_LEG_STEPS;
    if (leavingAt(i).length && joiningAt(i + 1).length) return CHANGE_LEG_STEPS;
    return STEP_PX - squeezePx(i) < DOT_ROOM_PX ? TURN_LEG_STEPS : 1;
  };
  const stopU = [0];
  for (let i = 0; i < codes.length - 1; i++) stopU.push(stopU[i] + STEP_PX * legSteps(i));

  const bends = placeBends(cornerAt, stopU, stretches, isLong, stopU.at(-1));

  /** The direction of travel at u: each stretch's angle, turning through a circular arc at each bend. */
  const angleAt = (u) => {
    let angle = stretches[0].angle;
    for (const bend of bends) {
      if (u <= bend.lo) break;
      angle = bend.from + bend.turn * Math.min(1, (u - bend.lo) / bend.arc);
    }
    return angle;
  };

  // Walk the line in small steps from one end to the other.
  const walkedFrom = -END_PX;
  const samples = [];
  let x = walkedFrom * Math.cos(stretches[0].angle);
  let y = walkedFrom * Math.sin(stretches[0].angle);
  for (let u = walkedFrom; u <= stopU.at(-1) + END_PX + SAMPLE_PX; u += SAMPLE_PX) {
    samples.push({ u, x, y, angle: angleAt(u) });
    const mid = angleAt(u + SAMPLE_PX / 2);
    x += SAMPLE_PX * Math.cos(mid);
    y += SAMPLE_PX * Math.sin(mid);
  }

  /** The point of the line at u (clamped a little past its ends). */
  function pointAt(u) {
    const i = Math.min(samples.length - 2, Math.max(0, Math.floor((u - walkedFrom) / SAMPLE_PX)));
    const a = samples[i];
    const b = samples[i + 1];
    const t = Math.min(1, Math.max(0, (u - a.u) / SAMPLE_PX));
    return { x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t, angle: a.angle + (b.angle - a.angle) * t };
  }

  // Where the lines change at a station, the bands that carry on move over CHANGE_PX of line:
  // just before the joining line's dot, so the gap is open when it comes in; just after the
  // leaving line's dot, so it leaves from where it ran; across the station when both.
  const changes = mergeOverlaps(stopU.flatMap((at, i) => {
    const [was, now] = [legLines[i], legLines[i + 1]];
    const joins = joiningAt(i).length > 0;
    const leaves = leavingAt(i).length > 0;
    if (!joins && !leaves) return [];
    const from = joins && leaves ? at - CHANGE_PX / 2 : joins ? at - CHANGE_PX : at;
    const to = from + CHANGE_PX;
    return [{ from, to, holdFrom: Math.min(from, at), holdTo: Math.max(to, at), was, now }];
  }));

  /** The leg u falls on, as an index into legLines. */
  const legAt = (u) => {
    let k = 0;
    while (k < stopU.length && stopU[k] <= u) k++;
    return k;
  };

  /** A line's band's sideways offset at u, or null where the line does not run between the stations there. */
  function offsetAt(band, u) {
    for (const change of changes) {
      if (u >= change.holdFrom && u < change.holdTo && change.was.includes(band) && change.now.includes(band)) {
        const t = smoothstep((u - change.from) / (change.to - change.from));
        return offsetIn(change.was, band) * (1 - t) + offsetIn(change.now, band) * t;
      }
    }
    const lines = legLines[legAt(u)];
    if (lines.includes(band)) return offsetIn(lines, band);
    // A line that ends or starts at a station runs right up to it.
    const i = stopU.indexOf(u);
    if (i !== -1 && legLines[i].includes(band)) return offsetAt(band, u - 1e-6);
    return null;
  }

  const start = -END_PX;
  const end = stopU.at(-1) + END_PX;
  const linesAt = (i) => LINE_ORDER.filter((l) => legLines[i].includes(l) || legLines[i + 1].includes(l));

  // The lines that leave or join the line: a short band turning off from the station toward
  // the next station that line goes to, drawn as points from the station outward.
  const branches = [];
  stopU.forEach((at, i) => {
    for (const [band, leaving] of [...leavingAt(i).map((l) => [l, true]), ...joiningAt(i).map((l) => [l, false])]) {
      const to = onwardStation(codes[i], band, [codes[i - 1], codes[i + 1]].filter(Boolean));
      if (!to) continue;
      const point = pointAt(at);
      const heading = leaving ? point.angle : point.angle + Math.PI; // out along the line, forward or back
      const [here, there] = placesM([codes[i], to]);
      const side = Math.sign(wrap(screenAngle(here, there) - heading)) || 1;
      let p = beside(point, offsetAt(band, at));
      const points = [[p.x, p.y]];
      for (let d = 0; d < BRANCH_PX; d += SAMPLE_PX) {
        const angle = heading + side * BRANCH_ANGLE * Math.min(1, (d + SAMPLE_PX / 2) / BRANCH_TURN_PX);
        p = { x: p.x + SAMPLE_PX * Math.cos(angle), y: p.y + SAMPLE_PX * Math.sin(angle) };
        points.push([p.x, p.y]);
      }
      branches.push({ line: band, stop: i, u: at, leaving, points });
    }
  });

  const stops = codes.map((code, i) => {
    const trip = tripCodes.indexOf(code);
    return { code, u: stopU[i], trip, label: shortName(trip === -1 ? STATIONS[code].name : stations[trip].name) };
  });

  /** The bands' sideways offsets either side at u: the outermost on the left and on the right. */
  function outerOffsets(u) {
    const offsets = LINE_ORDER.map((band) => offsetAt(band, u)).filter((d) => d !== null);
    return offsets.length ? [Math.max(...offsets), Math.min(...offsets)] : [0, 0];
  }

  // The other trains' lane, right of the bands, worked out once for the whole line. Where a band
  // ends or starts the lane goes round its end, so a train there is not drawn on the band.
  const right = [];
  for (let u = start; u <= end + SAMPLE_PX; u += SAMPLE_PX) right.push(outerOffsets(Math.min(u, end))[1]);
  const lane = right.map((here, k) => {
    let outermost = here;
    for (let step = 1; step * SAMPLE_PX < LANE_CLEAR_PX + LANE_MOVE_PX; step++) {
      const pull = 1 - smoothstep((step * SAMPLE_PX - LANE_CLEAR_PX) / LANE_MOVE_PX);
      for (const there of [right[k - step], right[k + step]]) {
        if (there < here) outermost = Math.min(outermost, here + (there - here) * pull);
      }
    }
    return outermost - LANE_PX / 2 - BAND_PX / 2;
  });

  /** The other trains' lane at u: its sideways offset. */
  function laneOffset(u) {
    const at = Math.min(lane.length - 1, Math.max(0, (u - start) / SAMPLE_PX));
    const k = Math.min(lane.length - 2, Math.floor(at));
    return lane[k] + (lane[k + 1] - lane[k]) * (at - k);
  }

  return {
    line,
    stops,
    stationU: tripCodes.map((code) => stopU[codes.indexOf(code)]),
    start,
    end,
    bends,
    branches,
    legLines,
    pointAt,
    offsetAt,
    outerOffsets,
    laneOffset,
    /** The lines at stop i: every line on the leg either side of it. */
    linesAt,
    /** Stop i's dots, one on each of its lines' bands, in a row square to the line: [{ line, x, y }]. */
    dotsAt: (i) => linesAt(i).map((band) => {
      const { x: dotX, y: dotY } = beside(pointAt(stopU[i]), offsetAt(band, stopU[i]));
      return { line: band, x: dotX, y: dotY };
    }),
  };
}

/**
 * Everything the map draws along the line, as circles every couple of pixels: each band with
 * its dark edge, the branches, and the other trains' lane. Labels keep clear of all of them.
 * @returns {{x: number, y: number, r: number, u: number}[]}
 */
export function strokeSamples(layout) {
  const out = [];
  for (let u = layout.start; u <= layout.end; u += SAMPLE_PX) {
    const point = layout.pointAt(u);
    for (const band of LINE_ORDER) {
      const offset = layout.offsetAt(band, u);
      if (offset !== null) out.push({ ...beside(point, offset), r: EDGE_PX, u });
    }
    out.push({ ...beside(point, layout.laneOffset(u)), r: LANE_MARK_PX / 2 + 1.5, u });
  }
  for (const branch of layout.branches) for (const [x, y] of branch.points) out.push({ x, y, r: EDGE_PX, u: branch.u });
  return out;
}

/** How far a box { x0, y0, x1, y1 } is from a point; 0 inside it. */
function boxDistance(box, x, y) {
  return Math.hypot(Math.max(box.x0 - x, 0, x - box.x1), Math.max(box.y0 - y, 0, y - box.y1));
}

/** Whether two boxes come closer than pad. */
export function boxesMeet(a, b, pad = 0) {
  return a.x0 < b.x1 + pad && b.x0 < a.x1 + pad && a.y0 < b.y1 + pad && b.y0 < a.y1 + pad;
}

/** Whether a box comes closer than pad to any of the samples' strokes. */
export function boxMeetsStrokes(box, samples, pad = 0) {
  return samples.some((s) => boxDistance(box, s.x, s.y) < s.r + pad);
}

/**
 * Where each station's name goes, and where the distance to it goes when it is the next stop,
 * in diagram pixels. The rule: along each straight stretch of the line every name sits
 * on the same side of the bands. A stretch's side is its natural one (left of the bands where
 * the line slants like a "/" on the map, right of them where it slants the other way, above
 * where it is shallow) unless the other side has room for more of its names. So names change
 * side only where the line bends. A single name goes elsewhere only where a stroke or a name
 * placed before it takes its stretch's side: first across the bands, then above or below. A
 * name goes where its bold form fits, so the next stop never runs into anything.
 * @param {ReturnType<typeof diagramLayout>} layout
 * @param {(text: string, bold: boolean, size: number) => number} measure a text's width in pixels
 * @returns {{name: Box | null, tag: Box | null, side: string | null}[]} per stop; a Box is { x0, y0, x1, y1, align: 'left' | 'right' },
 *   side the side of the bands the name is on
 */
export function placeLabels(layout, measure) {
  const samples = strokeSamples(layout);
  const tagWidth = Math.max(...TAG_SAMPLES.map((text) => measure(text, true, TAG_PX))) + 2 * TAG_PAD_PX;
  const names = [];

  /**
   * Boxes of a width and height beside stop i's bands, on each side: `prefer` first, then the
   * side across the bands from it, then the other two, nearest first. A box at the left or right is at the height of the
   * station's dot on that side.
   */
  function candidates(i, width, height, prefer = naturalSide(i)) {
    const { u } = layout.stops[i];
    const point = layout.pointAt(u);
    const local = samples.filter((s) => Math.abs(s.u - u) <= LOCAL_PX);
    const half = height / 2;
    const dots = layout.dotsAt(i);
    const leftY = dots.reduce((a, b) => (b.x < a.x ? b : a)).y;
    const rightY = dots.reduce((a, b) => (b.x > a.x ? b : a)).y;
    const inRow = (y) => local.filter((s) => Math.abs(s.y - y) < half + s.r);
    const inColumn = local.filter((s) => Math.abs(s.x - point.x) < width / 2 + s.r);
    const left = Math.min(point.x, ...inRow(leftY).map((s) => s.x - s.r)) - NAME_GAP_PX;
    const right = Math.max(point.x, ...inRow(rightY).map((s) => s.x + s.r)) + NAME_GAP_PX;
    const top = Math.min(point.y, ...inColumn.map((s) => s.y - s.r)) - NAME_GAP_PX;
    const bottom = Math.max(point.y, ...inColumn.map((s) => s.y + s.r)) + NAME_GAP_PX;
    const x = point.x - width / 2;
    const boxes = {
      left: { x0: left - width, y0: leftY - half, x1: left, y1: leftY + half, align: 'right' },
      right: { x0: right, y0: rightY - half, x1: right + width, y1: rightY + half, align: 'left' },
      above: { x0: x, y0: top - height, x1: x + width, y1: top, align: 'left' },
      below: { x0: x, y0: bottom, x1: x + width, y1: bottom + height, align: 'left' },
    };
    const rank = (side) => (side === prefer ? 0 : side === ACROSS[prefer] ? 1 : 2);
    const away = (side) => boxDistance(boxes[side], point.x, point.y);
    return ['left', 'right', 'above', 'below'].sort((a, b) => rank(a) - rank(b) || away(a) - away(b)).map((side) => ({ side, box: boxes[side] }));
  }

  /** Left of the bands where the line slants like a "/", right where it slants the other way, whichever way the train goes; above where it is shallow. */
  function naturalSide(i) {
    const { angle } = layout.pointAt(layout.stops[i].u);
    if (Math.abs(Math.sin(angle)) < STEEPEST_SIN) return 'above';
    return Math.cos(angle) * Math.sin(angle) > 1e-6 ? 'right' : 'left'; // y is down
  }

  const free = (box, others) => !boxMeetsStrokes(box, samples, LABEL_PAD_PX) && !others.some((other) => boxesMeet(box, other, LABEL_PAD_PX));

  const width = (i) => measure(layout.stops[i].label, true, NAME_PX);
  const boxOn = (i, side) => candidates(i, width(i), NAME_BOX_PX, side).find((c) => c.side === side).box;
  const placed = [];
  for (const stretch of straightStretches(layout)) {
    // The stretch's side: its natural one, or the one across the bands if that has room for more names near their dots.
    const natural = naturalSide(stretch[0]);
    const near = (i, box) => Math.min(...layout.dotsAt(i).map((dot) => boxDistance(box, dot.x, dot.y))) < NEAR_NAME_PX;
    const roomFor = (side) => stretch.filter((i) => {
      const box = boxOn(i, side);
      return near(i, box) && free(box, names);
    }).length;
    const side = roomFor(ACROSS[natural]) > roomFor(natural) ? ACROSS[natural] : natural;
    for (const i of stretch) {
      const found = candidates(i, width(i), NAME_BOX_PX, side).find(({ box }) => free(box, names));
      if (found) names.push(found.box);
      placed[i] = { name: found?.box ?? null, side: found?.side ?? null };
    }
  }
  return placed.map(({ name, side }, i) => {
    // The distance goes across the bands from the name when that is free, else wherever is.
    const options = candidates(i, tagWidth, TAG_BOX_PX).sort((a, b) => (b.side !== side) - (a.side !== side));
    const tag = options.find(({ box }) => free(box, names))?.box ?? null;
    return { name, tag, side };
  });
}

const ACROSS = { left: 'right', right: 'left', above: 'below', below: 'above' };

/**
 * The diagram's stops in runs that head the same way with no long leg between, each a list of stop indices in order.
 * Directions are multiples of ANGLE_STEP, so a stop on a straight stretch has exactly its
 * stretch's angle; one on a corner's arc starts a run of its own. So does each end of a long leg: the leg takes one side of
 * it, and West Oakland's name took 12th Street's to that side too, too far out to show. And so does the line past
 * a station where another turns off: the turning band stands on one side of it only.
 */
export function straightStretches(layout) {
  const runs = [];
  const isLong = (i) => i >= 0 && i + 1 < layout.stops.length && layout.stops[i + 1].u - layout.stops[i].u > CHANGE_LEG_STEPS * STEP_PX; // the leg from stop i
  const besideLong = (i) => isLong(i - 1) || isLong(i);
  const afterBranch = (i) => layout.branches.some(({ stop, line }) => (stop === i || stop === i - 1) && !layout.legLines[i].includes(line)); // on the leg to stop i a line that turns off is gone
  layout.stops.forEach((stop, i) => {
    const heading = Math.round(layout.pointAt(stop.u).angle / (ANGLE_STEP / 4));
    const last = runs.at(-1);
    if (last && !besideLong(i) && !besideLong(i - 1) && !afterBranch(i) && last.heading === heading) last.stops.push(i);
    else runs.push({ heading, stops: [i] });
  });
  return runs.map((run) => run.stops);
}

/**
 * Where an arclength of the route falls on the diagram: between two stations in proportion
 * to the metres between them, and past either end at the rate of the nearest leg. A station
 * where the train turns round has its departure s too (s_depart, past the arrival on the
 * line it carries on along), and the train stays at the station's point between the two.
 * @param {{s_center: number, s_depart?: number}[]} stations
 * @param {number[]} stationU from diagramLayout
 * @param {number} s metres along the route
 */
export function diagramU(stations, stationU, s) {
  const knots = stations.flatMap((station, i) => [
    [station.s_center, stationU[i]],
    ...(station.s_depart > station.s_center ? [[station.s_depart, stationU[i]]] : []),
  ]);
  let i = knots.findIndex(([at]) => at > s) - 1;
  if (i < 0) i = s < knots[0][0] ? 0 : knots.length - 2; // before the first or past the last station
  const [[s0, u0], [s1, u1]] = [knots[i], knots[i + 1]];
  return u0 + ((s - s0) / (s1 - s0)) * (u1 - u0);
}

/**
 * A point moved sideways from the line by d pixels; positive d is to the left of the
 * direction of travel, which is up and to the left on the diagonal.
 */
export function beside(point, d) {
  return { x: point.x + Math.sin(point.angle) * d, y: point.y - Math.cos(point.angle) * d, angle: point.angle };
}

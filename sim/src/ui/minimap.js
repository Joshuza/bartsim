// The route map on the right of the cab view, drawn on a 2D canvas (no 3D, no geometry).
//
// Its design is inspired by the route-map graphic in the corner of a cab-view film:
// BART's lines as parallel
// bands, a dot for each station on each band, the station names stacked beside the bands in
// plain white type, a marker for the train, and the whole map scrolling along as the train
// moves, with nothing behind it but the view. Here the line colours are BART's own from its
// GTFS feed, the type is the HUD's, each stretch has a band for each line that runs along it,
// the train is a white arrowhead on the band of the line being driven,
// passed stations turn white, the next stop has ringed dots, a bold name and the distance to its
// mark, and the trains on the other track show as small grey dots beside the bands. The map
// shows the whole line; the names of stations the train has passed, or outside the trip, are in grey. Every name sits on its station's row beside the bands, whole and
// clear of every band and every other name (lineDiagram.js placeLabels): on the left where
// the line slants like a "/", on the right where it slants the other way. The
// map fades out at its edges, where it scrolls on, and a name fades as a whole
// before it gets there, so no name is ever seen cut in half, and its dots go with it. The layout (the shape,
// which lines run where, where the names go) is in lineDiagram.js.
//
// Reads the track and the run each frame; writes only the #route-map canvas in index.html.
import { BAND_PX, beside, diagramLayout, diagramU, LINE_ORDER, NAME_PX, placeLabels, TAG_PAD_PX, TAG_PX } from './lineDiagram.js';
import { createMapWindow, TAIL_PX } from './mapWindow.js';
import { sharpCanvas, stroke, tokens } from './hudCanvas.js';
import { stopDistanceIn } from './units.js';

const OUTLINE = 'rgb(10 12 14 / 78%)'; // the dark edge between the bands
const EDGE_PX = 3; // of it, both sides together
const ON_MARK_M = 0.05; // this close the train is on the mark, as the stop gauge says (hud.js), with no distance left to name
const GROUND_SHADOW = 'rgb(0 0 0 / 55%)'; // a soft dark glow round the bands, so they stand off a sunlit street
const GROUND_BLUR_PX = 9;
const STATION_DOT = '#15181c';
const DOT_PX = 2.9; // radius: the dot fills most of the 8 px band, with the line's colour still round it
const NEXT_DOT_PX = 3.6; // the next stop's dots, white with a dark middle
const NEXT_HOLE_PX = 1.7;
const DOT_RIM_PX = 0.9; // a dark rim round the white dots
// The player's train: a white arrowhead on its band, over twice as wide as the band, pointing the way the train goes
// [along, across] in pixels from the cab's place, which is its middle: the tip, a barb, the notch, a barb.
const ARROW_PX = [[12, 0], [-8.5, 9], [-4, 0], [-8.5, -9]];
const ARROW_EDGE_PX = 3; // the dark edge, half of it outside the shape
const ARROW_DARK = '#0c0e11';
const OTHER_DOT_PX = 2.4; // radius: the trains on the other track, small, grey and without a pointer
// Where the train marker sits in the canvas; the map scrolls around it. Across, it goes where
// the line and the names in view end at the canvas's right side, in line with the buttons above
// How much of the line is in view depends on what fits (mapWindow.js). It moves
// across over a second or so. Down, it sits at 60% of the height; on a line
// run south the map scrolls down, so the marker sits higher, with more of the line ahead below it.
// Near the top end of the line it sits higher still, so the map starts right under the buttons (downToTop).
const ANCHOR = { up: 0.6, down: 0.4 };
const ANCHOR_S = 0.27; // the marker moves 63 % of the way in this time, at any frame rate
const REDRAW_MS = 100; // the train creeps along the map by less than a pixel a second, so ten pictures a second are plenty...
const SETTLED_PX = 0.3; // ...unless the map is still sliding across by more than this
const SETTLED_SHOWN = 0.01; // the same for a station that is fading in or out
const BAND_SPAN_PX = 24; // the bands reach this far either side of the line's middle, with the other trains' lane
const DRAW_STEP_PX = 4;
const FADE_SHARE = 0.13; // of the map's height, in from each of its edges, where it fades out and scrolls on...
const FADE_MAX_PX = 46; // ...up to this much
const NAMELESS_SHARE = 0.45; // no name stands in this share of the fade, at the very edge
const NAME_FADE_PX = 16; // a name fades out over this much travel, before it reaches the edge
// A thin dark edge round the letters: its colour, and its width in canvas pixels, half of it outside the letter.
// Dark enough for the dimmer names behind the train over the cab's pale wall and a sunlit platform.
const TYPE_EDGE = ['rgb(8 10 12 / 85%)', 3.2];
const PASSED_INK = '#d0d6dc'; // the names behind the train
// Two soft shadows behind the type, as in the film's graphic: a close one for a pale wall, and a
// wide one that darkens busy scenery behind the whole name.
const TYPE_SHADOWS = [['rgb(0 0 0 / 85%)', 3], ['rgb(0 0 0 / 70%)', 11]];
const NAME_WEIGHT = 600;
const NEXT_WEIGHT = 700;
const TAG_RADIUS_PX = 3;
const MARGIN_PX = 2; // names keep this far inside the canvas
// Room for the soft shadows between the drawing and the canvas's top and right sides. #route-map reaches this far
// past the buttons' right edge (hud.css), so the drawing itself ends in line with them.
export const EDGE_ROOM_PX = 10;
const BRANCH_FADE = 'rgb(0 0 0 / 0%)';

/**
 * Where the train is on the diagram: { u, x, y, angle }. The train is its cab, so a station is where the cab stops:
 * measured to the middle of the platform, the marker was past the dot at every stop.
 * @param {object} track from createTrack
 * @param {ReturnType<typeof diagramLayout>} layout
 * @returns {(s: number) => {u: number, x: number, y: number, angle: number}}
 */
export function trainPlace(track, layout) {
  const stops = track.stations.map((station) => ({ s_center: track.stopPoint(station), s_depart: track.departurePoint(station) }));
  return (s) => {
    const u = diagramU(stops, layout.stationU, s);
    return { u, ...layout.pointAt(u) }; // the band of the line being driven runs down the middle
  };
}

/** Where the train goes across the canvas for the rightmost thing in view (`right`, diagram pixels) to end at its right side. */
export const acrossToEdge = (hereX, right, width) => hereX + width - EDGE_ROOM_PX - right;

/** How far down the train goes: its usual place, or higher when the drawing's top (`top`, diagram pixels) would leave a gap. */
export const downToTop = (usualY, hereY, top, roomPx) => Math.min(usualY, hereY - top + roomPx);

/** The player's train at a point of the diagram, turned the way it goes. */
function drawArrow(ctx, { x, y, angle }) {
  ctx.save();
  ctx.translate(x, y);
  ctx.rotate(angle);
  ctx.beginPath();
  for (const point of ARROW_PX) ctx.lineTo(...point);
  ctx.closePath();
  ctx.lineJoin = 'round';
  ctx.lineWidth = ARROW_EDGE_PX;
  ctx.strokeStyle = ARROW_DARK;
  ctx.stroke();
  ctx.fillStyle = '#fff';
  ctx.fill();
  ctx.restore();
}

/**
 * @param {HTMLCanvasElement} element the #route-map canvas
 * @param {object} track from createTrack
 * @param {string} line the line being driven
 */
export function createMinimap(element, track, line) {
  const marks = track.stations.map((station) => track.stopPoint(station));
  const canvas = sharpCanvas(element);
  const { ctx } = canvas;
  const colours = tokens();
  // A station where the train turns round (SFO on the Red line from Millbrae) is left again
  // from a point further along the line (track.js departurePoint), so the map holds the train there.
  const stations = track.stations.map((station) => ({
    ...station,
    s_depart: station.reverse ? station.s_center + track.departurePoint(station) - track.stopPoint(station) : station.s_center,
  }));
  const layout = diagramLayout(stations, line);
  const placeAt = trainPlace(track, layout);
  const atStop = layout.stops.map((_, i) => layout.dotsAt(i)); // each stop's dots, in a row square to the line
  let windowAt = null; // which stretch of the line shows, worked out from the labels (mapWindow.js)
  let shown = null; // how much of each station shows, 0 to 1, eased
  let ends = null; // the stretch of line drawn, eased: { from, to }
  let labels = null; // placed once the type has loaded, since they are placed by their measured width
  let capShare = 0; // how tall the type's capitals are, as a share of its size
  let drawingTop = 0; // the highest thing on the whole map, in diagram pixels
  document.fonts?.ready.then(() => (labels = null));
  let anchor = null; // where the marker sits in canvas pixels, eased as the line turns and the names change side
  let settled = false; // whether it has come to rest there
  let drawnAt = 0; // performance.now() ms
  // The bands' points for the stretch last drawn. The stretch starts and ends on whole steps,
  // so it only changes every few metres; drawing it new every frame made 150 KB of garbage a frame.
  let bandsDrawn = { from: NaN, to: NaN, runs: null };

  /** Each band's runs of [x, y] points from u0 to u1, where its line runs, through every station's exact point. */
  function bandRuns(u0, u1) {
    const us = [];
    for (let u = u0; u <= u1; u += DRAW_STEP_PX) us.push(u);
    us.push(...layout.stops.map((stop) => stop.u).filter((u) => u > u0 && u < u1));
    us.sort((a, b) => a - b);
    const along = us.map((u) => layout.pointAt(u));
    return LINE_ORDER.map((band) => {
      const runs = [];
      let run = null;
      us.forEach((u, k) => {
        const offset = layout.offsetAt(band, u);
        if (offset === null) return void (run = null);
        if (!run) runs.push((run = []));
        const p = beside(along[k], offset);
        run.push([p.x, p.y]);
      });
      return [band, runs];
    });
  }

  /** A round dot at a point of the diagram. */
  function dot({ x, y }, radius, fill) {
    ctx.beginPath();
    ctx.arc(x, y, radius, 0, Math.PI * 2);
    ctx.fillStyle = fill;
    ctx.fill();
  }

  const font = (bold, size) => `${bold ? NEXT_WEIGHT : NAME_WEIGHT} ${size}px ${colours.font}`;
  const measure = (text, bold, size) => {
    ctx.font = font(bold, size);
    return ctx.measureText(text).width;
  };

  /** Where a label's text starts across the canvas, or null when it would not show whole (a name cut off at the edge reads as a different name). */
  function textStart(text, box, bold, size, width) {
    const textWidth = measure(text, bold, size);
    const x = box.align === 'right' ? box.x1 - textWidth : box.x0;
    return x < MARGIN_PX || x + textWidth > width - MARGIN_PX ? null : x;
  }

  /** The line the type stands on for its capitals to have their middle at the box's middle, which is the dots' height. */
  const baseline = (box, size) => (box.y0 + box.y1 + capShare * size) / 2;

  /** A station's name in its box (canvas pixels), against the edge nearer the bands, on soft shadows. */
  function drawName(text, box, bold, passed, width) {
    const x = textStart(text, box, bold, NAME_PX, width);
    if (x === null) return;
    const y = baseline(box, NAME_PX);
    const [edge, edgePx] = TYPE_EDGE;
    ctx.fillStyle = passed ? PASSED_INK : colours.ink;
    for (const [shadow, blur] of TYPE_SHADOWS) {
      ctx.shadowColor = shadow;
      ctx.shadowBlur = blur;
      ctx.fillText(text, x, y);
    }
    ctx.shadowBlur = 0;
    ctx.shadowColor = 'transparent';
    ctx.lineJoin = 'round';
    ctx.lineWidth = edgePx;
    ctx.strokeStyle = edge;
    ctx.strokeText(text, x, y);
    ctx.fillText(text, x, y);
  }

  /** The distance to the next stop, on a small dark plate like the HUD's panels. */
  function drawDistance(text, box, width) {
    const inner = { ...box, x0: box.x0 + TAG_PAD_PX, x1: box.x1 - TAG_PAD_PX };
    const x = textStart(text, inner, true, TAG_PX, width);
    if (x === null) return;
    ctx.beginPath();
    ctx.roundRect(x - TAG_PAD_PX, box.y0, measure(text, true, TAG_PX) + 2 * TAG_PAD_PX, box.y1 - box.y0, TAG_RADIUS_PX);
    ctx.fillStyle = colours.panel;
    ctx.fill();
    ctx.fillStyle = colours.ink;
    ctx.fillText(text, x, baseline(box, TAG_PX));
  }

  /** How much of a name shows at height y: all of it inside the map, none by the time it nears an edge that fades. */
  const nameAlpha = (y, height, topFadePx, fadePx) => Math.min(1, Math.max(0, Math.min(y - topFadePx * NAMELESS_SHARE, height - y - fadePx * NAMELESS_SHARE) / NAME_FADE_PX));

  /** A station's dots, one on each band: white once passed, ringed at the next stop, dark while still to come. */
  function stationDots(places, state) {
    for (const p of places) {
      const radius = state === 'next' ? NEXT_DOT_PX : DOT_PX;
      if (state !== 'ahead') dot(p, radius + DOT_RIM_PX, OUTLINE); // white on the yellow band needs a rim to show
      dot(p, radius, state === 'ahead' ? STATION_DOT : colours.ink);
      if (state === 'next') dot(p, NEXT_HOLE_PX, STATION_DOT);
    }
  }

  /** The map's edges rubbed out along a smooth curve, so it reads as scrolling on past them. An edge it ends at stays whole. */
  function fadeEdges(width, height, { top, bottom, side }) {
    ctx.globalCompositeOperation = 'destination-out';
    for (const [x0, y0, x1, y1, fadePx] of [[0, 0, 0, top, top], [0, height, 0, height - bottom, bottom], [0, 0, side, 0, side], [width, 0, width - side, 0, side]]) {
      if (fadePx < 1) continue;
      const fade = ctx.createLinearGradient(x0, y0, x1, y1);
      for (const t of [0, 0.25, 0.5, 0.75, 1]) fade.addColorStop(t, `rgb(0 0 0 / ${(1 - t * t * (3 - 2 * t)) * 100}%)`);
      ctx.fillStyle = fade;
      if (x0 === x1) ctx.fillRect(0, Math.min(y0, y1), width, fadePx);
      else ctx.fillRect(Math.min(x0, x1), 0, fadePx, height);
    }
    ctx.globalCompositeOperation = 'source-over';
  }

  /** A line that leaves or joins the route: its band turning off, fading out away from the route. */
  function branch({ line: band, points }) {
    const [x0, y0] = points[0];
    const [x1, y1] = points.at(-1);
    const fade = ctx.createLinearGradient(x0, y0, x1, y1);
    fade.addColorStop(0, colours.lines[band]);
    fade.addColorStop(1, BRANCH_FADE);
    const edge = ctx.createLinearGradient(x0, y0, x1, y1);
    edge.addColorStop(0, OUTLINE);
    edge.addColorStop(1, BRANCH_FADE);
    stroke(ctx, points, BAND_PX + EDGE_PX, edge, 'butt');
    stroke(ctx, points, BAND_PX, fade, 'butt');
  }

  /** The bands rubbed out toward an end of the stretch shown, at u, where the line goes on. `way` is 1 where the stretch begins and -1 where it ends. */
  function fadeEnd(u, way) {
    const { x, y, angle } = layout.pointAt(u + way * TAIL_PX); // square to the line where the fade starts: the line may turn after it
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate(way > 0 ? angle : angle + Math.PI);
    ctx.globalCompositeOperation = 'destination-out';
    const fade = ctx.createLinearGradient(-TAIL_PX, 0, 0, 0);
    fade.addColorStop(0, '#000');
    fade.addColorStop(1, 'rgb(0 0 0 / 0%)');
    ctx.fillStyle = fade;
    ctx.fillRect(-3 * TAIL_PX, -2 * BAND_SPAN_PX, 3 * TAIL_PX, 4 * BAND_SPAN_PX);
    ctx.restore();
  }

  function draw(run, spans, units, sinceS) {
    const { width, height } = canvas.fit();
    if (!labels) {
      labels = placeLabels(layout, measure);
      windowAt = createMapWindow(layout, labels);
      ctx.font = font(true, 100);
      ctx.textBaseline = 'alphabetic';
      capShare = ctx.measureText('H').actualBoundingBoxAscent / 100;
      const heights = labels.flatMap(({ name }) => (name ? [name.y0] : []));
      for (let u = layout.start; u <= layout.end; u += DRAW_STEP_PX) heights.push(layout.pointAt(u).y - BAND_PX);
      drawingTop = Math.min(...heights);
    }
    const here = placeAt(run.train.s);
    const trainU = here.u;
    // Scroll: the train's point of the diagram goes to the anchor, with the names in view.
    const usualY = (Math.sin(here.angle) > 0 ? ANCHOR.down : ANCHOR.up) * height;
    const wantedY = downToTop(usualY, here.y, drawingTop, EDGE_ROOM_PX);
    const nextU = layout.stationU[run.target] ?? Infinity;
    const fadePx = Math.min(FADE_MAX_PX, height * FADE_SHARE);
    // The top fades only as far as the drawing really goes on above it.
    const topFade = (shiftY) => Math.min(fadePx, Math.max(0, EDGE_ROOM_PX - (drawingTop + shiftY)));
    const top = here.y - wantedY; // the canvas's, in diagram pixels
    const view = windowAt({
      trainU,
      nextU,
      room: width - EDGE_ROOM_PX - MARGIN_PX,
      y0: top + topFade(-top) * NAMELESS_SHARE,
      y1: top + height - fadePx * NAMELESS_SHARE,
    });
    const wanted = { x: acrossToEdge(here.x, view.right, width), y: wantedY };
    const share = anchor ? 1 - Math.exp(-sinceS / ANCHOR_S) : 1;
    const ease = (was, now) => was + (now - was) * share;
    const inWindow = (i) => (i >= view.first && i <= view.last ? 1 : 0);
    anchor = anchor ? { x: ease(anchor.x, wanted.x), y: ease(anchor.y, wanted.y) } : wanted;
    shown = layout.stops.map((_, i) => (shown ? ease(shown[i], inWindow(i)) : inWindow(i)));
    ends = ends ? { from: ease(ends.from, view.from), to: ease(ends.to, view.to) } : { from: view.from, to: view.to };
    settled = Math.hypot(wanted.x - anchor.x, wanted.y - anchor.y) < SETTLED_PX && shown.every((much, i) => Math.abs(much - inWindow(i)) < SETTLED_SHOWN);
    const shift = { x: anchor.x - here.x, y: anchor.y - here.y };
    ctx.translate(shift.x, shift.y);
    const from = Math.max(layout.start, Math.floor(ends.from / DRAW_STEP_PX) * DRAW_STEP_PX);
    const to = Math.min(layout.end, Math.ceil(ends.to / DRAW_STEP_PX) * DRAW_STEP_PX);
    if (from !== bandsDrawn.from || to !== bandsDrawn.to) bandsDrawn = { from, to, runs: bandRuns(from, to) };

    // The lines that turn off or come in, under the bands, then the bands, each on a dark
    // edge so they read over any part of the view.
    ctx.shadowColor = GROUND_SHADOW;
    ctx.shadowBlur = GROUND_BLUR_PX;
    for (const [, runs] of bandsDrawn.runs) for (const points of runs) stroke(ctx, points, BAND_PX + EDGE_PX, OUTLINE);
    ctx.shadowBlur = 0;
    ctx.shadowColor = 'transparent';
    for (const b of layout.branches) {
      if (shown[b.stop] < SETTLED_SHOWN) continue;
      ctx.globalAlpha = shown[b.stop];
      branch(b);
    }
    ctx.globalAlpha = 1;
    for (const [band, runs] of bandsDrawn.runs) for (const points of runs) stroke(ctx, points, BAND_PX, colours.lines[band]);

    // Station dots on every band. A station's dots and its name show together, or neither does.
    const topFadePx = topFade(shift.y);
    const moved = (box) => ({ ...box, x0: box.x0 + shift.x, x1: box.x1 + shift.x, y0: box.y0 + shift.y, y1: box.y1 + shift.y });
    const near = layout.stops.flatMap((stop, i) => {
      const next = stop.trip !== -1 && stop.trip === run.target;
      const { name } = labels[i];
      const alpha = shown[i] * nameAlpha(layout.pointAt(stop.u).y + shift.y, height, topFadePx, fadePx);
      return alpha > 0 && name && textStart(stop.label, moved(name), next, NAME_PX, width) !== null ? [{ stop, next, i, alpha }] : [];
    });
    for (const { stop, next, i, alpha } of near) {
      ctx.globalAlpha = alpha;
      stationDots(atStop[i], next ? 'next' : stop.u < nextU ? 'passed' : 'ahead');
    }
    ctx.globalAlpha = 1;

    // Trains on the other track, each a dot at its middle, in their lane right of the bands.
    for (const { front, rear } of spans) {
      const u = diagramU(stations, layout.stationU, (front + rear) / 2);
      if (u < from || u > to) continue;
      const p = beside(layout.pointAt(u), layout.laneOffset(u));
      dot(p, OTHER_DOT_PX + DOT_RIM_PX, OUTLINE);
      dot(p, OTHER_DOT_PX, colours.ink3);
    }
    if (ends.from > layout.start) fadeEnd(ends.from, 1);
    if (ends.to < layout.end) fadeEnd(ends.to, -1);
    drawArrow(ctx, here);

    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.scale(element.width / width, element.height / height);
    fadeEdges(width, height, { top: topFadePx, bottom: fadePx, side: view.fits ? 0 : fadePx });

    // The names beside the bands, after the fade: they reach to the sides of the canvas, and fade by themselves at its top and bottom.
    ctx.textBaseline = 'alphabetic';
    ctx.textAlign = 'left';
    for (const { stop, next, i, alpha } of near) {
      const { name, tag } = labels[i];
      ctx.globalAlpha = alpha;
      drawName(stop.label, moved(name), next, stop.trip === -1 || stop.u < nextU, width);
      const toStop = marks[stop.trip] - run.train.s;
      if (tag && next && run.phase === 'running' && Math.abs(toStop) >= ON_MARK_M) drawDistance(stopDistanceIn(units, toStop), moved(tag), width);
    }
    ctx.globalAlpha = 1;
  }

  return {
    /**
     * @param {object} run from createRun
     * @param {{front: number, rear: number}[]} spans the trains on the other track (mapGeometry.js otherTrainSpans)
     * @param {string} units 'imperial' or 'metric'
     */
    update(run, spans, units) {
      const now = performance.now();
      if (settled && now - drawnAt < REDRAW_MS) return; // it costs a third of a millisecond to draw
      if (!canvas.shown()) return; // hidden with the HUD; known from the canvas's observer, not by asking the page
      const sinceS = Math.min((now - drawnAt) / 1000, REDRAW_MS / 1000); // after a pause it goes on from where it was
      drawnAt = now;
      draw(run, spans, units, sinceS);
    },
  };
}

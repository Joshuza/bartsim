// The track-ahead strip near the top of the screen (Settings), drawn on a 2D canvas (no 3D, no geometry).
// The track is laid out straight, left to right in the direction of travel, with the front of
// the train near the left edge, like Train Sim World's track monitor (which shows the next 2 km
// of speed changes) and like a railway track chart. From the top, in rows:
//   speed     the cab speed command as a step line, with a board at each change giving the
//             new command and how far off it is
//   stations  each platform to its real length, with the yellow edge strip of BART's
//             platforms and its name, and the stopping mark with its distance
//   track     the line, dark in tunnel and light in the open, the player's train car by car
//             in BART blue, and the trains on the other track in white above it
//   profile   the height of the rail, with the grade of each quarter of the window
//   scale     round distances from the front of the train
// BART runs on cab signals, so its operators see no lineside speed boards: the boards here are
// the changes of cab speed command that the train will receive (track.js commandsAhead).
//
// The window picks its own length (mapGeometry.js stripWindow): it closes in on the stopping
// mark as the train runs in, and between stations shows four service stops ahead. The - and +
// buttons pick a length until the next station; Auto goes back to automatic.
//
// Reads the track and the run each frame; writes only the #track-ahead element in index.html.
import { CAR, TRAIN } from '../config.js';
import { sharpCanvas, tokens } from './hudCanvas.js';
import { BEHIND_SHARE, distanceTicks, gradeSections, gradeWords, sectionRuns, shortName, stepZoom, stripWindow } from './mapGeometry.js';
import { distanceIn, speedIn, stopDistanceIn } from './units.js';

// Rows, in the canvas's own pixels from the top (the canvas is 520 by 150, hud.css).
const ROW = {
  board: 4, // speed boards, 18 px tall
  command: 30, // the step line of the speed command, from y 30 (fastest) to 44 (stopped)
  names: 58, // station names, on their baseline
  platform: 62, // platforms, 6 px deep
  others: 72, // the other track
  track: 82, // the line
  profile: 94, // the height profile, 22 px deep
  scale: 130, // the distance scale's baseline
};
const PAD_PX = 10;
// Type sizes in canvas pixels: names and distances, the small print (grades, the scale), and the
// figure on a board. Raised from 11, 10 and 13 so the strip reads at a glance.
const TYPE = { label: 13, small: 12, board: 14 };
const PROFILE_PX = 22;
const PROFILE_MIN_RISE_M = 8; // a flat window still draws as nearly flat
const GRADE_PARTS = 4;
const NEAR_STOP_M = 600; // the strip shows only this close to the mark (hud.css)...
// ...or, for a player driving with speed limits on, this close to a lower speed command, so
// its board is in view in time to brake for it.
const NEAR_COMMAND_M = 800;
const ZOOM_EASE = 4; // the window's length eases to a new zoom at this rate, per second
const CAR_GAP_PX = 1.5;
const BOARD_ROOM_PX = 110; // a board and its distance take about this much width
const FIRST_LENGTH_M = 1000; // the length on screen before the first frame picks one

/**
 * @param {HTMLElement} root the #track-ahead panel
 * @param {object} track from createTrack
 */
export function createTrackAhead(root, track) {
  const canvas = sharpCanvas(root.querySelector('canvas'));
  const { ctx } = canvas;
  const autoButton = root.querySelector('[data-zoom="auto"]');
  const colours = tokens();
  const stations = track.stations.map((station) => ({ ...station, label: shortName(station.name), mark: track.stopPoint(station) }));
  const heightAt = (s) => track.at(s)[1];

  let chosen = null; // a length the player picked, until the next station; null for automatic
  let chosenFor = -1; // the station it was picked for
  let auto = FIRST_LENGTH_M;
  let shown = FIRST_LENGTH_M; // the length on screen, easing toward the target
  let lastTime = null;
  root.querySelector('[data-zoom="out"]').addEventListener('click', () => (chosen = stepZoom(chosen ?? auto, -1)));
  root.querySelector('[data-zoom="in"]').addEventListener('click', () => (chosen = stepZoom(chosen ?? auto, 1)));
  autoButton.addEventListener('click', () => (chosen = null));

  function text(value, x, y, { size = TYPE.label, weight = 600, colour = colours.ink2, align = 'left', baseline = 'alphabetic' } = {}) {
    ctx.font = `${weight} ${size}px ${colours.font}`;
    ctx.fillStyle = colour;
    ctx.textAlign = align;
    ctx.textBaseline = baseline;
    ctx.fillText(value, x, y);
  }

  /** A train as its cars between two arclengths, each car a bar with a small gap after it. */
  function cars(x, from, to, count, y, height, colour) {
    const a = Math.min(from, to);
    const pitch = (Math.max(from, to) - a) / count;
    ctx.fillStyle = colour;
    for (let i = 0; i < count; i++) {
      const left = x(a + i * pitch);
      const width = x(a + (i + 1) * pitch) - left - CAR_GAP_PX;
      if (width > 0) ctx.fillRect(left, y, width, height);
    }
  }

  /** The speed command as a step line, and a board at each change with the new command and its distance. */
  function drawSpeed(run, x, s0, s1, units, width) {
    const top = TRAIN.maxSpeed;
    const yFor = (v) => ROW.command + 14 * (1 - Math.min(1, v / top));
    // Limits that change but give the same speed code are no change to the cab.
    const changes = [];
    for (const change of track.commandsAhead(run.train.s, s1 - run.train.s)) {
      if (change.command !== (changes.at(-1)?.command ?? run.speedCommand)) changes.push(change);
    }
    let level = run.speedCommand;
    ctx.beginPath();
    ctx.moveTo(x(s0), yFor(level));
    for (const change of changes) {
      ctx.lineTo(x(change.s0), yFor(level));
      level = change.command;
      ctx.lineTo(x(change.s0), yFor(level));
    }
    ctx.lineTo(x(s1), yFor(level));
    ctx.lineWidth = 2;
    ctx.strokeStyle = colours.ink;
    ctx.stroke();

    // The command in force now, as a board at the train, then a board at each change. A change
    // close ahead matters more than the command now, so it takes the place of that board.
    const ahead = changes.map((c) => ({ s: c.s0, command: c.command }));
    const roomForNow = !ahead.length || x(ahead[0].s) - x(run.train.s) > BOARD_ROOM_PX;
    const boards = roomForNow ? [{ s: run.train.s, command: run.speedCommand, now: true }, ...ahead] : ahead;
    let freeFrom = 0; // boards never overlap: a crowded one is left out
    for (const board of boards) {
      const bx = Math.max(PAD_PX, x(board.s) - 1);
      if (bx < freeFrom || bx > width - PAD_PX - 28) continue;
      const value = String(speedIn(units, board.command).value);
      ctx.fillStyle = board.now ? colours.ink : colours.panel;
      ctx.fillRect(bx, ROW.board, 28, 18);
      ctx.strokeStyle = colours.ink;
      ctx.lineWidth = 1.5;
      ctx.strokeRect(bx + 0.75, ROW.board + 0.75, 26.5, 16.5);
      text(value, bx + 14, ROW.board + 9.5, { size: TYPE.board, weight: 700, colour: board.now ? colours.panel : colours.ink, align: 'center', baseline: 'middle' });
      const words = board.now ? '' : distanceIn(units, board.s - run.train.s);
      if (words) text(words, bx + 33, ROW.board + 13.5, { colour: colours.ink2 });
      ctx.font = `600 ${TYPE.label}px ${colours.font}`;
      freeFrom = bx + 36 + (words ? ctx.measureText(words).width + 8 : 0);
    }
  }

  /** Platforms to their real length, named, and the stopping mark with its distance. */
  function drawStations(run, x, s0, s1, units, width) {
    for (const station of stations) {
      if (station.s_platform_end < s0 || station.s_platform_start > s1) continue;
      const left = Math.max(x(s0), x(station.s_platform_start));
      const right = Math.min(x(s1), x(station.s_platform_end));
      ctx.fillStyle = colours.platform;
      ctx.fillRect(left, ROW.platform, right - left, 6);
      ctx.fillStyle = colours.lines.yellow;
      ctx.fillRect(left, ROW.platform + 4.5, right - left, 1.5); // the edge strip, on the train's side
      const middle = Math.min(Math.max((left + right) / 2, PAD_PX + 50), width - PAD_PX - 50);
      text(station.label, middle, ROW.names, { align: 'center', colour: colours.ink });
    }
    const station = stations[run.target];
    if (!station || station.mark < s0 || station.mark > s1) return;
    const mx = x(station.mark);
    ctx.fillStyle = colours.alarm;
    ctx.fillRect(mx - 1.5, ROW.platform - 1, 3, ROW.track - ROW.platform + 9); // clear of the station's name
    const toStop = station.mark - run.train.s;
    const words = Math.abs(toStop) < 0.05 ? 'On the mark' : toStop > 0 ? `Stop ${stopDistanceIn(units, toStop)}` : `${stopDistanceIn(units, toStop)} past`;
    // Past the platform's end, so its edge does not run through the words. With no room there, before the mark on a gap in the platform.
    const past = Math.max(mx, x(station.s_platform_end)) + 6;
    const right = past + 90 < width;
    ctx.font = `700 ${TYPE.label}px ${colours.font}`;
    const wide = ctx.measureText(words).width;
    if (!right) ctx.clearRect(mx - wide - 10, ROW.platform, wide + 8, 6);
    text(words, right ? past : mx - 6, ROW.others + 3, { weight: 700, colour: colours.ink, align: right ? 'left' : 'right' });
  }

  /** The line, dark in tunnel and light in the open, with both tracks' trains. */
  function drawTrack(run, x, s0, s1, spans) {
    for (const part of sectionRuns((s) => track.kindAt(s), s0, s1, (s1 - s0) / 120)) {
      ctx.fillStyle = part.open ? colours.ink : colours.ink3;
      ctx.fillRect(x(part.from), ROW.track + 1, x(part.to) - x(part.from), 3);
    }
    ctx.fillStyle = colours.rule;
    ctx.fillRect(x(s0), ROW.others + 6, x(s1) - x(s0), 1); // the other track
    for (const span of spans) {
      if (Math.max(span.front, span.rear) < s0 || Math.min(span.front, span.rear) > s1) continue;
      cars(x, span.front, span.rear, span.cars, ROW.others + 4, 5, colours.ink2);
    }
    cars(x, run.train.s - TRAIN.lengthM, run.train.s, CAR.count, ROW.track - 2, 9, colours.you);
  }

  /** The height of the rail across the window, and the grade of each quarter. */
  function drawProfile(x, s0, s1) {
    const step = (s1 - s0) / 100;
    const heights = Array.from({ length: 101 }, (_, i) => heightAt(s0 + i * step));
    const low = Math.min(...heights);
    const rise = Math.max(PROFILE_MIN_RISE_M, Math.max(...heights) - low);
    const yFor = (h) => ROW.profile + PROFILE_PX - ((h - low) / rise) * (PROFILE_PX - 4);
    ctx.beginPath();
    ctx.moveTo(x(s0), ROW.profile + PROFILE_PX);
    heights.forEach((h, i) => ctx.lineTo(x(s0 + i * step), yFor(h)));
    ctx.lineTo(x(s1), ROW.profile + PROFILE_PX);
    ctx.closePath();
    ctx.fillStyle = colours.rule;
    ctx.fill();
    for (const part of gradeSections(heightAt, s0, s1, GRADE_PARTS)) {
      text(gradeWords(part.grade), x(part.from) + 4, ROW.profile + 10, { size: TYPE.small, weight: 500 });
    }
  }

  /** Round distances from the front of the train. */
  function drawScale(run, x, windowM, units, width) {
    ctx.fillStyle = colours.ink3;
    ctx.fillRect(PAD_PX, ROW.scale - 8, width - 2 * PAD_PX, 1);
    const ticks = distanceTicks(windowM, units);
    ctx.font = `500 ${TYPE.small}px ${colours.font}`;
    const lastLeft = x(run.train.s + ticks.at(-1).m) - 2 - ctx.measureText(ticks.at(-1).label).width;
    ticks.forEach((tick, i) => {
      const tx = x(run.train.s + tick.m);
      ctx.fillStyle = colours.ink3;
      ctx.fillRect(tx, ROW.scale - 12, 1, 5);
      const last = i === ticks.length - 1;
      if (!last && tx + 3 + ctx.measureText(tick.label).width + 8 > lastLeft) return; // keep clear of the last label
      text(tick.label, last ? tx - 2 : tx + 3, ROW.scale + 6, { size: TYPE.small, weight: 500, align: last ? 'right' : 'left' });
    });
  }

  function draw(run, windowM, units, spans) {
    const { width } = canvas.fit();
    const s0 = run.train.s - windowM * BEHIND_SHARE;
    const s1 = s0 + windowM;
    const scale = (width - 2 * PAD_PX) / windowM;
    const x = (s) => PAD_PX + (s - s0) * scale;
    drawSpeed(run, x, s0, s1, units, width);
    drawStations(run, x, s0, s1, units, width);
    // Trains reach past the window's ends; clip them to it, off the panel's padding.
    ctx.save();
    ctx.beginPath();
    ctx.rect(PAD_PX, 0, width - 2 * PAD_PX, ROW.profile);
    ctx.clip();
    drawTrack(run, x, s0, s1, spans);
    ctx.restore();
    drawProfile(x, s0, s1);
    drawScale(run, x, windowM, units, width);
  }

  return {
    /**
     * @param {object} run from createRun
     * @param {{units: string, trackAheadPanel: boolean}} settings
     * @param {boolean} atPlatform the train stands at a platform
     * @param {{front: number, rear: number, cars: number}[]} spans the trains on the other track (mapGeometry.js otherTrainSpans)
     */
    update(run, settings, atPlatform, spans) {
      const station = stations[run.target];
      const toStop = station ? station.mark - run.train.s : null;
      root.hidden = !settings.trackAheadPanel;
      const lower = run.limits && run.mode === 'manual' ? track.nextLowerLimit(run.train.s) : null;
      const nearCommand = lower !== null && lower.s0 - run.train.s < NEAR_COMMAND_M;
      root.toggleAttribute('data-near', atPlatform || nearCommand || (toStop != null && toStop < NEAR_STOP_M));
      if (root.hidden || root.checkVisibility?.() === false) return; // off, or folded away on a phone (hud.css)
      if (chosenFor !== run.target) chosen = null; // a picked length lasts until the next station
      chosenFor = run.target;
      auto = stripWindow(run.train.v, toStop, atPlatform, TRAIN.brakeService);
      autoButton.setAttribute('aria-pressed', String(chosen === null));
      const now = performance.now() / 1000;
      const dt = lastTime === null ? 1 : Math.min(1, now - lastTime);
      lastTime = now;
      shown += ((chosen ?? auto) - shown) * Math.min(1, dt * ZOOM_EASE);
      draw(run, shown, settings.units, spans);
    },
  };
}

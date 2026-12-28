// The words on the train's own signs: the amber sign over each car's end doors names
// the next station, the screens by the doors show BART's map with the station and the line, and
// the signs outside, over the cab door and in side windows, give the destination. The car models
// carry the panels, dark (blender/fotf_saloon.py, fotf_d_nose.py); this file draws pictures for them. No geometry.
//
// What they look like: "Next Station Name display in new BART car" (Flickr 14186366864) and "Map
// screen in new BART car, March 2018" (Wikimedia Commons 67894906), read in docs/car-references.md.
//
// The cars of one train share these pictures. Each train on the other track has pictures of its
// own (forTrain), drawn from its line, its destination and the station it stands at or runs to.
import { assetUrl } from './assetUrl.js';
import { ownMaterial } from './carBatch.js';
import { DETAIL } from './qualityLevels.js';
import { meet, placeNames } from './screenMapNames.js';
import { paintedTexture, sendSign } from './textures.js';
import { shortName } from './ui/mapGeometry.js';

const MAP_DATA_URL = '/map/bart_map.json';
const GLOW_MATERIAL = 'fotf_saloon_glow'; // the legacy cars have no screens and no signs inside
const OUTSIDE_PANEL = 'destination_sign_panel';
const ATLAS_PX = 1024; // the boxes below are in its pixels, as in fotf_saloon_parts.py BOXES
const SCREEN_BOX = { x: 0, y: 128, w: 512, h: 288 };
// The amber sign over each end door: its lit card is 0.684 by 0.072 m, as in the photos, and shows just this part of
// the atlas, as long against its height (fotf_saloon_parts.py BOXES sign less its 4 px INSET). The side windows' signs keep theirs.
const SIGN_BOX = { x: 516, y: 132, w: 504, h: 53 };
const SIDE_SIGN_BOX = { x: 512, y: 832, w: 512, h: 80 };
// The lit letters: green on the A car at San Leandro (commons 65691481), yellow on the C car at Millbrae (compare_c_1.jpg)
const SILL_LETTERS = { a: '#9fd84a', c: '#dee24a' };
const SILL_FONT = 'Menlo, Consolas, "Courier New", monospace'; // letters of one width, as on a dot matrix
const SILL_DOT_PX = 6;
const OUTSIDE_PX = { w: 512, h: 90 }; // fotf_d_nose.py SIGN_PX

const AMBER = '#ff9f1c';
const TAIL_RED = '#ff1a1a';
const LED_ROWS = 16; // the sign's lamps, square: 16 rows, as the photo shows
const LED_GAP = 0.3; // of the lamps' pitch, dark between them
const FONT = '"Open Sans", "Helvetica Neue", Arial, sans-serif';
const LINE_COLOURS = { red: '#ff0000', yellow: '#ffff33', orange: '#ff9933', green: '#339933', blue: '#0099cc' }; // BART GTFS route_color
// The screens by the doors, as the real code draws them: the map on the left, black land and grey water, the
// train's own line bright and wide over the others dimmed, a bubble where it is; on the right NEXT (or BOARDING) and
// the station over a card that changes every few seconds: Welcome with the line and where it goes, Transfers, Welcome
// aboard. A web page drawn in Chrome, so flat crisp shapes and text. From the demo run of the code BART released
// on a records request (r/Bart 1yhenu2) and the January 2025 rider photos (r/Bart 1hwbe14,
// kpnk761f6pbe1, 97v6061f6pbe1, 2tjp861f6pbe1, bwbv361f6pbe1); BART's own
// PassengerInformationScreens.jpg. Not full white: the screens stay a
// little dimmer than the ceiling lamps, as in the photos.
const SCREEN = {
  land: '#000000', water: '#2e2f30', white: '#c8ccd0', grey: '#5b5f63', paper: '#d9dbdb', boarding: '#acaeac',
  teal: '#3a90a0', bandTop: '#1d5a63', band: '#3591a1', ink: '#050608', rule: '#a9adb0',
  aboardTop: '#2f6d88', aboardFoot: '#0a2a34', orange: '#e89a2c',
};
// In the screen's pixels: the demo's 852 by 480 times 0.6. The card takes the right 35 %, NEXT its top 26 %.
const CARD = { x: 330, headH: 75, gap: 5, bandH: 39, round: 8 };
const MAP_WIDTH = 326;
const CARD_SECONDS = 12; // how long the card under NEXT stays: 10 to 18 s in the demo
const NEXT_IN = ['下一站', 'Siguiente parada', 'Điểm dừng kế tiếp', '다음역']; // beside NEXT, one after another
const MAP_EXTENT = { x0: -16000, x1: 47000, y0: -30000, y1: 37000 }; // metres, the lines and a margin
// The names on the map: every station small, its own line's ends larger, the next stop larger still in its bubble.
const NAME_PX = { small: 5.5, end: 9, next: 12 };
const NAME_FONT = { small: '500', end: '700', next: '700' }; // weights
const BUBBLE_PX = 11;
// In small type the screen names the airports by their codes, beside a plane.
const SMALL_NAMES = { 'Oakland International Airport': 'OAK', 'SFO Airport': 'SFO' };

/** What the signs say now: { heading, station }, from where the run is. */
export function signWords(run, stations) {
  const standing = run.phase !== 'running';
  const at = stations[standing ? Math.max(0, run.target - 1) : run.target] ?? stations.at(-1);
  return { heading: standing ? 'BOARDING' : 'NEXT STATION', station: shortName(at.name) };
}

/**
 * Another train's service, from what otherTrains.js knows of it ("Yellow-S" in the timetable is the Yellow Line). The
 * timetable writes "Dublin / Pleasanton"; BART's signs, site and map "Dublin/Pleasanton", which shortName gives.
 */
export const otherService = ({ line, destination }) => ({ line: String(line).split('-')[0], destination: shortName(destination) });

/** What another train's signs say: the station it stands at, the next one, or past the last of them where it ends. */
export function otherWords({ standing, stationName, nextStop, destination }) {
  if (standing) return { heading: 'BOARDING', station: shortName(stationName) };
  return { heading: 'NEXT STATION', station: shortName(nextStop ? nextStop.name : destination) };
}

const lineColour = (service) => LINE_COLOURS[service.line.toLowerCase()] ?? AMBER;

const MARGIN_PX = 14; // between the words and the sign's edge

/** Where a sign's words go: after the line square, or in the middle of a sign without one. */
export function ledLayout(box, square) {
  if (!square) return { align: 'center', x: box.x + box.w / 2, width: box.w - 2 * MARGIN_PX };
  const start = box.h * 0.95;
  return { align: 'left', x: box.x + start, width: box.w - start - MARGIN_PX };
}

/** Amber lamps on black; a line colour puts a square in front of the words, as the outside signs do. */
function ledText(g, box, text, square = null) {
  g.fillStyle = '#000';
  g.fillRect(box.x, box.y, box.w, box.h);
  g.fillStyle = AMBER;
  const { align, x, width } = ledLayout(box, square);
  g.textAlign = align;
  g.textBaseline = 'middle';
  g.font = `600 ${box.h * 0.72}px ${FONT}`;
  g.fillText(text, x, box.y + box.h * 0.52, width);
  if (square) {
    g.fillStyle = square;
    g.fillRect(box.x + box.h * 0.2, box.y + box.h * 0.2, box.h * 0.6, box.h * 0.6);
  }
  g.fillStyle = '#000'; // the dark lattice between the lamps
  const pitch = box.h / LED_ROWS;
  for (let x = 0; x < box.w; x += pitch) g.fillRect(box.x + x, box.y, pitch * LED_GAP, box.h);
  for (let y = 0; y < box.h; y += pitch) g.fillRect(box.x, box.y + y, box.w, pitch * LED_GAP);
}

/** The lines that stop at the station called `name` (shortName), from the map's legs. */
function linesAt(map, name) {
  const id = Object.keys(map.stations).find((key) => shortName(map.stations[key].name) === name);
  if (!id) return { id: null, lines: [] };
  const lines = new Set(map.legs.filter((leg) => leg.a === id || leg.b === id).flatMap((leg) => leg.lines));
  return { id, lines: [...lines] };
}

/** A place on the map, in metres, in the screen's pixels. */
function screenPoint([x, y]) {
  const { x0, x1, y0, y1 } = MAP_EXTENT;
  const scale = Math.min(MAP_WIDTH / (x1 - x0), SCREEN_BOX.h / (y1 - y0));
  return [(x - x0) * scale, SCREEN_BOX.h - (y - y0) * scale];
}

/** The stations the own line stops at. */
const ownStops = (map, lineId) => new Set(map.legs.filter((leg) => leg.lines.includes(lineId)).flatMap((leg) => [leg.a, leg.b]));

/**
 * The names on the map screen, as boxes in its pixels: the next stop beside its bubble, the own line's ends, then every
 * other station on the screen in small type where it finds room beside its own dot (screenMapNames.js), the own line's first.
 * @param {(text: string, px: number) => number} widthOf a name's width in pixels in the type of that size
 * @returns {{names: {id: string, text: string, x0: number, y0: number, x1: number, y1: number, kind: string, own: boolean}[], onScreen: string[], own: Set<string>, dots: {id: string, x: number, y: number}[]}}
 */
export function screenNames(map, lineId, next, widthOf) {
  const own = ownStops(map, lineId);
  const points = Object.entries(map.stations).map(([id, st]) => {
    const [x, y] = screenPoint([st.x, st.y]);
    return { id, text: shortName(st.name), x, y };
  });
  const onScreen = points.filter(({ x, y }) => x >= 0 && x <= MAP_WIDTH && y >= 0 && y <= SCREEN_BOX.h);
  const big = [];
  const beside = (p, kind, gap, left) => {
    const [w, h] = [widthOf(p.text, NAME_PX[kind]), NAME_PX[kind] * 1.2];
    const x0 = left ? p.x - gap - w : p.x + gap;
    return { id: p.id, text: p.text, x0, y0: p.y - h / 2, x1: x0 + w, y1: p.y + h / 2, kind, own: own.has(p.id) };
  };
  const here = points.find((p) => p.id === next);
  if (here) big.push(beside(here, 'next', BUBBLE_PX + 4, map.stations[next].x > (MAP_EXTENT.x0 + MAP_EXTENT.x1) / 2));
  const ends = terminals(map)[lineId] ?? [];
  for (const p of onScreen) {
    if (!ends.includes(p.text) || p.id === next || (here && Math.hypot(p.x - here.x, p.y - here.y) < 30)) continue; // the bubble names the next stop, and it is near
    const left = p.x > MAP_WIDTH * 0.75;
    const fits = (box) => box.x0 >= 0 && box.x1 <= MAP_WIDTH && !big.some((b) => meet(b, box)); // San Leandro's name reaches Daly City's
    const box = [beside(p, 'end', 5, left), beside(p, 'end', 5, !left)].find(fits);
    if (box) big.push(box); // else it is named in small type
  }
  const bubble = here ? [{ x0: here.x - BUBBLE_PX, y0: here.y - BUBBLE_PX, x1: here.x + BUBBLE_PX, y1: here.y + BUBBLE_PX }] : [];
  const rest = onScreen.filter((p) => !big.some((b) => b.id === p.id)).sort((a, b) => own.has(b.id) - own.has(a.id)).map((p) => ({ ...p, text: SMALL_NAMES[p.text] ?? p.text }));
  const small = placeNames(rest, (text) => widthOf(text, NAME_PX.small), NAME_PX.small * 1.1, { w: MAP_WIDTH, h: SCREEN_BOX.h }, [...big, ...bubble], onScreen);
  return { names: [...big, ...small.map((n) => ({ ...n, kind: 'small', own: own.has(n.id) }))], onScreen: onScreen.map((p) => p.id), own, dots: onScreen };
}

function drawMap(g, map, lineId, next, to) {
  const at = screenPoint;
  const trace = (points) => points.forEach((p, i) => (i ? g.lineTo(...at(p)) : g.moveTo(...at(p))));
  g.fillStyle = SCREEN.water;
  for (const polygon of map.water) {
    g.beginPath();
    polygon.forEach(trace);
    g.fill('evenodd');
  }
  g.lineJoin = g.lineCap = 'round';
  // The other lines thin and dim, the train's own line last and wide over them, as the real screen draws it.
  const strokes = map.legs.flatMap((leg) => leg.lines.map((line) => ({ line, points: leg.points })));
  for (const own of [false, true]) {
    g.lineWidth = own ? 5 : 2;
    g.globalAlpha = own ? 1 : 0.3;
    for (const { line, points } of strokes) {
      if ((line === lineId) !== own) continue;
      g.strokeStyle = LINE_COLOURS[line] ?? '#9aa3ad';
      g.beginPath();
      trace(points);
      g.stroke();
    }
  }
  g.globalAlpha = 1;
  const own = ownStops(map, lineId);
  for (const [id, { x, y }] of Object.entries(map.stations)) {
    g.fillStyle = own.has(id) ? SCREEN.white : SCREEN.grey;
    g.beginPath();
    g.arc(...at([x, y]), own.has(id) ? 1.8 : 1.2, 0, 2 * Math.PI);
    g.fill();
  }
  // Every station named, the own line's in white and the rest in grey; its ends and the next stop larger.
  const fontOf = (kind) => `${NAME_FONT[kind]} ${NAME_PX[kind]}px ${FONT}`;
  const widthOf = (text, px) => {
    g.font = fontOf(Object.keys(NAME_PX).find((kind) => NAME_PX[kind] === px));
    return g.measureText(text).width;
  };
  g.textAlign = 'left';
  g.textBaseline = 'middle';
  for (const name of screenNames(map, lineId, next, widthOf).names) {
    g.font = fontOf(name.kind);
    g.fillStyle = name.own ? SCREEN.white : SCREEN.grey;
    g.fillText(name.text, name.x0, (name.y0 + name.y1) / 2);
  }
  const here = next && map.stations[next];
  if (!here) return;
  const [hx, hy] = at([here.x, here.y]);
  g.fillStyle = LINE_COLOURS[lineId] ?? SCREEN.white; // the bubble: where the train is, with an arrow in it
  g.globalAlpha = 0.45;
  g.beginPath();
  g.arc(hx, hy, 11, 0, 2 * Math.PI);
  g.fill();
  g.globalAlpha = 1;
  g.strokeStyle = SCREEN.white;
  g.lineWidth = 1.2;
  g.stroke();
  const [dx, dy] = heading(map, lineId, next, to) ?? [0, 1];
  g.save(); // the arrow points the way the train runs (the demo's bubble)
  g.translate(hx, hy);
  g.rotate(Math.atan2(dx, dy));
  g.fillStyle = SCREEN.white;
  g.beginPath();
  g.moveTo(0, -6);
  g.lineTo(4.5, -1);
  g.lineTo(-4.5, -1);
  g.fill();
  g.fillRect(-1.5, -1.5, 3, 7);
  g.restore();
}

/** `text` broken into lines no wider than `width`, after spaces or slashes, as the screens wrap long names. */
function wrapWords(g, text, width) {
  const parts = text.split(/(?<=[ /])/);
  const lines = [''];
  for (const part of parts) {
    const tried = lines[lines.length - 1] + part;
    if (g.measureText(tried.trimEnd()).width <= width || !lines[lines.length - 1]) lines[lines.length - 1] = tried;
    else lines.push(part);
  }
  return lines.map((line) => line.trimEnd());
}

function roundBox(g, x, y, w, h, radii, colour) {
  g.fillStyle = colour;
  g.beginPath();
  g.roundRect(x, y, w, h, radii);
  g.fill();
}

/**
 * Which way a train on `lineId` runs at station `id` toward its last stop `to`, as a unit step on the map (y up): to the
 * neighbouring stop on its own line nearer `to`, or at `to` itself from the stop before it. Null when it cannot tell.
 */
export function heading(map, lineId, id, to) {
  const legs = map.legs.filter((leg) => leg.lines.includes(lineId));
  const hops = new Map([[to, 0]]);
  for (const queue = [to]; queue.length; ) {
    const here = queue.shift();
    for (const { a, b } of legs) {
      const other = a === here ? b : b === here ? a : null;
      if (other === null || hops.has(other)) continue;
      hops.set(other, hops.get(here) + 1);
      queue.push(other);
    }
  }
  if (!hops.has(id)) return null;
  const near = legs.map(({ a, b }) => (a === id ? b : b === id ? a : null)).filter((other) => hops.has(other));
  if (!near.length) return null;
  const into = id === to; // at the last stop: from the stop before it
  const pick = into ? near[0] : near.reduce((p, q) => (hops.get(q) < hops.get(p) ? q : p));
  const [from, onto] = into ? [map.stations[pick], map.stations[id]] : [map.stations[id], map.stations[pick]];
  const length = Math.hypot(onto.x - from.x, onto.y - from.y) || 1;
  return [(onto.x - from.x) / length, (onto.y - from.y) / length];
}

/** The two ends of each line, by the stations only one of its legs reaches. */
export function terminals(map) {
  const ends = {};
  for (const line of Object.keys(LINE_COLOURS)) {
    const count = new Map();
    for (const leg of map.legs) if (leg.lines.includes(line)) for (const id of [leg.a, leg.b]) count.set(id, (count.get(id) ?? 0) + 1);
    ends[line] = [...count].filter(([, n]) => n === 1).map(([id]) => shortName(map.stations[id].name));
  }
  return ends;
}

/** Transfers at the next stop: where the other lines there go, past the own line's ends, the busiest first. */
export function transfersAt(map, lineId, lines) {
  const ends = terminals(map);
  const own = new Set(ends[lineId] ?? []);
  const rows = new Map();
  for (const line of lines) for (const end of ends[line] ?? []) if (!own.has(end)) rows.set(end, [...(rows.get(end) ?? []), line]);
  return [...rows].map(([end, along]) => ({ end, along })).sort((a, b) => b.along.length - a.along.length);
}

function say(g, text, font, colour, x, y) {
  g.font = `${font}px ${FONT}`;
  g.fillStyle = colour;
  g.fillText(text, x, y);
}

/** A teal band with a word in it, the head of the Welcome and Transfers cards. */
function band(g, y, w, word) {
  const fill = g.createLinearGradient(0, y, 0, y + CARD.bandH);
  fill.addColorStop(0, SCREEN.bandTop);
  fill.addColorStop(1, SCREEN.band);
  roundBox(g, 0, y, w, CARD.bandH, [CARD.round, 0, 0, 0], fill);
  say(g, word, '700 17', SCREEN.white, 12, y + 26);
}

function welcomeCard(g, y, w, h, service) {
  roundBox(g, 0, y, w, h, [CARD.round, 0, 0, 0], SCREEN.paper);
  band(g, y, w, 'Welcome');
  const top = y + CARD.bandH + 16;
  const lineId = service.line.toLowerCase();
  g.fillStyle = LINE_COLOURS[lineId] ?? '#9aa3ad';
  g.fillRect(12, top, 36, 36);
  say(g, `${service.line.toUpperCase()} LINE TO`, '600 10', SCREEN.ink, 56, top + 11);
  g.font = `700 15px ${FONT}`;
  wrapWords(g, service.destination, w - 64).forEach((text, i) => say(g, text, '700 15', SCREEN.ink, 56, top + 30 + i * 16));
  // The real card ends with BART's web address; the game draws no official links.
  say(g, 'Thank you for riding', '400 13', SCREEN.ink, 12, y + h - 26);
  say(g, 'BART', '700 16', SCREEN.ink, 12, y + h - 8);
}

function transfersCard(g, y, w, h, rows) {
  roundBox(g, 0, y, w, h, [CARD.round, 0, 0, 0], SCREEN.paper);
  band(g, y, w, 'Transfers');
  let at = y + CARD.bandH + 22;
  say(g, String(rows.length), '700 12', SCREEN.teal, 12, at);
  for (const [i, { end, along }] of rows.slice(0, 3).entries()) {
    at += 8;
    along.forEach((line, k) => roundBox(g, 12 + k * 11, at, 9, 9, 1.5, LINE_COLOURS[line]));
    const x = 18 + along.length * 11;
    g.font = `700 ${i ? 9 : 12}px ${FONT}`;
    const lines = wrapWords(g, end, w - x - 8);
    lines.forEach((text, k) => say(g, text, `700 ${i ? 9 : 12}`, SCREEN.ink, x, at + 9 + k * 12));
    at += 9 + (lines.length - 1) * 12 + 8;
    g.fillStyle = SCREEN.rule;
    g.fillRect(12, at, w - 24, 1);
    at += 6;
  }
}

function aboardCard(g, y, w, h) {
  const fill = g.createLinearGradient(0, y, 0, y + h);
  fill.addColorStop(0, SCREEN.aboardTop);
  fill.addColorStop(1, SCREEN.aboardFoot);
  roundBox(g, 0, y, w, h, [CARD.round, 0, 0, 0], fill);
  ['Welcome', 'aboard'].forEach((text, i) => say(g, text, '700 17', SCREEN.white, 12, y + 28 + i * 18));
  ['the BART', 'Fleet of the', 'Future'].forEach((text, i) => say(g, text, '700 17', SCREEN.orange, 12, y + 84 + i * 17));
  ['Thank you for', 'riding'].forEach((text, i) => say(g, text, '400 11', SCREEN.white, 12, y + h - 26 + i * 12));
}

/** The right of the screen: the station, and under it the card of this `page`. */
function drawCard(g, service, words, rows, page) {
  const w = SCREEN_BOX.w - CARD.x;
  g.save();
  g.translate(CARD.x, 0);
  g.textAlign = 'left';
  g.textBaseline = 'alphabetic';
  const boarding = words.heading === 'BOARDING';
  roundBox(g, 0, 0, w, CARD.headH, [0, 0, 0, CARD.round], boarding ? SCREEN.boarding : SCREEN.paper);
  say(g, boarding ? 'BOARDING' : 'NEXT', boarding ? '700 14' : '400 14', SCREEN.teal, 9, 17);
  if (!boarding) say(g, NEXT_IN[page % NEXT_IN.length], '400 8', SCREEN.teal, 54, 16);
  g.font = `700 17px ${FONT}`;
  const station = wrapWords(g, words.station, w - 16);
  station.forEach((text, i) => say(g, text, '700 17', SCREEN.ink, 9, 38 + i * 17));
  const y = CARD.headH + CARD.gap;
  const h = SCREEN_BOX.h - y;
  const cards = [() => welcomeCard(g, y, w, h, service), ...(rows.length ? [() => transfersCard(g, y, w, h, rows)] : []), () => aboardCard(g, y, w, h)];
  cards[page % cards.length]();
  g.restore();
}

function drawScreen(g, map, service, words) {
  const { x, y, w, h } = SCREEN_BOX;
  const lineId = service.line.toLowerCase();
  const next = map ? linesAt(map, words.station) : { id: null, lines: [] };
  const rows = map ? transfersAt(map, lineId, next.lines.filter((line) => line !== lineId)) : [];
  g.save();
  g.translate(x, y);
  g.beginPath();
  g.rect(0, 0, w, h);
  g.clip();
  g.fillStyle = SCREEN.land;
  g.fillRect(0, 0, w, h);
  if (map) drawMap(g, map, lineId, next.id, linesAt(map, shortName(service.destination ?? '')).id);
  drawCard(g, service, words, rows, words.page ?? 0);
  g.restore();
}

/**
 * The lamp bar over the cab door of a train's last car: red, where the model has the front's amber.
 * In service the front shows amber and the tail red (Wikimedia Commons 147353211, a Red Line train at
 * 19th St Oakland, and 134710448, the tail of a Yellow Line train at MacArthur). A legacy train's amber box is out at
 * the tail, and two red lamps of their own show it (70455318, 144755892).
 */
export function tailMarker(car) {
  const bar = car.getObjectByName('marker_bar');
  if (!bar) return;
  bar.material = ownMaterial(bar.material);
  if (bar.material.name.startsWith('legacy_')) {
    bar.material.emissiveIntensity = 0;
    return;
  }
  bar.material.emissiveIntensity = bar.material.userData.lampLevel ?? bar.material.emissiveIntensity; // as modelled, though the fronts' lamp may glare now (trainLights.js)
  bar.material.color.set(TAIL_RED);
  bar.material.emissive.set(TAIL_RED);
}

const READ_BACK = { willReadFrequently: true }; // sendSign (textures.js) reads the drawing: from the graphics card that waited 17 ms

/** The destination over the cab door, on its own small canvas. */
function drawOutside(canvas, service) {
  canvas.width = OUTSIDE_PX.w;
  canvas.height = OUTSIDE_PX.h;
  const g = canvas.getContext('2d', READ_BACK);
  const { w, h } = OUTSIDE_PX;
  g.fillStyle = '#000';
  g.fillRect(0, 0, w, h);
  g.fillStyle = lineColour(service);
  g.fillRect(0.03 * w, 0.2 * h, 0.6 * h, 0.6 * h);
  g.fillStyle = AMBER;
  g.textBaseline = 'middle';
  g.font = `600 ${0.72 * h}px ${FONT}`;
  g.fillText(service.destination, 0.16 * w, 0.52 * h, 0.8 * w);
}

/**
 * The legacy cars' only sign that names the destination: a small unit on the sill behind the windshield, lit
 * capitals from the left, white here and coloured by each car's own material (SILL_LETTERS),
 * no square in the line's colour. "MILLBRAE" on a C car.
 */
export function drawSillSign(canvas, service) {
  canvas.width = OUTSIDE_PX.w;
  canvas.height = OUTSIDE_PX.h;
  const g = canvas.getContext('2d', READ_BACK);
  const { w, h } = OUTSIDE_PX;
  g.fillStyle = '#000';
  g.fillRect(0, 0, w, h);
  g.fillStyle = '#fff';
  g.textBaseline = 'middle';
  g.font = `700 ${0.66 * h}px ${SILL_FONT}`;
  g.fillText(service.destination.toUpperCase(), 0.05 * w, 0.54 * h, 0.74 * w); // a long name ends short of the window's frame, which hides the panel's end from the side
  g.fillStyle = '#000'; // the gaps between the dots
  for (let x = 0; x < w; x += SILL_DOT_PX) g.fillRect(x, 0, 1.5, h);
  for (let y = 0; y < h; y += SILL_DOT_PX) g.fillRect(0, y, w, 1.5);
}

/** The pictures one train's signs are drawn in: `glow` for those inside and in the side windows, `outside`, and `sill` on a legacy car. `share`: the size of `glow` against full size. */
function signPictures(atlas, service, words, maps, share = 1) {
  const outsideCanvas = document.createElement('canvas');
  const sillCanvas = document.createElement('canvas');
  const glowCanvas = document.createElement('canvas');
  glowCanvas.width = glowCanvas.height = ATLAS_PX * share;
  const g = glowCanvas.getContext('2d');
  g.scale(share, share); // all below is drawn in the full size's pixels
  if (atlas) g.drawImage(atlas, 0, 0, ATLAS_PX, ATLAS_PX);
  const glow = paintedTexture(glowCanvas);
  const outside = paintedTexture(outsideCanvas);
  const sill = paintedTexture(sillCanvas);
  let shown = '';
  let shownOutside = '';
  const pictures = {
    glow,
    outside,
    sill,
    /** Say where the train goes and what comes next. Redrawn only when that changes, or with `again`. */
    say(nextService, nextWords, again = false) {
      const key = [nextService.line, nextService.destination, nextWords.heading, nextWords.station, nextWords.page].join('|');
      if (key === shown && !again) return;
      shown = key;
      [service, words] = [nextService, nextWords];
      const outsideKey = `${service.line}|${service.destination}`;
      if (outsideKey !== shownOutside) {
        shownOutside = outsideKey;
        drawOutside(outsideCanvas, service);
        drawSillSign(sillCanvas, service);
        sendSign(outside);
        sendSign(sill);
      }
      ledText(g, SIGN_BOX, words.station);
      ledText(g, SIDE_SIGN_BOX, service.destination, lineColour(service));
      drawScreen(g, maps.map, service, words);
      glow.needsUpdate = true;
    },
    redraw: () => pictures.say(service, words, true),
  };
  pictures.say(service, words);
  return pictures;
}

/**
 * Draw the signs of the loaded car models, before carBatch.js shares their materials out.
 * @param {THREE.Object3D[]} cars the D car and the E car models
 * @param {{line: string, destination: string}} service the player's train (ui/routes.js)
 * @param {object[]} stations the run's stations, in order
 */
export function createTrainSigns(cars, service, stations) {
  const panels = { glow: new Set(), outside: new Set() }; // the models' sign materials
  let atlas = null; // the models' own picture: colour swatches the light panels use, and the dark signs
  function collect(car) {
    car.traverse((o) => {
      if (!o.isMesh) return;
      if (o.name === OUTSIDE_PANEL) {
        panels.outside.add(o.material);
        if (o.material.name.startsWith('legacy_')) o.material.emissive.set(SILL_LETTERS[car.getObjectByName('nose_doors') ? 'c' : 'a']); // only the C car has doors in its front
      }
      if (o.material.name === GLOW_MATERIAL && o.material.emissiveMap?.image) {
        atlas ??= o.material.emissiveMap.image;
        panels.glow.add(o.material);
      }
    });
  }
  cars.forEach(collect);
  /** Show a train's pictures on `own`, a model's sign material or a train's copy of it. */
  function hang(material, own, pictures) {
    if (panels.glow.has(material)) own.emissiveMap = pictures.glow;
    else for (const slot of ['map', 'emissiveMap']) if (own[slot]) own[slot] = material.name.startsWith('legacy_') ? pictures.sill : pictures.outside;
  }

  const maps = { map: null }; // BART's lines for the screens, once loaded
  const trains = [signPictures(atlas, service, signWords({ phase: 'dwell', target: 1 }, stations), maps)]; // the player's first
  const modelMaterials = [...panels.glow, ...panels.outside];
  for (const material of modelMaterials) hang(material, material, trains[0]);
  fetch(assetUrl(MAP_DATA_URL))
    .then((response) => (response.ok ? response.json() : Promise.reject(new Error(`HTTP ${response.status}`))))
    .then((data) => {
      maps.map = data;
      for (const train of trains) train.redraw();
    })
    .catch((error) => console.warn(`The cars' map screens have no map: ${error.message}`));

  return {
    /** One more car model for the trains that forTrain makes from now on. */
    add(car) {
      collect(car);
      for (const material of [...panels.glow, ...panels.outside]) {
        if (modelMaterials.includes(material)) continue;
        modelMaterials.push(material);
        hang(material, material, trains[0]);
      }
    },
    /** The player's train: the words change as the doors shut or the train stops. */
    update: (run) => trains[0].say(service, { ...signWords(run, stations), page: Math.floor(performance.now() / 1000 / CARD_SECONDS) }),
    /**
     * Signs for another train: `materials` (Map: the model's material to this train's) for its car
     * copies (carBatch.js copy), and say(where) with where it is (otherTrains.js describe).
     */
    forTrain(where) {
      const pictures = signPictures(atlas, otherService(where), otherWords(where), maps, DETAIL.paintShare);
      trains.push(pictures);
      const materials = new Map(modelMaterials.map((material) => [material, ownMaterial(material)]));
      for (const [material, own] of materials) hang(material, own, pictures);
      return { materials, say: (at) => pictures.say(otherService(at), otherWords(at)) };
    },
  };
}

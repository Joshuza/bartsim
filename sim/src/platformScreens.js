// The full-colour screens that BART puts in place of its red letter boards, station by station. They fit the
// old cases, so the station models stay as they are; platformSigns.js lights their faces with these pictures.
//
// Two screens side by side. The left one, dark, lists the next trains: the destination, the minutes, and a bar in the
// line's colour with a piece for each car. While a train pulls in or stands there it names only that train. The right
// one has a notice, white on blue, under a white bar with the time. Drawn after:
// - 24th St Mission, May 2023 (youtu.be/2M6BTylrOeY from 1:35 to 6:01): both pages, two trains to a page.
// - The same station, July 2025 (youtu.be/mo8zN-SY69w from 6:24 to 9:31): no train icons any more, and a coming train's
//   name goes out and comes back.
// - Glen Park, May 2026 (Commons, BART_train_approaching_platform_1_of_Glen_Park_station_(May_2026).jpg): one train
//   with a piece for each of its six cars, and the notice below.
// - Lake Merritt, May 2021 (bart.gov/node/37401): the colours and letters from close by.
import * as THREE from 'three';
import { arrivalWords, BLINK, blinkDark, clockWords, flashes, pullingIn } from './platformSignText.js';

/** Where photos or films show them. 19th St was "next in line" in 2021, but no picture of its screens has turned up. */
const SCREEN_STATIONS = ['16th Street', '24th Street', 'Glen Park'];
export const hasScreens = (station) => SCREEN_STATIONS.some((name) => station.startsWith(name));

const ROWS = 2; // trains to a page
const MOST_PAGES = 3; // the small boxes at the top count them, three at 24th St Mission
const NOTICE = 'ON TRAINS, KEEP YOUR BAGS AND OTHER ITEMS OFF SEATS. HELP MAKE SURE THERE IS SPACE FOR EVERYONE.';

// "OAK / Dublin" was filmed at 24th St Mission. ASSUMED: the others that pass or end at an airport follow it.
const NAMES = { dublin: 'OAK / Dublin', berryessa: 'OAK / Berryessa', millbrae: 'SFO / Millbrae', 'san francisco int': 'SFO Airport', 'pittsburg/bay': 'Pittsburg/Bay Point' };
function screenName(destination) {
  const key = destination.toLowerCase().replace(/\s*\/\s*/g, '/');
  return Object.entries(NAMES).find(([start]) => key.startsWith(start))?.[1] ?? destination;
}

/** "9 min" for one train. ASSUMED: "Arriving" and "Leaving", as the letter boards have it. */
function minuteWords(train) {
  const words = arrivalWords([train]);
  return /MIN$/.test(words) ? words.toLowerCase() : words.charAt(0) + words.slice(1).toLowerCase();
}

/**
 * A screen's pages from the same trains as a letter board's (platformSigns.js trainGroups).
 * @returns {{alone: boolean, clock: string, trains: {name: string, line: string, cars: number, words: string}[]}[]}
 */
export function screenPages(groups, timeOfDayS) {
  const clock = timeOfDayS == null ? '' : clockWords(timeOfDayS).toLowerCase();
  const due = groups
    .flatMap((g) => g.trains.map((t) => ({ train: t, inS: t.standing ? -1 : t.inS, name: screenName(g.destination), line: String(g.line ?? '').toLowerCase(), cars: t.cars ?? g.cars, words: minuteWords(t) })))
    .filter((t) => t.words)
    .sort((a, b) => a.inS - b.inS);
  const show = ({ name, line, cars, words }) => ({ name, line, cars, words });
  const here = due.find((t) => pullingIn(t.train));
  if (here) return [{ alone: true, flashes: flashes(here.train), clock, trains: [show(here)] }];
  const count = Math.min(MOST_PAGES, Math.max(1, Math.ceil(due.length / ROWS)));
  return Array.from({ length: count }, (_, k) => ({ alone: false, clock, trains: due.slice(k * ROWS, (k + 1) * ROWS).map(show) }));
}

const ATLAS = 1024; // pixels each way
const W = 512; // one board: the letter board's shape, 3.4 wide to 1 high
const H = 150;
const COLUMNS = ATLAS / W;
export const SCREEN_SLOTS = COLUMNS * Math.floor(ATLAS / H);
const GLOW = 1; // the lit panel is as bright as its colours; the letter boards' lamps are 2.5

// BART's line colours as these screens show them, paler than on its maps.
const COLOURS = { red: '#e8364e', orange: '#f59a3c', yellow: '#e6e04c', green: '#4fc46a', blue: '#7cc4ee' };
const DARK = '#161d25'; // the left screen is lit even where it is black
const BLUE = '#1c86dd';
const PAPER = '#e4eef4';
const HEADING = '#1a4f8a';
const INK = '#1b2128';
const WHITE = '#f4f7f9';
const FONT = '"Open Sans", "Helvetica Neue", Arial, sans-serif';

const LEFT = { x: 6, w: 246 }; // the left screen's and the right one's place on the board
const NAME_ROWS = [40, 87]; // a lone train's name, above its bar (drawAlone): what goes out while it flashes
const RIGHT = { x: 262, w: 244 };
const EDGE = 5; // black round both
const CARS = 10; // a ten-car train's bar fills the left screen

/** A bar with a piece for each car. */
function drawCars(g, x, y, { cars, line }) {
  const pitch = (LEFT.w - 12) / CARS;
  g.fillStyle = COLOURS[line] ?? WHITE;
  for (let k = 0; k < cars; k++) g.fillRect(x + k * pitch, y, pitch - 2.5, 7);
}

function drawAlone(g, train) {
  const size = 34;
  g.font = `600 ${size}px ${FONT}`;
  const room = LEFT.w - 20;
  const wide = Math.min(room, g.measureText(train.name).width);
  const x = LEFT.x + (LEFT.w - wide) / 2;
  g.fillStyle = WHITE;
  g.fillText(train.name, x, 78, room);
  const bar = ((LEFT.w - 12) * train.cars) / CARS;
  drawCars(g, LEFT.x + (LEFT.w - bar) / 2, 88, train);
}

function drawList(g, page, k, count) {
  const x = LEFT.x + 7;
  page.trains.forEach((train, i) => {
    const y = i * 62;
    g.fillStyle = WHITE;
    g.font = `600 27px ${FONT}`;
    g.fillText(train.name, x, y + 38, LEFT.w - (i ? 14 : 56));
    const [, number, unit] = /^(\d+)( min)$/.exec(train.words) ?? [null, train.words, ''];
    g.font = `600 21px ${FONT}`;
    g.fillText(number, x, y + 59);
    const after = x + g.measureText(number).width;
    g.font = `600 14px ${FONT}`;
    g.fillText(unit, after, y + 59);
    drawCars(g, x, y + 64, train);
  });
  if (count < 2) return;
  g.strokeStyle = g.fillStyle = WHITE; // which page this is
  for (let i = 0; i < count; i++) g[i === k ? 'fillRect' : 'strokeRect'](LEFT.x + LEFT.w - 7 - 11 * (count - i), 11.5, 9, 7);
}

function drawNotice(g, clock) {
  const { x, w } = RIGHT;
  const bar = 27;
  g.fillStyle = BLUE;
  g.fillRect(x, EDGE, w, H - 2 * EDGE);
  g.fillStyle = PAPER;
  g.fillRect(x, EDGE, w, bar);
  g.font = `600 19px ${FONT}`;
  g.fillStyle = HEADING;
  g.fillText('Announcement', x + 9, EDGE + 20);
  g.font = `600 15px ${FONT}`;
  g.fillStyle = INK;
  g.textAlign = 'right';
  g.fillText(clock, x + w - 6, EDGE + 19);
  g.textAlign = 'left';
  g.font = `600 16px ${FONT}`;
  g.fillStyle = WHITE;
  let line = '';
  let y = EDGE + bar + 18;
  for (const word of `${NOTICE} `.split(' ')) {
    const longer = line ? `${line} ${word}` : word;
    if (word && g.measureText(longer).width <= w - 16) line = longer;
    else {
      g.fillText(line, x + 9, y);
      line = word;
      y += 18;
    }
  }
}

/** Draw page k of a board's pages, W by H pixels from the context's origin. */
export function drawScreen(g, pages, k) {
  g.fillStyle = '#000';
  g.fillRect(0, 0, W, H);
  g.fillStyle = DARK;
  g.fillRect(LEFT.x, EDGE, LEFT.w, H - 2 * EDGE);
  g.textBaseline = 'alphabetic';
  g.textAlign = 'left';
  if (pages[k].alone) drawAlone(g, pages[k].trains[0]);
  else drawList(g, pages[k], k, pages.length);
  drawNotice(g, pages[k].clock);
}

/** The pictures of all screens in one texture, and the material that lights them. */
export function createScreens() {
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = ATLAS;
  const g = canvas.getContext('2d', { willReadFrequently: true }); // kept in memory: it is read again at every change
  const atlas = new THREE.CanvasTexture(canvas);
  atlas.colorSpace = THREE.SRGBColorSpace;
  atlas.flipY = false;
  atlas.anisotropy = 4;
  const material = new THREE.MeshLambertMaterial({ color: 0x080808, emissive: 0xffffff, emissiveIntensity: GLOW, emissiveMap: atlas });
  atlas.userData.shared = material.userData.shared = true; // kept when a station is freed (models.js)
  // A coming train's name goes out in turn: a switch in the shader, the picture is not drawn again.
  const uniforms = { screenDim: { value: 0 }, screenFlash: { value: new Float32Array(Math.ceil(SCREEN_SLOTS / 4) * 4) } };
  material.onBeforeCompile = (shader) => {
    if (!shader.fragmentShader.includes('#include <emissivemap_fragment>')) throw new Error('three.js changed the emissive map chunk: colour screens need a new anchor');
    Object.assign(shader.uniforms, uniforms);
    shader.fragmentShader = `uniform float screenDim;\nuniform vec4 screenFlash[${Math.ceil(SCREEN_SLOTS / 4)}];\n${shader.fragmentShader}`.replace(
      '#include <emissivemap_fragment>',
      `#include <emissivemap_fragment>
      vec2 screenPx = vEmissiveMapUv * ${ATLAS}.0;
      vec2 onBoard = mod(screenPx, vec2(${W}.0, ${H}.0));
      int screenSlot = int(floor(screenPx.y / ${H}.0)) * ${COLUMNS} + int(floor(screenPx.x / ${W}.0));
      if (screenDim > 0.5 && screenSlot < ${SCREEN_SLOTS} && screenFlash[screenSlot / 4][screenSlot % 4] > 0.5 && onBoard.x > ${LEFT.x}.0 && onBoard.x < ${LEFT.x + LEFT.w}.0 && onBoard.y > ${NAME_ROWS[0]}.0 && onBoard.y < ${NAME_ROWS[1]}.0) {
        totalEmissiveRadiance = vec3(${new THREE.Color(DARK).toArray().map((v) => v.toFixed(5)).join(', ')}) * ${GLOW}.0; // the dark screen behind
      }`,
    );
  };
  material.customProgramCacheKey = () => 'platform-screen-flash';
  const corner = (slot) => [(slot % COLUMNS) * W, Math.floor(slot / COLUMNS) * H];
  return {
    material,
    draw(slot, pages, k) {
      g.save();
      g.translate(...corner(slot));
      drawScreen(g, pages, k);
      g.restore();
      atlas.needsUpdate = true;
      uniforms.screenFlash.value[slot] = pages[k].flashes ? 1 : 0;
    },
    /** Put the flashing names out or light them again: call every frame. */
    tick(nowS) {
      uniforms.screenDim.value = blinkDark(nowS, BLINK.screen) ? 1 : 0;
    },
  };
}

/** A slot's corners in the texture, bottom left and top right as a viewer sees them: [u0, v0, u1, v1]. */
export function screenUv(slot) {
  const x = (slot % COLUMNS) * W;
  const y = Math.floor(slot / COLUMNS) * H;
  return [x / ATLAS, (y + H) / ATLAS, (x + W) / ATLAS, y / ATLAS];
}

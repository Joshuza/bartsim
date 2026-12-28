// The live instruments of the legacy A and C cars' cabs: two red digits for the speed the rails command, two green ones for the
// speed the train makes, and the red lamps beside them. The old cab has no map and no dials, and this shows only what the
// real one did. Loaded with the legacy train only; the current cab is cabDisplays.js.
//
// The lamps are drawn on one picture that lies as a thin skin over the console and is added to it as light, so where
// nothing is lit the model's own dark caps show. The model (blender/legacy_cab.py) has cab_lamps, that skin; the parts that
// move, such as cab_handle (cabControls.js); and cab_number_plate over the radio. No geometry is made here.
//
// The C car's console is the A car's with other lamps: only their words light, on black caps, and it has no sign box, number
// plate or tinted shade (blender/legacy_c_cab.py, legacyCabLampsC.js). Its cab_lamps says so with "console": "c".
//
// When each lamp lights: from a 2016 ride in the cab of car 1267 and the Western Railway Museum's
// account of the console. Never lit here, because what sets them off does not happen in the game: FRICTION BRAKE and DYNAMIC
// BRAKE (faults), PROPULSION, BYPASS ACTIVATED, DYNAMIC AND PROPULSION CUT-OUT and the lamps without a name. AUXILIARIES
// flashes at gaps in the third rail, whose places the game does not know. What the screen in the middle said cannot be read
// on any picture, so it only glows. Lit for the whole ride: the POWER and PA keys, the mode in use beside the big knob, and
// the keys of the radio, as in car 1226 on the way into San Francisco ("The Regulars", youtube HNHk4_G7FZ4, 8 s and 72 s).
import * as THREE from 'three';
import { createCabControls } from './cabControls.js';
import { displayState } from './cabDisplays.js';
import { LAMPS } from './legacyCabLamps.js';
import { LAMPS_C } from './legacyCabLampsC.js';
import { bakedLightAsLightMap } from './textures.js';

/** Which of a digit's seven bars are lit, in the order of digitBars: top, upper right, lower right, bottom, lower left, upper left, middle. */
const SEGMENTS = {
  0: '1111110', 1: '0110000', 2: '1101101', 3: '1111001', 4: '0110011', 5: '1011011', 6: '1011111', 7: '1110000', 8: '1111111', 9: '1111011', '-': '0000001', ' ': '0000000',
};
const COLOUR = { command: '#ff2436', actual: '#6cf23a', cap: '#ff1f2c', core: '#ffc9c4', led: '#25e07a', screen: '#6b6d78', radio: '#46b9ff', power: '#bff5d6', pa: '#ffb45a', keys: '#d8361f', mode: '#380403', modeFilm: '#ff6a56' };
/** The C car's: its brake lamps' words are a pale orange, the others red; PA glows red and POWER a warm white ["Driving BART", youtube kD9Wks3bZSM]. */
const COLOUR_C = { ...COLOUR, power: '#ffe2b8', pa: '#d8361f', words: { brk2: '#ffc890', brk3: '#ffc890' } };

/** What tells one car's console from the other's. */
const CONSOLES = { a: { lamps: LAMPS, colour: COLOUR }, c: { lamps: LAMPS_C, colour: COLOUR_C } };

/** @param {string|undefined} kind the model's own mark on cab_lamps, "c" for a C car */
export const consoleOf = (kind) => CONSOLES[kind] ?? CONSOLES.a;

const BRAKE_ON_MPH = 2.5;
const FILM_SCALE = 0.5; // the red film under a label needs no sharp picture

const pad2 = (n) => String(Math.min(99, Math.max(0, Math.round(n)))).padStart(2, '0');

/**
 * What the console shows, as plain values. Pure, so node can test it.
 * @param {ReturnType<typeof displayState>} state
 * @returns {{command: string, actual: string, lamps: string[], leds: boolean, mode: number}} the digits, the names of the lit caps
 *   (legacyCabLamps.js) and whether a speed code above zero is coming in, and which of the four modes is on, counted from the top
 */
export function consoleState(state) {
  const braking = state.frictionBrake || state.electricBrake || state.emergency;
  const open = state.doors !== 'closed';
  const lamps = [
    !braking && !state.zeroSpeed && 'brk2', // every brake is released
    !state.emergency && 'brk3', // out only in an emergency stop
    // The friction brake takes over for the last of the stop: in car 1267 it came on at 2 mph.
    (state.zeroSpeed || state.emergency || (state.frictionBrake && state.actualMph < BRAKE_ON_MPH)) && 'brake_on',
    open && 'door_open',
  ].filter(Boolean);
  return {
    // Without a command from the rails, two red bars.
    command: state.commandMph == null ? '--' : pad2(state.commandMph),
    actual: pad2(state.actualMph),
    lamps,
    leds: (state.commandMph ?? 0) > 0,
    mode: state.mode === 'Automatic' ? 0 : 1, // AUTOMATIC or ROAD MAN
  };
}

/** The seven bars of each of the two digits in a window, as corner points in the panel's millimetres; they lean four degrees. */
function* digitBars([x0, y0, x1, y1]) {
  const { width: w, height: h, gap, stroke: t } = LAMPS.digit;
  const left = (x0 + x1 - 2 * w - gap) / 2;
  const foot = (y0 + y1 - h) / 2;
  const bars = [[t, h - t, w - t, h], [w - t, h / 2, w, h - t / 2], [w - t, t / 2, w, h / 2], [t, 0, w - t, t], [0, t / 2, t, h / 2], [0, h / 2, t, h - t / 2],
    [t, h / 2 - t / 2, w - t, h / 2 + t / 2]];
  for (let digit = 0; digit < 2; digit++) {
    for (const [bar, [a, b, c, d]] of bars.entries()) {
      const lean = ([x, y]) => [left + digit * (w + gap) + x + 0.07 * (y - h / 2), foot + y];
      yield { digit, bar, points: [[a, b], [c, b], [c, d], [a, d]].map(lean) };
    }
  }
}

/** Draw the lit parts on black: the picture is added to what lies under it, so black adds nothing. */
function drawLamps(ctx, shown, { lamps: LAMPS, colour: COLOUR }) {
  ctx.globalCompositeOperation = 'source-over';
  ctx.fillStyle = '#000';
  ctx.fillRect(0, 0, ...LAMPS.canvas);
  const [px0, py0, px1, py1] = LAMPS.panel.at;
  const [mmWide, mmHigh] = LAMPS.panel.mm;
  const kx = (px1 - px0) / mmWide;
  const ky = (py1 - py0) / mmHigh;
  const at = ([x, y]) => [px0 + x * kx, py1 - y * ky];

  for (const name of shown.lamps) {
    const [x0, y0, x1, y1] = LAMPS.caps[name];
    const [a, b] = at([x0, y1]);
    const [c, d] = at([x1, y0]);
    if (LAMPS.words) {
      drawWords(ctx, LAMPS.words[name], [a, b, c, d], COLOUR.words[name] ?? COLOUR.cap);
      continue;
    }
    const glow = ctx.createRadialGradient((a + c) / 2, (b + d) / 2, 2, (a + c) / 2, (b + d) / 2, (c - a) * 0.62);
    glow.addColorStop(0, COLOUR.core); // [VIDEO] VJwRmwJ-pRo: the bulb shows as a pale spot in the middle of a red cap
    glow.addColorStop(0.32, COLOUR.cap);
    glow.addColorStop(1, '#7a0a12');
    ctx.fillStyle = glow;
    ctx.fillRect(a, b, c - a, d - b);
  }
  for (const [which, text] of [['command', shown.command], ['actual', shown.actual]]) {
    ctx.fillStyle = COLOUR[which];
    for (const { digit, bar, points } of digitBars(LAMPS[which])) {
      if (SEGMENTS[text[digit]][bar] !== '1') continue;
      ctx.beginPath();
      points.forEach((p, k) => ctx[k ? 'lineTo' : 'moveTo'](...at(p)));
      ctx.fill();
    }
  }
  const [la, lb, lc, ld] = LAMPS.lcd.at;
  ctx.fillStyle = COLOUR.screen;
  ctx.beginPath();
  ctx.roundRect(la + 2, lb + 3, lc - la - 4, ld - lb - 5, 6);
  ctx.fill();
  const [a, b, c, d] = LAMPS.leds.at;
  if (shown.leds) {
    // [VIDEO] iD0kDk1anm8: 1 and 3 were lit whenever the train had a speed code, 2 was not.
    for (const share of [0.13, 0.87]) {
      ctx.fillStyle = COLOUR.led;
      ctx.beginPath();
      ctx.arc(a + (c - a) * share, (b + d) / 2, (d - b) * 0.22, 0, 2 * Math.PI);
      ctx.fill();
    }
  }
  drawKeys(ctx, shown.mode, { lamps: LAMPS, colour: COLOUR });
  const [ra, rb, , rd] = LAMPS.radio.at;
  ctx.fillStyle = COLOUR.radio; // [VIDEO] VJwRmwJ-pRo, 40 s: the talk group in the city's tunnels, as two lines
  ctx.font = `700 ${Math.round((rd - rb) * 0.36)}px "Courier New", monospace`;
  ctx.textBaseline = 'middle';
  ctx.fillText('ML OPS', ra + 14, rb + (rd - rb) * 0.30);
  ctx.fillText('TRNOP M', ra + 14, rb + (rd - rb) * 0.72);
}

/** A lamp whose words alone light up, in lines across its black cap. */
function drawWords(ctx, words, [a, b, c, d], colour) {
  const lines = words.split('\n');
  const size = Math.min(17, (d - b) / (lines.length + 0.6));
  ctx.save();
  ctx.fillStyle = colour;
  ctx.font = `700 ${size}px "Arimo", Arial, sans-serif`;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  lines.forEach((line, k) => ctx.fillText(line, (a + c) / 2, (b + d) / 2 + (k - (lines.length - 1) / 2) * size * 1.08, c - a - 6));
  ctx.restore();
}

/** The keys and labels that light up, each a pale middle that falls off to its own colour. */
function drawKeys(ctx, mode, { lamps: LAMPS, colour: COLOUR }) {
  const lit = ([a, b, c, d], colour) => {
    const glow = ctx.createRadialGradient((a + c) / 2, (b + d) / 2, 1, (a + c) / 2, (b + d) / 2, (c - a) * 0.6);
    glow.addColorStop(0, '#fff4e4');
    glow.addColorStop(0.9, colour);
    ctx.fillStyle = glow;
    ctx.fillRect(a, b, c - a, d - b);
  };
  lit(LAMPS.power.at, COLOUR.power);
  lit(LAMPS.pa.at, COLOUR.pa);
  const [ma, mb, mc, md] = LAMPS.mode.at;
  const step = (md - mb) / 4;
  ctx.fillStyle = COLOUR.mode; // even and dim: added to the black letters, a bright one would drown them
  ctx.fillRect(ma + 3, mb + step * mode + 3, mc - ma - 6, step - 6);
  // The sign's display is on, but what it said cannot be read: a dim glow at its left.
  if (LAMPS.cluster) {
    const [ca, cb, cc, cd] = LAMPS.cluster.at;
    const glow = ctx.createLinearGradient(ca, 0, cc, 0);
    glow.addColorStop(0, '#0d5a70');
    glow.addColorStop(0.7, '#021014');
    ctx.fillStyle = glow;
    ctx.fillRect(ca, cb, cc - ca, cd - cb);
  }
  const [a, b, c, d] = LAMPS.radio_keys.at;
  ctx.fillStyle = COLOUR.keys;
  for (let k = 0; k < 16; k++) ctx.fillRect(a + ((k % 4) + 0.38) * (c - a) / 4, b + (Math.floor(k / 4) + 0.3) * (d - b) / 4, 6, 8);
}

/**
 * The label of the mode in use is solid red with black letters ["Driving BART", youtube kD9Wks3bZSM, 1:57 and 4:09]. Light added
 * to a white label can only make it paler, so a red film lies under the light: white everywhere else, which changes nothing.
 */
function drawModeFilm(ctx, mode, { lamps: LAMPS, colour: COLOUR }) {
  ctx.fillStyle = '#fff';
  ctx.fillRect(0, 0, ...LAMPS.canvas);
  const [a, b, c, d] = LAMPS.mode.at;
  const step = (d - b) / 4;
  ctx.fillStyle = COLOUR.modeFilm;
  ctx.fillRect(a + 3, b + step * mode + 3, c - a - 6, step - 6);
}

/** A canvas as a texture for a mesh whose texture coordinates start at the top left, as glTF's do. */
function canvasTexture(width, height) {
  const canvas = document.createElement('canvas');
  canvas.width = width;
  canvas.height = height;
  const texture = new THREE.CanvasTexture(canvas);
  texture.flipY = false;
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = 4;
  return { ctx: canvas.getContext('2d'), texture };
}

/** The sun shade tints what is behind it, as coloured film does: the view is multiplied by the film's picture. */
function filmMaterial({ map, defines = {} }) {
  const decode = Object.fromEntries(Object.entries(defines).filter(([name]) => name.startsWith('DECODE_'))); // see textures.js
  const film = new THREE.MeshBasicMaterial({
    name: 'legacy_cab_film', map, side: THREE.DoubleSide, forceSinglePass: true, transparent: true, depthWrite: false, fog: false, toneMapped: false,
    blending: THREE.CustomBlending, blendSrc: THREE.ZeroFactor, blendDst: THREE.SrcColorFactor, blendSrcAlpha: THREE.ZeroFactor, blendDstAlpha: THREE.OneFactor,
  });
  film.defines = decode;
  return film;
}

function meshNamed(root, name, expected = true) {
  let mesh = null;
  root.getObjectByName(name)?.traverse((o) => (mesh ??= o.isMesh ? o : null));
  if (!mesh && expected) console.error(`${name} is not in the legacy car's cab; it stays as modelled.`);
  return mesh;
}

/** The car's own number, stencilled in amber on a black plate over the radio. */
function drawNumber(ctx, number) {
  ctx.fillStyle = '#17150f';
  ctx.fillRect(0, 0, 256, 92);
  ctx.fillStyle = '#dcab2c';
  ctx.font = '700 74px "Arimo", Arial, sans-serif';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  [...String(number)].forEach((digit, k, all) => ctx.fillText(digit, 128 + (k - (all.length - 1) / 2) * 56, 48));
}

/**
 * @param {THREE.Object3D} cabInterior the A or C car's cab_interior node
 * @param {object} track from createTrack
 * @param {(number|null)[]} [cars] each car's number, lead car first (car.js fills it in)
 */
export function createLegacyCabDisplays(cabInterior, track, cars = []) {
  const skin = meshNamed(cabInterior, 'cab_lamps');
  const kind = cabInterior.getObjectByName('cab_lamps')?.userData.console;
  const look = consoleOf(kind);
  const plate = meshNamed(cabInterior, 'cab_number_plate', kind !== 'c');
  const shade = meshNamed(cabInterior, 'sun_visor', kind !== 'c');
  const controls = createCabControls(cabInterior, LAMPS.handle_m);
  const lamps = skin && canvasTexture(...look.lamps.canvas);
  const modeFilm = skin && canvasTexture(...look.lamps.canvas.map((size) => size * FILM_SCALE));
  if (skin) {
    skin.material = new THREE.MeshBasicMaterial({ map: lamps.texture, blending: THREE.AdditiveBlending, transparent: true, depthWrite: false, toneMapped: false });
    skin.renderOrder = 1;
    modeFilm.ctx.scale(FILM_SCALE, FILM_SCALE);
    skin.add(new THREE.Mesh(skin.geometry, filmMaterial({ map: modeFilm.texture }))); // drawn before the light, on the same skin
  }
  if (shade) shade.material = filmMaterial(shade.material);
  const number = plate && canvasTexture(256, 92);
  if (plate) plate.material = new THREE.MeshStandardMaterial({ name: 'legacy_cab_number', map: number.texture, roughness: 0.6 });
  // The cab's baked light is light alone, so the words on the console stay sharp under it (blender/legacy_cab.py bake_cab).
  // cabLight.js sets how strong a _baked material's light is through emissiveIntensity, which the light map then follows.
  const baked = new Set();
  cabInterior.traverse((o) => o.isMesh && o.material.userData.baked_light && baked.add(o.material));
  bakedLightAsLightMap(cabInterior);
  let drawn = '';
  let drawnMode;
  let drawnNumber;

  return {
    /** Once a frame in the cab view: the picture is redrawn, and sent to the graphics card, only when a lamp or digit changes. */
    update(run) {
      for (const material of baked) material.lightMapIntensity = Math.PI * material.userData.baked_light * material.emissiveIntensity;
      const shown = consoleState(displayState(run, track, new Date(0), cars));
      const key = JSON.stringify(shown);
      if (lamps && key !== drawn) {
        drawn = key;
        drawLamps(lamps.ctx, shown, look);
        lamps.texture.needsUpdate = true;
      }
      if (lamps && shown.mode !== drawnMode) {
        drawnMode = shown.mode;
        drawModeFilm(modeFilm.ctx, shown.mode, look);
        modeFilm.texture.needsUpdate = true;
      }
      if (number && cars[0] !== drawnNumber) {
        drawnNumber = cars[0];
        drawNumber(number.ctx, cars[0] ?? '');
        number.texture.needsUpdate = true;
      }
      controls.update(run);
    },
  };
}

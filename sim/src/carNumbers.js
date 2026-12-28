// Each car's own fleet number on its number panels. The car models carry
// car_number_panels (the digits on both flanks at both ends) and roof_number_panel, each with
// UVs 0..1 (u to the right of a viewer facing it, v up) and a default picture
// (blender/fotf_paint.py number_picture, which this file copies). Car copies share that
// material, so each car gets its own copy with its number drawn on a canvas. No geometry is
// made here.
//
// The letter names the end of the car it stands at: Y at a D car's cab, X at its other end, and one of
// each on an E car (blender/fotf_fittings.py has the sources). The flanks' picture holds the number twice,
// with Y in its upper half for the panels at the Y end and with X in its lower half.
//
// Fleet numbers: D cars 3001 to 3310, E cars 4001 to 4760. Wikipedia ("Bay Area Rapid Transit rolling
// stock", infobox, read 2026-12-18) gives 4001 to 4819 for all the E cars ordered, but 760 built: BART had
// 1,070 new cars on 20 July 2026, 310 D and 760 E (bart.gov/about/projects/cars), so 4761 on are still to
// come. The highest number photographed is 4760 (docs/car-references.md). The photos show upright
// digits with a small raised X or Y after them on the flanks, and the digits alone on the roof.
import * as THREE from 'three';
import { ownMaterial } from './carBatch.js';
import { fillNumber } from './legacyDigits.js';
import { DETAIL } from './qualityLevels.js';
import { decodeColourInShader, dropPixelsOnceSent } from './textures.js';
import { LEGACY, LEGACY_C } from './trains.js';

//
// The legacy cars: the 59 A2 cars that ran, and the B2 cars, 1501 to 1774 and 1801
// to 1913 (BARTCHIVES, bartcars.weebly.com).
const range = (from, to) => Array.from({ length: to - from + 1 }, (_, i) => from + i);
const NUMBERS = {
  d: range(3001, 3310),
  e: range(4001, 4760),
  a: [1164, 1195, 1203, 1204, 1205, 1206, 1208, 1210, 1212, 1218, 1219, 1220, 1223, ...range(1225, 1236), 1238, 1239, ...range(1241, 1245), ...range(1247, 1267), 1269, 1270, 1272, 1274, 1275, 1276],
  b: [...range(1501, 1774), ...range(1801, 1913)],
  c: range(301, 450), // C1; the C2 cars were gone by September 2021
};
for (const kind of ['a', 'b', 'c']) NUMBERS[kind] = NUMBERS[kind].filter((number) => ![LEGACY, LEGACY_C].some(({ car }) => car.set.includes(number))); // the player's own
const STEP = 97; // prime, so stepping through a range by it visits every number once before repeating
const SCALE = 2; // canvas pixels per pixel of the model's default picture, at a paintShare of 1 (qualityLevels.js)
// Where things sit on the panel, as fractions of it (fotf_paint.py: digits 0.135 m tall on 0.56 x 0.17 m).
const LAYOUT = { left: 0.0214, base: 0.088, digitHeight: 0.794, digitWidth: 0.741, gap: 0.036, letterHeight: 0.46, letterBase: 0.422 };
const CAP_HEIGHT = 0.714; // of the font size, Open Sans
// Inside, a brushed aluminium plate on the green wall under the amber sign over an end door carries the number and that
// end's raised letter in dark digits: at both ends of an E car (photographed on 4015 X) and at a D car's saloon end
// (3002 X, Wikimedia Commons 67038466, March 2018). The models have none, so addNumberPlates
// makes them as a model loads.
const PLATE_NAME = 'inside_number_panels';
const PLATE_ENDS = { d: ['X'], e: ['Y', 'X'] }; // the ends that carry one
// Measured in both photos against the sign and the door: 165 by 48 mm, 4 mm under the sign's black frame, which
// stands 7 mm round its lit card, so 11 mm under the card; 3 mm off the wall, and the card stands 12 mm out from it.
const PLATE = { widthM: 0.165, heightM: 0.048, underCardM: 0.011, offWallM: 0.003, rowPx: 64 };
const CARD_OUT_M = 0.012;
const PLATE_LAYOUT = { left: 0.09, base: 0.2, digitHeight: 0.55, digitWidth: 0.66, gap: 0.03, letterHeight: 0.3, letterBase: 0.52 };
// The plate's picture: pale metal with fine streaks along it and a darker edge; the letter raised, lit from above.
const PLATE_LOOK = {
  ground: '#c3c6c8', streaks: ['#e4e6e7', '#8f9396'], edge: '#7d8285', light: '#eef0f1', shadow: '#5e6265', layout: PLATE_LAYOUT,
};
// Metal, so it mirrors the saloon as its poles do (carBatch.js SALOON_STEEL takes its name): a soft sheen, by day, at night
// and in a tunnel alike. It gives off no light of its own.
const PLATE_METAL = { metalness: 0.8, roughness: 0.42 };
// The signs, in both models: fotf_saloon_glow cards 0.684 m wide at x -0.342 to 0.342 and y 2.862 to 2.934, one on each end wall.
const SIGN = { material: 'fotf_saloon_glow', halfM: 0.4, lowM: 2.8, highM: 3.0, leastWidthM: 0.5 };
// The legacy cars have no sign over the end door: the plate is centred on the bare wall there, between the door's frame (top at
// 2.940 m) and the ceiling (3.048 m). 255 by 61 mm, its digits 48 mm high, by the 1.187 m doorway in the photos of cars 2514 X
// (Interior_of_BART_C_train.jpg) and 18xx (BART_B_interior.jpg). It is matt there, a
// shade lighter and greener than the cream wall. A cab's wall has none. z: 3 mm off each end wall of the models.
const legacyPlate = (end, z) => ({ end, middle: [0, 2.993, z], facing: end === 'Y' ? -1 : 1, widthM: 0.255, heightM: 0.061 });
const LEGACY_PLATES = { a: [legacyPlate('X', -22.515)], b: [legacyPlate('Y', -0.345), legacyPlate('X', -20.991)], c: [legacyPlate('X', -21.075)] };
const LEGACY_PLATE_LAYOUT = { left: 0.03, base: 0.11, digitHeight: 0.78, digitWidth: 0.72, gap: 0.11, letterHeight: 0.37, letterBase: 0.38 };
const LEGACY_PLATE_LOOK = { ground: '#dcdcc7', layout: LEGACY_PLATE_LAYOUT };
const LEGACY_PLATE_LIGHT = 0.27; // the baked light on the wall round it, against the wall's own colour
/** Bold digits a tenth narrower than the font's, each in the middle of an equal share of the width, as stuck on one by one. */
function digitsApart(g, text, x, base, width, height) {
  const share = width / text.length;
  g.save();
  g.scale(0.9, 1);
  g.font = `700 ${height / CAP_HEIGHT}px "Open Sans", "Helvetica Neue", Arial, sans-serif`;
  [...text].forEach((digit, i) => g.fillText(digit, (x + share * (i + 0.5)) / 0.9 - g.measureText(digit).width / 2, base));
  g.restore();
}
const FOTF_PANELS = [
  ['car_number_panels', '#fbf3dc', ['Y', 'X']], // cream on the flanks, with the end's letter
  ['roof_number_panel', '#141414', ['']], // black on the roof
  [PLATE_NAME, '#1b1c1c', ['Y', 'X'], null, PLATE_LOOK], // dark on the metal plates inside, the Y end's in the upper half
];
const LEGACY_PANELS = [
  ['car_number_panels', '#eeeae0', ['', 'X'], fillNumber], // on the blue band: the number alone at the cab, an X at a plain end
  ['roof_number_panel', '#181616', [''], fillNumber],
  [PLATE_NAME, '#33382b', ['', 'X'], digitsApart, LEGACY_PLATE_LOOK], // dark on the pale plates inside; the letter as on the flanks
];
const PANELS = { d: FOTF_PANELS, e: FOTF_PANELS, a: LEGACY_PANELS, b: LEGACY_PANELS, c: LEGACY_PANELS };
// Where a visit starts in each range, so that the trains are not the same cars on every visit.
const issued = Object.fromEntries(Object.keys(NUMBERS).map((kind) => [kind, Math.floor(Math.random() * 1000)])); // nextNumber wraps it
// Each panel's own material, the one numberCar made for it. A copy of a numbered car shares the panel's material and
// carries its userData, so neither tells whether the material is the panel's own: redrawing a copy's number into it
// repainted the player's lead car and every other D car with it, over and over as the other trains took new
// numbers.
const own = new WeakMap();

/** The next number of a kind of car: every car made in a visit gets a different one. */
function nextNumber(kind) {
  return NUMBERS[kind][(issued[kind]++ * STEP) % NUMBERS[kind].length];
}

/**
 * The digits (in Open Sans, or drawn by fill) and the raised letter where the default picture has them, one row per letter
 * from the top, cut at alpha 0.5; or, with look.ground, on that colour and laid out by look.layout.
 */
function drawDigits(width, height, text, letters, colour, fill, look) {
  const scale = SCALE * DETAIL.paintShare; // kept, so a number drawn again after a change of level is as large as before
  const map = new THREE.DataTexture(digitPixels(width, height, text, letters, colour, fill, scale, look), width * scale, height * scale);
  map.generateMipmaps = true;
  map.minFilter = THREE.LinearMipmapLinearFilter;
  map.magFilter = THREE.LinearFilter;
  map.anisotropy = 4;
  map.colorSpace = THREE.NoColorSpace; // as textures.js paintedTexture: the shader turns sRGB to linear
  map.needsUpdate = true;
  // Each car's own: a whole train's were 68 MB kept in the page. Drawn again if they must go up again.
  dropPixelsOnceSent(map, () => digitPixels(width, height, text, letters, colour, fill, scale, look));
  return map;
}

/** drawDigits' pixels, RGBA, `scale` times the default picture's size. */
function digitPixels(width, height, text, letters, colour, fill, scale, look = {}) {
  const layout = look.layout ?? LAYOUT;
  const canvas = document.createElement('canvas');
  canvas.width = width * scale;
  canvas.height = height * scale;
  const rowHeight = canvas.height / letters.length;
  // Kept in memory, not on the graphics card: getImageData below then reads it at once, where it waited for the card
  // each time, as the other trains were numbered just after the opening move (cold start, 267 ms frames).
  const g = canvas.getContext('2d', { willReadFrequently: true });
  if (look.ground) brushedPlate(g, canvas.width, canvas.height, letters.length, look);
  g.fillStyle = colour;
  g.textBaseline = 'alphabetic';
  const put = (words, row, left, base, capHeight, width) => {
    g.font = `700 ${(capHeight * rowHeight) / CAP_HEIGHT}px "Open Sans", "Helvetica Neue", Arial, sans-serif`;
    const natural = g.measureText(words).width;
    g.save();
    g.translate(left * canvas.width, (row + 1 - base) * rowHeight);
    if (width) g.scale((width * canvas.width) / natural, 1);
    g.fillText(words, 0, 0);
    g.restore();
  };
  letters.forEach((letter, row) => {
    if (fill) fill(g, text, layout.left * canvas.width, (row + 1 - layout.base) * rowHeight, layout.digitWidth * canvas.width, layout.digitHeight * rowHeight);
    else put(text, row, layout.left, layout.base, layout.digitHeight, layout.digitWidth);
    if (!letter) return;
    const letterAt = () => put(letter, row, layout.left + layout.digitWidth + layout.gap, layout.letterBase, layout.letterHeight);
    if (look.light) raised(g, letterAt, colour, look, canvas.height / 96);
    else letterAt();
  });
  // The canvas is black where nothing is drawn, and far off that black bled into the digits. So the
  // picture is one flat colour, and only its alpha has the shape of the digits.
  const picture = g.getImageData(0, 0, canvas.width, canvas.height);
  if (look.ground) return new Uint8Array(picture.data.buffer); // a plate: opaque, as drawn
  const flat = new THREE.Color(colour).getRGB({}, THREE.SRGBColorSpace);
  const [r, gr, b] = [flat.r * 255, flat.g * 255, flat.b * 255];
  const pixels = picture.data;
  for (let i = 0; i < pixels.length; i += 4) {
    pixels[i] = r;
    pixels[i + 1] = gr;
    pixels[i + 2] = b;
  }
  return new Uint8Array(picture.data.buffer);
}

/**
 * Give one car copy its own number on its flank and roof panels, or a new one: a train on the other track
 * takes new numbers for each trip it runs (otherTrains.js).
 * @param {THREE.Object3D} car a car copy
 * @param {'d' | 'e' | 'a' | 'b'} kind (trains.js car.kinds)
 * @param {number} [number] a number of its own instead of the next one
 * @returns {number} the number drawn
 */
export function numberCar(car, kind, number = nextNumber(kind)) {
  for (const [name, colour, letters, fill, look] of PANELS[kind]) {
    const panel = car.getObjectByName(name);
    if (!panel) continue;
    const had = own.get(panel) === panel.material; // numbered before: its material is its own to draw into
    const size = panel.userData.numberSize ?? panel.material?.map?.image; // the default picture's size
    if (!size) continue;
    const material = had ? panel.material : ownMaterial(panel.material);
    if (had) material.map.dispose();
    own.set(panel, material);
    material.alphaToCoverage = true; // smooth edges: cut at half alpha alone, the digits had steps
    material.map = drawDigits(size.width, size.height, String(number), letters, colour, fill, look);
    if (material.emissiveMap) material.emissiveMap = material.map; // the legacy plates' light
    material.map.userData.number = number; // what the picture shows, for the checks
    panel.material = material;
    const onNose = name === 'car_number_panels' && car.getObjectByName('nose_number_panel'); // the legacy A car's small copy over the headlight
    if (onNose) onNose.material = material;
    panel.userData.numberSize = { width: size.width, height: size.height };
  }
  car.userData.carNumber = number;
  return number;
}

/** The signs over a saloon's end doors, in its frame, front first: the z of each one's face, and its width, top and bottom. */
function endSigns(saloon) {
  saloon.updateWorldMatrix(true, true);
  const toSaloon = new THREE.Matrix4().copy(saloon.matrixWorld).invert();
  const place = new THREE.Matrix4();
  const point = new THREE.Vector3();
  const byZ = new Map(); // millimetres -> the points there
  saloon.traverse((mesh) => {
    if (!mesh.isMesh || mesh.material?.name !== SIGN.material) return;
    place.multiplyMatrices(toSaloon, mesh.matrixWorld);
    const positions = mesh.geometry.attributes.position;
    for (let i = 0; i < positions.count; i++) {
      point.fromBufferAttribute(positions, i).applyMatrix4(place);
      if (Math.abs(point.x) > SIGN.halfM || point.y < SIGN.lowM || point.y > SIGN.highM) continue;
      const key = Math.round(point.z * 1000);
      if (!byZ.has(key)) byZ.set(key, []);
      byZ.get(key).push(point.clone());
    }
  });
  return [...byZ]
    .map(([key, points]) => {
      const xs = points.map((p) => p.x);
      const ys = points.map((p) => p.y);
      return { x: (Math.max(...xs) + Math.min(...xs)) / 2, z: key / 1000, width: Math.max(...xs) - Math.min(...xs), top: Math.max(...ys), bottom: Math.min(...ys) };
    })
    .filter((sign) => sign.width >= SIGN.leastWidthM)
    .sort((a, b) => b.z - a.z);
}

/**
 * Where the plates of PLATE_ENDS go, under the end signs, in the saloon's frame (as addNumberPlates takes them), or null
 * where the model has not both signs.
 */
function placesUnderSigns(saloon, ends, kind) {
  const signs = endSigns(saloon);
  if (signs.length < 2) {
    console.warn(`carNumbers: found ${signs.length} end signs in a ${kind} car, so it has no number plates inside`);
    return null;
  }
  const middleZ = (signs[0].z + signs.at(-1).z) / 2;
  return ends.map((end) => {
    const sign = end === 'Y' ? signs[0] : signs.at(-1);
    const facing = Math.sign(middleZ - sign.z); // into the saloon
    const { widthM, heightM } = PLATE;
    const middle = [sign.x, sign.bottom - PLATE.underCardM - heightM / 2, sign.z - facing * (CARD_OUT_M - PLATE.offWallM)];
    return { end, facing, widthM, heightM, middle };
  });
}

/**
 * Add the number plates inside a model, one mesh on its "saloon" node, before the model goes into its batch: numberCar then
 * draws each car's number on them. They go under the end signs (PLATE_ENDS), or where `places` says, for a model with no
 * signs to hang them from. Other models, and those without both signs, get none.
 * @param {THREE.Object3D} model a car model as loaded
 * @param {string} kind trains.js car.kinds
 * @param {{end: 'Y' | 'X', middle: number[], facing: 1 | -1, widthM: number, heightM: number}[]} [places] each plate's
 *   middle in the saloon node's frame, the way along z it faces, and its size
 * @returns {number} how many plates it has
 */
export function addNumberPlates(model, kind, places = null) {
  const saloon = model.getObjectByName('saloon');
  const ends = PLATE_ENDS[kind];
  const chosen = saloon && (places ?? LEGACY_PLATES[kind] ?? (ends ? placesUnderSigns(saloon, ends, kind) : null));
  if (!chosen?.length) return 0;
  const [positions, normals, uvs, index] = [[], [], [], []];
  for (const { end, middle: [x, y, z], facing, widthM, heightM } of chosen) {
    const [left, right] = [x - (facing * widthM) / 2, x + (facing * widthM) / 2]; // as seen by someone facing the plate
    const [top, bottom] = [y + heightM / 2, y - heightM / 2];
    const [vTop, vBottom] = end === 'Y' ? [0, 0.5] : [0.5, 1]; // the picture's rows, from its top
    const first = positions.length / 3;
    positions.push(left, bottom, z, right, bottom, z, right, top, z, left, top, z);
    for (let k = 0; k < 4; k++) normals.push(0, 0, facing);
    uvs.push(0, vBottom, 1, vBottom, 1, vTop, 0, vTop);
    index.push(first, first + 1, first + 2, first, first + 2, first + 3);
  }
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
  geometry.setAttribute('normal', new THREE.Float32BufferAttribute(normals, 3));
  geometry.setAttribute('uv', new THREE.Float32BufferAttribute(uvs, 2));
  geometry.setIndex(index);
  const blank = new THREE.DataTexture(new Uint8Array([195, 198, 200, 255]), 1, 1); // the plate's metal, until numberCar draws on it
  blank.needsUpdate = true;
  const material = new THREE.MeshStandardMaterial(LEGACY_PLATES[kind]
    ? { name: 'legacy_saloon_lit_number_plate', map: blank, emissiveMap: blank, emissive: 0xffffff, emissiveIntensity: LEGACY_PLATE_LIGHT, roughness: 0.8 }
    : { name: 'fotf_saloon_steel_number_plate', map: blank, ...PLATE_METAL });
  const plates = new THREE.Mesh(geometry, material);
  plates.name = PLATE_NAME;
  const { widthM, heightM } = chosen[0];
  plates.userData.numberSize = { width: Math.round((PLATE.rowPx * widthM) / heightM), height: PLATE.rowPx * 2 }; // a row per end letter
  saloon.add(plates);
  decodeColourInShader(plates); // its picture is sRGB, as the models' are
  return chosen.length;
}

/** A plate's ground under its digits; for metal, fine streaks along it and a darker edge round each end's row (PLATE_LOOK). */
function brushedPlate(g, width, height, rows, look) {
  g.fillStyle = look.ground;
  g.fillRect(0, 0, width, height);
  if (!look.streaks) return; // a plain painted plate (the legacy cars')
  let seed = 2786; // the same streaks on every plate
  const next = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  for (let y = 0; y < height; y++) {
    g.globalAlpha = 0.3 * next();
    g.fillStyle = look.streaks[next() < 0.5 ? 0 : 1];
    g.fillRect(0, y, width, 1);
  }
  g.globalAlpha = 1;
  const rowHeight = height / rows;
  const edge = Math.max(1, rowHeight / 24);
  g.strokeStyle = look.edge;
  g.lineWidth = edge;
  for (let row = 0; row < rows; row++) g.strokeRect(edge / 2, row * rowHeight + edge / 2, width - edge, rowHeight - edge);
}

/** A raised letter, lit from above: its bright top edge and shaded foot, `px` out, under the letter itself. */
function raised(g, draw, colour, look, px) {
  for (const [shift, shade] of [[-px, look.light], [px, look.shadow]]) {
    g.save();
    g.translate(0, shift);
    g.fillStyle = shade;
    draw();
    g.restore();
  }
  g.fillStyle = colour;
  draw();
}

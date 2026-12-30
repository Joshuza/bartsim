// The pictures on the two cab screens, drawn on a 2D canvas from the plain values that
// cabDisplays.js works out. Drawing only: no three.js, no run, no geometry.
//
// The layout follows the screens as photographed in service (the sources and
// their licences are in docs/car-references.md, "Cab screens"):
//   [PHOTO, reference only] Amy Osborne for the SF Chronicle, 18 March 2019 (screen clock
//           03-18-2019), two views of both screens, and a front-on photo of
//           17 January 2018. VATC on the left, OPERATING on the right, slate blue with lighter
//           outlined panels and near-black tiles.
//           VATC: a "REQUESTED ACCELERATION" bar scaled 3 to -3 with a lime fill from 0; a
//           dial whose ring is cut into 5 mph cells from 0 at the bottom round to 100 at the
//           bottom right, lime inside the ring up to the speed and a red mark on its edge at
//           the command; "Actual:" (lime), "Modified by: NONE", "Oper.:" (yellow) and "Cmd.:"
//           (red) to a tenth of a mph; on the right Perform. LEVEL 2, Train # 0000, Stop Mode
//           NORMAL, Destination # 0000, Service Stop, Train Station Release, Door Mode NORMAL,
//           Start Up; below, VATC Health NORMAL, Train Length 10 VEHL, Friction Brk Cut-out
//           0 TRUCKS, Stop Position 10, Door Transm. NO TRANS., Distance to Stop 700.0 ft, and
//           Non Zero Speed Command (lit), Half Acceleration, Half Speed, Trainline Integrity
//           (lit), Train Berthed, BPM Mode.
//           OPERATING: a dot and a sun button; one tile per car by number with a door icon
//           and a flag on the lead car; Operation Mode AUTO, Friction Brake On, a lit tile,
//           Zero Speed, Electric Brake On, Emergency Stop; Destination, Previous Stop and Next
//           Stop stacked; Cut-Outs and Bypasses and End Door Lock Status at the top right.
//   [PHOTO] Nick Doty, Flickr 30323745672, 16 October 2016, CC BY 2.0: the 2016 software,
//           whose right column adds Speed Limit, VSS Recent Speed, AAS Active, HVAC Cut-Out.
//   [PUB]   Sandia SAND2000-8206 (1999): automatic operation holds 2 mph under the command,
//           which both 2019 photos show (Oper. 34.0, Cmd. 36.0), so Oper. is the speed the
//           automatic operation runs to.
//   [VIDEO, reference only] BART, YouTube OBm9mtqV8xE (2025): the red menu button.
// ASSUMPTION: what lights Service Stop, Train Station Release (yellow, for the "orange light"
// the Chronicle says flashes when it is time to go) and Door Transm., the fault words in VATC
// Health, the lit OPERATING tile read as Doors Closed, and the door icons turning lime.
// The text is larger than on the real screens so that the numbers read from the seat. The
// figures are Open Sans's own, which are tabular, so a changing number never shifts.

const W = 512; // layout units; the canvas is SCALE times this
const H = 384;
export const SCALE = 2;
export const CANVAS = { width: W * SCALE, height: H * SCALE };
const DIAL_MAX_MPH = 100;
const ACCEL_SCALE_MPHPS = 3; // the bar runs from +3 to -3 mph/s

const C = {
  slate: '#333d49',
  panel: '#3d4855',
  outline: '#697583',
  ring: '#b4c1cf',
  tile: '#242c35',
  readout: '#202934',
  text: '#e7edf4',
  dim: '#b7c3d0',
  lime: '#87bb55',
  red: '#b44b49',
  pink: '#ff6b6b',
  menu: '#c0141c',
  yellow: '#f2d23c',
};
// One font family for the HUD and the cab screens (sim/src/ui/base.css loads it).
const SANS = '"Open Sans", sans-serif';
const CONDENSED = '"Open Sans Condensed", "Open Sans", sans-serif';

function text(ctx, value, x, y, { size = 12, weight = 600, colour = C.text, align = 'center', font = CONDENSED, max } = {}) {
  ctx.font = `${weight} ${size}px ${font}`;
  ctx.fillStyle = colour;
  ctx.textAlign = align;
  ctx.textBaseline = 'middle';
  ctx.fillText(value, x, y, max);
}

/** Lines of text centred on (x, y), one size, spaced a little more than the size. */
function lines(ctx, value, x, y, options) {
  const rows = value.split('\n');
  const step = (options.size ?? 12) * 1.08;
  rows.forEach((row, i) => text(ctx, row, x, y + (i - (rows.length - 1) / 2) * step, options));
}

function panel(ctx, x, y, w, h) {
  ctx.beginPath();
  ctx.roundRect(x, y, w, h, 2);
  ctx.fillStyle = C.panel;
  ctx.fill();
  ctx.lineWidth = 1.2;
  ctx.strokeStyle = C.outline;
  ctx.stroke();
}

/** A rounded tile with a label; lit 'on' (lime), 'fault' (red), 'warn' (yellow) or 'off'. */
function tile(ctx, x, y, w, h, label, lit = 'off', size = 10) {
  const fill = { on: C.lime, fault: C.red, warn: C.yellow, off: C.tile }[lit];
  ctx.beginPath();
  ctx.roundRect(x, y, w, h, 2);
  ctx.fillStyle = fill;
  ctx.fill();
  ctx.lineWidth = 1;
  ctx.strokeStyle = lit === 'off' ? C.outline : fill;
  ctx.stroke();
  const ink = lit === 'on' || lit === 'warn' ? '#14200c' : C.text;
  lines(ctx, label, x + w / 2, y + h / 2, { size, colour: ink, max: w - 6 });
}

/** A tile with a small label over a larger value, as the VATC's fields are drawn. */
function field(ctx, x, y, w, h, label, value, lit = 'off', size = 9) {
  tile(ctx, x, y, w, h, '', lit);
  const ink = lit === 'on' || lit === 'warn' ? '#14200c' : C.text;
  const labelInk = lit === 'off' ? C.dim : ink;
  const rows = label.split('\n');
  const top = y + h / 2 - ((rows.length + 1) * size * 1.1) / 2 + size * 0.55;
  rows.forEach((row, i) => text(ctx, row, x + w / 2, top + i * size * 1.1, { size, colour: labelInk, max: w - 6 }));
  text(ctx, value, x + w / 2, top + rows.length * size * 1.1 + 1, { size: size + 1.5, weight: 700, colour: ink, max: w - 6 });
}

/** Title in the middle, the brightness sun on the left, date, time and the menu button on the right. */
function header(ctx, title, clock, dot = false) {
  ctx.fillStyle = C.slate;
  ctx.fillRect(0, 0, W, H);
  ctx.strokeStyle = C.outline;
  ctx.lineWidth = 1;
  ctx.beginPath();
  for (const x of [56, 392, 466]) {
    ctx.moveTo(x, 4);
    ctx.lineTo(x, 30);
  }
  ctx.moveTo(4, 34);
  ctx.lineTo(W - 4, 34);
  ctx.stroke();
  const sunX = dot ? 40 : 30;
  ctx.fillStyle = C.text;
  ctx.beginPath();
  ctx.arc(sunX, 17, 4, 0, Math.PI * 2);
  if (dot) ctx.arc(16, 17, 2.5, 0, Math.PI * 2);
  ctx.fill();
  for (let k = 0; k < 8; k++) {
    const a = (k * Math.PI) / 4;
    ctx.fillRect(sunX + 7 * Math.cos(a) - 1, 17 + 7 * Math.sin(a) - 1, 2, 2);
  }
  text(ctx, title, 224, 18, { size: 15, weight: 500, font: SANS });
  text(ctx, clock.date, 429, 11, { size: 10 });
  text(ctx, clock.time, 429, 25, { size: 10 });
  ctx.fillStyle = C.menu;
  ctx.beginPath();
  ctx.roundRect(474, 5, 30, 25, 3);
  ctx.fill();
  ctx.fillStyle = C.text;
  for (const y of [11, 16.5, 22]) ctx.fillRect(481, y, 16, 2);
}

// The photo shows a cool windshield reflection on the speed display and much less on
// the angled operating display. Keep both subtle so live readings stay legible.
function screenGlass(ctx, reflection) {
  const glare = ctx.createLinearGradient(0, 0, W, H);
  glare.addColorStop(0, `rgba(177, 198, 230, ${reflection})`);
  glare.addColorStop(0.55, `rgba(177, 198, 230, ${reflection * 0.28})`);
  glare.addColorStop(1, 'rgba(177, 198, 230, 0)');
  ctx.fillStyle = glare;
  ctx.fillRect(0, 0, W, H);
  ctx.strokeStyle = '#171c24';
  ctx.lineWidth = 4;
  ctx.strokeRect(2, 2, W - 4, H - 4);
}

const fixed = (x) => (x == null ? '--' : x.toFixed(1));

// ---------------------------------------------------------------- VATC (the main screen)

const DIAL = { x: 212, y: 160, outer: 112, inner: 94 };
// 0 mph just left of straight down, then clockwise up the left, over the top and down the
// right to 100 mph at the lower right, as on the photos.
const DIAL_START = 0.6 * Math.PI;
const DIAL_SWEEP = 1.6 * Math.PI;
const dialAngle = (mph) => DIAL_START + (DIAL_SWEEP * Math.min(Math.max(mph, 0), DIAL_MAX_MPH)) / DIAL_MAX_MPH;

function accelerationBar(ctx, mphps) {
  lines(ctx, 'REQUESTED\nACCELERATION', 38, 52, { size: 7.5, colour: C.text });
  const x = 32;
  const top = 70;
  const bottom = 264;
  const zero = (top + bottom) / 2;
  const perUnit = (zero - top) / ACCEL_SCALE_MPHPS;
  ctx.fillStyle = C.tile;
  ctx.fillRect(x, top, 18, bottom - top);
  ctx.fillStyle = C.lime;
  const h = Math.max(-ACCEL_SCALE_MPHPS, Math.min(ACCEL_SCALE_MPHPS, mphps)) * perUnit;
  ctx.fillRect(x, Math.min(zero, zero - h), 18, Math.max(Math.abs(h), 1.5));
  for (let k = ACCEL_SCALE_MPHPS; k >= -ACCEL_SCALE_MPHPS; k--) {
    const y = zero - k * perUnit;
    ctx.fillStyle = C.dim;
    ctx.fillRect(x - 6, y - 0.5, 4, 1);
    text(ctx, String(k), x - 12, y, { size: 8, colour: C.dim });
  }
}

function ringArc(ctx, from, to, r0, r1, colour) {
  ctx.beginPath();
  ctx.arc(DIAL.x, DIAL.y, r1, dialAngle(from), dialAngle(to));
  ctx.arc(DIAL.x, DIAL.y, r0, dialAngle(to), dialAngle(from), true);
  ctx.closePath();
  ctx.fillStyle = colour;
  ctx.fill();
}

function dial(ctx, s) {
  const { x, y, outer, inner } = DIAL;
  // the lime fill inside the ring, up to the speed
  if (s.actualMph > 0.05) ringArc(ctx, 0, s.actualMph, inner, outer, s.alarm ? C.red : C.lime);
  // the ring: two arcs cut into 5 mph cells
  ctx.strokeStyle = C.ring;
  ctx.lineWidth = 1;
  for (const r of [inner, outer]) {
    ctx.beginPath();
    ctx.arc(x, y, r, dialAngle(0), dialAngle(DIAL_MAX_MPH));
    ctx.stroke();
  }
  for (let mph = 0; mph <= DIAL_MAX_MPH; mph += 5) {
    const a = dialAngle(mph);
    ctx.beginPath();
    ctx.moveTo(x + inner * Math.cos(a), y + inner * Math.sin(a));
    ctx.lineTo(x + outer * Math.cos(a), y + outer * Math.sin(a));
    ctx.stroke();
    text(ctx, String(mph), x + (inner - 10) * Math.cos(a), y + (inner - 10) * Math.sin(a), { size: 8, colour: C.text });
  }
  // the command: a red mark on the outer edge of the ring
  if (s.commandMph != null) ringArc(ctx, s.commandMph - 1, s.commandMph + 1, outer, outer + 6, C.red);
  text(ctx, 'mph', 322, 52, { size: 11, colour: C.text });
}

function readout(ctx, cx, cy, label, value, colour, size = 18) {
  ctx.beginPath();
  ctx.roundRect(cx - 32, cy - 20, 64, 40, 4);
  ctx.fillStyle = C.readout;
  ctx.fill();
  text(ctx, label, cx, cy - 9, { size: 10, colour, max: 60 });
  text(ctx, value, cx, cy + 7, { size, weight: 700, colour, font: SANS, max: 60 });
}

export function drawVatc(ctx, s) {
  ctx.setTransform(SCALE, 0, 0, SCALE, 0, 0);
  header(ctx, 'VATC', s.clock);
  panel(ctx, 6, 40, 336, 236);
  accelerationBar(ctx, s.requestedMphps);
  dial(ctx, s);
  readout(ctx, DIAL.x, DIAL.y - 46, 'Actual:', fixed(s.actualMph), C.lime, 20);
  readout(ctx, DIAL.x - 34, DIAL.y + 2, 'Modified by:', 'NONE', C.text, 13);
  readout(ctx, DIAL.x + 34, DIAL.y + 2, 'Oper.:', fixed(s.operMph), C.yellow, 15);
  readout(ctx, DIAL.x, DIAL.y + 50, 'Cmd.:', fixed(s.commandMph), C.pink, 15);

  // The block on the right, as on the 2019 photos. ASSUMPTION: Train # and Destination # stay
  // at 0000 as photographed, and what lights Service Stop and Train Station Release.
  panel(ctx, 348, 40, 158, 236);
  const fields = [
    ['Perform.', 'LEVEL 2'],
    ['Train #', '0000'],
    ['Stop Mode', s.mode === 'Automatic' ? 'NORMAL' : 'MANUAL'],
    ['Destination #', '0000'],
    ['Service\nStop', null, s.serviceStop ? 'on' : 'off'],
    ['Train Station\nRelease', null, s.stationRelease ? 'warn' : 'off'],
    ['Door Mode', 'NORMAL'],
    ['Start\nUp', null],
  ];
  fields.forEach(([label, value, lit = 'off'], i) => {
    const [x, y] = [354 + (i % 2) * 76, 46 + Math.floor(i / 2) * 57];
    if (value == null) tile(ctx, x, y, 70, 51, label, lit, 10);
    else field(ctx, x, y, 70, 51, label, value, lit);
  });

  // Two rows of six tiles under the dial.
  panel(ctx, 6, 282, 500, 96);
  const doorTransmission = s.berthed && s.doorSide ? s.doorSide.toUpperCase() : 'NO TRANS.';
  const top = [
    ['VATC\nHealth', s.health.text, s.health.lit],
    ['Train\nLength', `${s.trainLength} VEHL`, 'off'],
    ['Friction Brk\nCut-out', '0 TRUCKS', 'off'],
    ['Stop\nPosition', String(s.trainLength), 'off'],
    ['Door\nTransm.', doorTransmission, s.doors === 'open' ? 'on' : s.doors === 'closing' ? 'warn' : 'off'],
    ['Distance\nto Stop', s.stopFt == null ? '--' : `${s.stopFt.toFixed(1)} ft`, 'off'],
  ];
  top.forEach(([label, value, lit], i) => field(ctx, 12 + i * 82, 287, 78, 44, label, value, lit, 8.5));
  const bottom = [
    ['Non Zero Speed\nCommand', s.commandMph > 0 ? 'on' : 'off'],
    ['Half\nAcceleration', 'off'],
    ['Half\nSpeed', 'off'],
    ['Trainline\nIntegrity', s.emergency ? 'off' : 'on'],
    ['Train\nBerthed', s.berthed ? 'on' : 'off'],
    ['BPM\nMode', 'off'],
  ];
  bottom.forEach(([label, lit], i) => tile(ctx, 12 + i * 82, 335, 78, 38, label, lit, 9.5));
  screenGlass(ctx, 0.24);
}

// ---------------------------------------------------------------- OPERATING (the side screen)

/** A small door: a rounded outline split down the middle, lime when that car's doors are open. */
function doorIcon(ctx, x, y, colour) {
  ctx.strokeStyle = colour;
  ctx.fillStyle = colour;
  ctx.lineWidth = 1.2;
  ctx.beginPath();
  ctx.roundRect(x - 5, y - 6, 10, 12, 2);
  ctx.stroke();
  ctx.fillRect(x - 0.5, y - 6, 1, 12);
}

/** One tile per car by number, the lead car at the right with the train heading right. */
function carStrip(ctx, s) {
  panel(ctx, 6, 40, 500, 54);
  const n = s.cars.length;
  const gap = 4;
  const w = (468 - gap * (n - 1)) / n;
  const doorColour = { open: C.lime, opening: C.lime, closing: C.yellow }[s.doors] ?? C.text;
  s.cars.forEach((number, i) => {
    const x = 12 + (n - 1 - i) * (w + gap); // car 1 at the right
    ctx.beginPath();
    ctx.roundRect(x, 48, w, 40, 3);
    ctx.fillStyle = s.emergency ? C.red : C.tile;
    ctx.fill();
    ctx.strokeStyle = '#5f6d77';
    ctx.lineWidth = 1;
    ctx.stroke();
    text(ctx, number == null ? '----' : String(number), x + w / 2, 58, { size: 11, weight: 700, max: w - 4 });
    doorIcon(ctx, x + w / 2, 76, doorColour);
  });
  // the lead car's flag, lime as on the 2019 photo
  ctx.fillStyle = C.lime;
  ctx.fillRect(12 + (n - 1) * (w + gap) + w - 9, 50, 7, 7);
  ctx.fillStyle = C.text;
  ctx.beginPath();
  ctx.moveTo(502, 68);
  ctx.lineTo(486, 59);
  ctx.lineTo(486, 77);
  ctx.fill();
}

function stopTile(ctx, x, y, w, h, label, name) {
  ctx.beginPath();
  ctx.roundRect(x, y, w, h, 2);
  ctx.fillStyle = '#121619';
  ctx.fill();
  text(ctx, label, x + w / 2, y + h / 2 - 8, { size: 10, colour: C.dim });
  text(ctx, name, x + w / 2, y + h / 2 + 7, { size: 13, weight: 700, font: SANS, max: w - 8 });
}

export function drawOperating(ctx, s) {
  ctx.setTransform(SCALE, 0, 0, SCALE, 0, 0);
  header(ctx, 'OPERATING', s.clock, true);
  carStrip(ctx, s);

  panel(ctx, 6, 100, 330, 278);
  const route = [
    ['Destination:', s.destination],
    ['Previous Stop:', s.previousName],
    ['Next Stop:', s.nextName],
  ];
  route.forEach(([label, name], i) => stopTile(ctx, 38, 110 + i * 47, 266, 41, label, name));

  // Keep the small colored indicators together below the route readouts, as seen
  // through the right-hand display's glass in the reference.
  const status = [
    [`Operation\nMode\n${s.mode === 'Automatic' ? 'AUTO' : 'MANUAL'}`, 'off'],
    ['Friction\nBrake On', s.frictionBrake ? 'on' : 'off'],
    ['Doors\nClosed', s.doors === 'closed' ? 'on' : s.doors === 'closing' ? 'warn' : 'off'],
    ['Zero\nSpeed', s.zeroSpeed ? 'on' : 'off'],
    ['Electric\nBrake On', s.electricBrake ? 'on' : 'off'],
    ['Emergency\nStop', s.emergency ? 'fault' : 'off'],
  ];
  status.forEach(([label, lit], i) => tile(ctx, 32 + (i % 3) * 94, 257 + Math.floor(i / 3) * 51, 90, 46, label, lit, 10));

  // The column on the right: two tiles at the top on the 2019 photos, the rest as in 2016.
  panel(ctx, 342, 100, 164, 278);
  const right = [
    ['Cut-Outs and\nBypasses', 'off'],
    ['End Door\nLock Status', 'on'],
    [`Speed Limit\n${s.limitMph} mph`, 'off'],
    ['VSS Recent\nSpeed', 'off'],
    ['AAS\nActive', 'off'],
    ['HVAC\nCut-Out', 'off'],
  ];
  right.forEach(([label, lit], i) => tile(ctx, 348 + (i % 2) * 80, 108 + Math.floor(i / 2) * 90, 74, 82, label, lit, 11));
  screenGlass(ctx, 0.08);
}

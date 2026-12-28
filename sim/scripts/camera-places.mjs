// Measures in the models what the views need to know about places along the line (src/views/placesTable.js),
// so that the game never has to look for it while the train moves:
//   - the stops where Outside's usual angle cannot see the train, for how long, and how well each angle on the platform does
//   - where to stand on each platform, and beside the track every SPOT_EVERY_M, to see the train come for longest
//
//   SIM_URL=http://localhost:<your own port>/ node scripts/camera-places.mjs measure <north|south> <from s> <to s> <out.json> [stops|open]
//   node scripts/camera-places.mjs write <out.json> ...      writes src/views/placesTable.js from every part of both directions
//
// With 'open' it measures the table's own places under open sky again, and prints the ones that fail now.
// With 'stops' it measures the platforms alone. Where two files have the same stop, the later one counts.
//
// A part of 15 km takes about 5 minutes. Run it again after a station, a wall or a bridge has changed.
import { readFileSync, writeFileSync } from 'node:fs';

const SPOT_EVERY_M = 300; // at full speed, 36 m/s, the view beside the track changes every 8 s
const SEES_M = 160; // a spot that sees the train come from this far off is good enough; before that, the farthest wins
const OPEN_UP_M = 2.7; // the places under open sky stand at least this high over the rail (SPOTS)
const LEAFY = 0.2; // a place with more of the picture's upper half than this behind trees close by gives way to another at the same spot
const LEAFY_MOST = 0.3; // and with more than this everywhere, the spot is passed over for the next one
const BANKED = 0.1; // a place with more of the picture's upper half than this behind ground or a wall that near is never taken
const HIDDEN = 0.5; // less of the train in sight than this is hidden
const HIDDEN_M = 50; // for less of the way through a stop than this, the usual angle stays
const STANDING_M = -28; // the usual angle's camera, from the front of the train at its mark
const USUAL_ANGLE = '-18, 3.2, 2.75'; // ON_PLATFORM in src/views/places.js; taken first wherever it is clear
// Picked by eye where the measure's own choice has a poor picture. SFO, turned round: 12 m past the train a white stair fills the left 40%.
const PICKED_LEAVING = { 'San Francisco International Airport': '2.3, 2.75, 20' };
// Daly City, northbound: at the usual place a departure board hangs 1 m in front of the camera.
const PICKED_ANGLE = { north: { 'Daly City': [-24, 3.4, 2.75] }, south: { 'Daly City': [-34, 2.3, 2.55] } }; // southbound clear of the tower beside the track
// 24th St, northbound: 8 m past the mark the end room's wall stands 0.8 m from the camera, as the legacy train stops a metre farther on.
// Colma, northbound: with 3 and 4 cars something on the platform hides the train from 12 m past the mark, and from 10 m for the legacy train, which stops 1.5 m farther on.
const PICKED_SPOT = { north: { '24th Street / Mission': '3.2, 2.75, 7', Colma: '3.2, 2.75, 8' } };
// A 10-car train stops with its front at the platform's end, where these stops have a room or a wall that filled up to all of
// the picture. Metres toward the platform, up, and short of its end: clear places that see the whole train come in.
const PICKED_FULL = {
  north: { 'San Bruno': '3.8, 2.75, 18', 'South San Francisco': '3.8, 2.75, 10', '24th Street / Mission': '3.2, 2.75, 14', 'Civic Center / UN Plaza': '3.8, 2.75, 18', 'Powell Street': '3.2, 2.75, 6', 'Embarcadero': '3.8, 2.75, 14' },
  south: { '19th Street Oakland': '2.8, 2.75, 10', '12th Street / Oakland City Center': '2.8, 2.75, 10', 'Embarcadero': '3.8, 2.75, 22', 'Powell Street': '3.8, 2.75, 14', 'Civic Center / UN Plaza': '3.8, 2.75, 46', 'South San Francisco': '3.8, 2.75, 6', 'San Bruno': '3.8, 2.75, 22' },
};
// Before Balboa Park, southbound: on the other side of the track a retaining wall hides the train and fills a third of the picture.
// After El Cerrito del Norte, southbound: there a house's roof fills the left third.
const PICKED_BESIDE = { south: { '-205': '2.05, 3', 37285: '2.05, 3' } };
const CLEAR_M = 0.4; // between the camera sliding along a platform and the columns and lift shafts on it

// --- In the page ------------------------------------------------------------------------------------

/** Puts what the measuring needs on window.places. */
async function prepare() {
  const THREE = await import((await (await fetch('/src/cameras.js')).text()).match(/from "([^"]*deps\/three\.js[^"]*)"/)[1]); // the copy the game uses
  const [{ createTrackPoints }, { sectionsAlong, loadChained }, { openStretches }, { LINES }, { AUDIO, TRAIN }, { createSpaces, WALKWAY }] = await Promise.all(
    ['views/trackPoints', 'track', 'environment', 'ui/routes', 'config', 'outsideView'].map((file) => import(`/src/${file}.js`)));
  const { cameras, models, run, scene, track } = window.bartsim;
  window.heldS = run.train.s;
  Object.defineProperty(run.train, 's', { get: () => window.heldS, set() {} });
  Object.defineProperty(run.train, 'v', { get: () => 0, set() {} });

  const SKY_M = 40; // nothing this far over a camera beside the track: it stands under open sky
  const BANK_M = 4; // ground or a wall this near the lens is a cutting's side, an embankment or a retaining wall the camera stands against
  const json = async (url) => (await fetch(url)).json();
  const way = new URLSearchParams(location.search).get('direction');
  const data = await loadChained(LINES.find((line) => line.id === 'red').directions[way === 'north' ? 0 : 1].centerlineUrl, json);
  const sections = sectionsAlong(await json(AUDIO.sectionsUrl), data);
  const spaces = createSpaces(sections, openStretches(sections, data), track.stations);

  const points = createTrackPoints(track);
  const world = (s, place) => points.at(s, place, new THREE.Vector3());
  const caster = new THREE.Raycaster();
  caster.firstHitOnly = true;
  let solid = [];
  /** The first thing on the way from one point to another. */
  const firstHit = (from, to, among = solid) => {
    const way = to.clone().sub(from);
    caster.far = way.length() - 0.1;
    caster.set(from, way.normalize());
    return caster.intersectObjects(among, true)[0];
  };
  /** Metres to it, or Infinity. */
  const blockedAt = (from, to) => firstHit(from, to)?.distance ?? Infinity;
  const clear = (from, to) => blockedAt(from, to) === Infinity;
  /** Nothing stands within half a metre, and in the open air the ground is below. */
  const roomAt = (eye, s) => {
    for (let i = 0; i < 12; i++) if (!clear(eye, eye.clone().add({ x: 0.6 * Math.cos((i * Math.PI) / 6), y: 0, z: 0.6 * Math.sin((i * Math.PI) / 6) }))) return false;
    if (spaces.openness(s) === 0) return true;
    caster.far = 60;
    caster.set(eye.clone().add({ x: 0, y: 60, z: 0 }), new THREE.Vector3(0, -1, 0));
    return !caster.intersectObjects(models.ground(), true).length;
  };
  /** The share of the train's front three cars that a camera at eye sees, with the front at s. */
  const seen = (eye, s) => {
    const [l, h] = points.off(eye, s - 11);
    const marks = [];
    for (const a of [-1, -4, -7, -10, -13, -16, -19, -24, -30, -36]) {
      if (Math.abs(l) > 1.75) for (const up of [1.6, 2.6]) marks.push([a, Math.sign(l) * 1.75, up]);
      if (h > 3.5) marks.push([a, 0, 3.6]);
    }
    return marks.filter((mark) => clear(eye, world(s, mark))).length / Math.max(marks.length, 1);
  };
  /** The share of the picture's upper half taken up by things nearer than nearM: all of them, only the trees, or among those given. */
  const crowded = (eye, target, nearM = 3, onlyTrees = false, among = solid) => {
    const eyes = new THREE.PerspectiveCamera(70, 1.6);
    eyes.position.copy(eye);
    eyes.lookAt(target);
    eyes.updateMatrixWorld();
    let near = 0;
    for (let i = 0; i < 12; i++) for (let k = 0; k < 5; k++) {
      const hit = firstHit(eye, new THREE.Vector3((i + 0.5) / 6 - 1, k / 5, 0.99).unproject(eyes).sub(eye).setLength(nearM).add(eye), among);
      if (hit && (!onlyTrees || hit.object.userData.dealt)) near += 1; // treeLevels.js deals the trees out
    }
    return near / 60;
  };
  /** How far off the coming train is first seen from eye, beside the track at s, and then all the way. */
  const seesFor = (eye, s) => {
    let far = 0;
    for (let d = 10; d <= 240 && [1.6, 2.8].every((h) => clear(eye, world(s - d, [0, 0, h]))); d += 10) far = d;
    return far;
  };

  const PLATFORM_SPOTS = [12, 16, 8, 20, 5].flatMap((past) => [3.2, 2.7, 3.8, 2.3].map((l) => [l, 2.75, past]));
  const NEAR_ANGLE_M = 1.5; // a wall or a pane this near the camera on its way along the platform fills the picture's side
  const CLEAR_IN_M = 0.4; // CLEAR_M, which this function cannot see in the page
  const BANKED_IN = 0.1; // BANKED, likewise
  const IN_MOST_M = 2.1; // the nearest the track the camera rides along a platform, 0.5 m off the side of a 3.2 m car
  const ANGLES = [[-18, 3.2, 2.75], [-24, 3.4, 2.75], [-30, 4.5, 2.75], [-34, 3.2, 2.75], [-27, 5.5, 2.75], [5, 3.2, 2.75]];
  // Beside the track: outside it first, then between the two tracks, clear of the trains on both (outsideView.js WALKWAY).
  // In a bore farther out than WALKWAY: at 1.75 m a car's side was 15 cm off, and in a curve in the picture.
  const SPOTS = { open: [[-4.2, 3], [-3.2, 2.7], WALKWAY.open, [-6, 4.5], [-8, 6]], box: [WALKWAY.box, [1.95, 2.2]], bore: [[2.1, 2.2], [2.2, 2.4], [-2.1, 2.2], [-2.2, 2.4]], station: [] };

  // A spot under a bore's roof this near open air stands in the open past the mouth instead, INTO_OPEN_M in: the Outside
  // view cuts a short roof away, and a camera inside then shows the bore wall a metre off (Balboa Park, south m -3).
  const MOUTH_M = 100;
  const INTO_OPEN_M = 15;
  const pastMouth = (s, near) => {
    const [l, h] = WALKWAY.bore;
    if (spaces.kindAt(s) !== 'bore' || !firstHit(world(s, [0, l, h]), world(s, [0, l, h + SKY_M]), near)) return s;
    const mouths = spaces.sky.flatMap(([a, b]) => (b - a > 2 * INTO_OPEN_M ? [a + INTO_OPEN_M, b - INTO_OPEN_M] : []));
    const best = mouths.reduce((p, q) => (Math.abs(q - s) < Math.abs(p - s) ? q : p), Infinity);
    return Math.abs(best - s) <= MOUTH_M && spaces.kindAt(best) === 'open' ? best : s;
  };

  /** The landmarks near the train: they are drawn apart from the models, and one stood round a camera before Richmond. */
  const landmarks = () => {
    const found = [];
    scene.traverseVisible((o) => { if (o.name.startsWith('lm_') && !o.parent.name.startsWith('lm_')) found.push(o); });
    return found;
  };

  window.places = {
    look() {
      solid = [...models.obstacles(), ...landmarks()];
      // From inside a box its walls are seen from behind, and a ray passes through those: both sides count here.
      for (const root of solid) root.traverse((o) => { for (const material of [o.material ?? []].flat()) material.side = THREE.DoubleSide; });
    },
    spot(at) {
      const near = [...models.ground(), ...models.obstacles(true), ...landmarks()];
      const s = pastMouth(at, near);
      const kind = spaces.kindAt(s);
      // Under open sky: an open stretch, or a trough between walls that the spaces count as a bore or a box.
      const sky = (l, h) => kind === 'open' || !firstHit(world(s, [0, l, h]), world(s, [0, l, h + SKY_M]), near);
      return { m: track.modelS(s), s, kind, tries: SPOTS[kind].map(([l, h]) => { const eye = world(s, [0, l, h]); return { l, h, far: roomAt(eye, s) ? seesFor(eye, s) : -1, leaves: kind === 'open' ? crowded(eye, world(s, [-60, 0, 1.8]), 25, true) : 0,
        banked: sky(l, h) ? crowded(eye, world(s, [-60, 0, 1.8]), BANK_M, false, near) : 0 }; }) };
    },
    stop(station) {
      const mark = track.stopPoint(station);
      const left = station.platform_side === 'right' ? -1 : 1;
      const open = spaces.open.some(([a, b]) => a < mark && b > mark - TRAIN.lengthM); // as views/outside.js has it
      const usual = [];
      if (open) for (let m = station.s_platform_start - 80 - mark; m <= 110; m += 10) {
        const s = mark + m + 28; // the front, with the camera at mark + m
        if (!spaces.open.some(([a, b]) => s - 11 >= a && s - 11 <= b)) continue; // the car it watches is under a roof: the camera waits at the mouth
        usual.push([m, seen(world(s, [-28, 8, 8]), s)]);
      }
      const standing = (front, toward) => PLATFORM_SPOTS.map(([l, h, past]) => { const eye = world(front, [past, l * toward, h]); return { spot: [l, h, past], far: seesFor(eye, front + past), near: crowded(eye, world(front, [-20, 0, 1.8])), room: roomAt(eye, front) }; });
      // How near the track the first thing on the platform stands, all the way the camera slides in. It comes down
      // from the cars' roofs over the platform's first 40 m (EASE_M in places.js), clear of the end wall.
      let tight = 9;
      for (let s = station.s_platform_start + 20; s < mark - 18; s += 0.5) for (const h of [2.45, 2.75, 3.05]) {
        const from = world(s, [0, 1.8 * left, h]);
        tight = Math.min(tight, 1.8 + (firstHit(from, world(s, [0, 8 * left, h]))?.distance ?? 9));
      }
      // On its way the camera comes down over the platform's first 40 m and rides along it to the stop, looking at the end
      // car 13 m ahead of it: the most of the picture's upper half that is nearer than NEAR_ANGLE_M anywhere on that way.
      const alongTheWay = ([a, l, h]) => {
        let most = 0;
        for (let s = station.s_platform_start + 20; s <= mark + a; s += 2) most = Math.max(most, crowded(world(s, [0, l * left, h]), world(s + 13, [0, 0, 2.2]), NEAR_ANGLE_M));
        return most;
      };
      // Nearer the track, down to IN_MOST_M (0.5 m off a car's side), where the platform's edge is clear of walls and panes.
      const inward = ([a, l, h]) => {
        if (!open) return { way: 0 };
        let way = Infinity;
        for (let at = Math.min(l, Math.floor((tight - CLEAR_IN_M) * 10) / 10); at >= IN_MOST_M - 1e-6; at = Math.round((at - 0.2) * 10) / 10) {
          way = alongTheWay([a, at, h]);
          if (way <= BANKED_IN) return { way, inL: at };
        }
        return { way };
      };
      const angles = ANGLES.map(([a, l, h]) => { const eye = world(mark, [a, l * left, h]); return { angle: [a, l, h], seen: seen(eye, mark), near: crowded(eye, world(mark, [-11, 0, 2.2])), room: roomAt(eye, mark), ...inward([a, l, h]) }; });
      // A train that turns round leaves from the platform's other end, with its other side to it.
      const leaving = station.reverse ? standing(track.departurePoint(station), -left) : undefined;
      return { name: station.name, mark, open, usual, angles, tight, spots: standing(mark, left), leaving };
    },
  };
}

async function measure([direction, from, to, out, only]) {
  if (!process.env.SIM_URL) throw new Error('set SIM_URL to your own dev server, for example SIM_URL=http://localhost:5179/');
  const { chromium } = await import('playwright');
  const browser = await chromium.launch({ channel: 'chromium', args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--mute-audio'] });
  try {
    const page = await browser.newPage({ viewport: { width: 640, height: 400 } });
    page.on('pageerror', (e) => console.log('page error', e.message));
    // No reload socket: another edit must not restart the page during a five minute measure (review2 R2-18)
    await page.routeWebSocket(/./, () => {});
    await page.goto(`${process.env.SIM_URL}?line=red&direction=${direction}&s=${from}&mode=manual&people=0&time=15:00&arrays=1`);
    await page.waitForFunction(() => window.bartsim && document.getElementById('loading').hidden, null, { timeout: 180000 });
    await page.evaluate(prepare);
    const marks = await page.evaluate(([a, b]) => window.bartsim.track.stations.map((st) => window.bartsim.track.stopPoint(st)).filter((s) => s >= a && s < b), [+from, +to]);
    const found = { direction, spots: [], stops: [] };
    const steps = [];
    const inTable = only === 'open' ? (await import('../src/views/placesTable.js')).PLACES[direction].spots.filter(([, , h]) => h >= OPEN_UP_M) : [];
    for (const place of inTable) {
      const s = await page.evaluate((m) => { // where along this way the table's arclength is
        const { track } = window.bartsim;
        let [a, b] = [track.start, track.length];
        const up = track.modelS(b) > track.modelS(a);
        for (let i = 0; i < 40; i++) { const mid = (a + b) / 2; if (track.modelS(mid) < m === up) a = mid; else b = mid; }
        return Math.abs(track.modelS(a) - m) < 1 ? a : null;
      }, place[0]);
      if (s !== null && s >= +from && s < +to) steps.push({ s, place });
    }
    const [first, last] = await page.evaluate(() => [window.bartsim.track.start, window.bartsim.track.length - 100]);
    if (!only) for (let s = Math.max(+from, Math.ceil(first)); s < Math.min(+to, last); s += SPOT_EVERY_M) steps.push({ s });
    if (only !== 'open') for (const s of marks) steps.push({ s, stop: true });
    steps.sort((p, q) => p.s - q.s);
    for (const { s, stop, place } of steps) {
      await page.evaluate((x) => { window.heldS = x; }, s + (stop ? 0 : 60));
      await page.waitForTimeout(700);
      const ask = () => page.evaluate(([x, stop]) => {
        const { places, bartsim: { track } } = window;
        places.look();
        if (stop) return places.stop(track.stations.find((st) => track.stopPoint(st) === x));
        return places.spot(x);
      }, [s, stop]);
      await page.evaluate(() => window.bartsim.landmarks.settled());
      await ask(); // the first rays start the models' search trees (fastRays.js); a model is passed through until it has one
      await page.waitForTimeout(700);
      const measured = await ask();
      (stop ? found.stops : found.spots).push(measured);
      const now = place && measured.tries.find((x) => x.l === place[1] && x.h === place[2]);
      if (place && !(now?.far >= 60 && !(now.banked > BANKED) && now.leaves <= LEAFY_MOST)) console.log(`fails: [${place.join(', ')}] ${JSON.stringify(now)}, instead ${spotRow(measured, direction)}`);
      writeFileSync(out, JSON.stringify(found));
    }
    console.log(`${direction} ${from} to ${to}: ${found.spots.length} spots, ${found.stops.length} stops. All of it was measured.`);
  } finally {
    await browser.close();
  }
}

// --- The table --------------------------------------------------------------------------------------

const quote = (text) => `'${text.replaceAll("'", "\\'")}'`;

/** The best of the spots measured on a platform, as the table has it: the usual 12 m past the mark goes without saying. */
function platformSpot(spots) {
  const standing = spots.filter((x) => x.room);
  const best = standing.find((x) => x.far >= SEES_M && x.near <= 0.1) ?? standing.sort((p, q) => q.far / SEES_M - q.near - p.far / SEES_M + p.near)[0];
  return best && (best.spot[2] === 12 ? best.spot.slice(0, 2) : best.spot).join(', ');
}

/** The stop's row, or null where the usual angles do. */
function stopRow({ name, mark, open, usual, angles, tight = 9, spots, leaving }, direction) {
  const row = [];
  const under = usual.filter(([, share]) => share < HIDDEN).map(([m]) => m);
  if (under.length * 10 >= HIDDEN_M) {
    // Down before the canopy, and up again only as the train leaves: once each way a stop.
    row.push(`hidden: [${Math.round(Math.min(...under)) - 10}, ${Math.round(Math.max(...under, STANDING_M)) + 10}]`);
  }
  if (row.length) { // underground Outside has a place of its own (places.js STANDS)
    const isUsual = (x) => x.angle.join(', ') === USUAL_ANGLE;
    const good = angles.filter((x) => x.room).sort((p, q) => isUsual(q) - isUsual(p));
    const way = (x) => x.way ?? 0; // older entries have no walk
    const best = good.find((x) => x.seen >= 0.8 && x.near <= 0.1 && way(x) <= BANKED) ?? good.sort((p, q) => q.seen - q.near - way(q) - p.seen + p.near + way(p))[0];
    if (best) {
      const [a, l, h] = PICKED_ANGLE[direction]?.[name] ?? best.angle;
      const angle = [a, Math.min(l, Math.floor((tight - CLEAR_M) * 10) / 10, best.inL ?? Infinity), h].join(', ');
      if (angle !== USUAL_ANGLE) row.push(`angle: [${angle}]`);
    }
  }
  const spot = PICKED_SPOT[direction]?.[name] ?? platformSpot(spots);
  if (spot && spot !== '3.2, 2.75') row.push(`spot: [${spot}]`);
  if (!spot) console.log(`${name}: nowhere to stand on the platform`);
  const full = PICKED_FULL[direction]?.[name];
  if (full) row.push(`full: [${full}]`);
  const other = leaving && (PICKED_LEAVING[name] ?? platformSpot(leaving));
  if (other && other !== spot) row.push(`leaving: [${other}]`);
  return row.length ? `      ${quote(name)}: { ${row.join(', ')} }, // the mark is at s ${Math.round(mark)}` : null;
}

function spotRow({ m, tries }, direction) {
  const picked = PICKED_BESIDE[direction]?.[Math.round(m)];
  if (picked) return `[${Math.round(m)}, ${picked}]`;
  const seeing = tries.filter((x) => x.far >= 60 && !(x.banked > BANKED));
  const free = seeing.filter((x) => x.leaves <= LEAFY);
  const best = free.find((x) => x.far >= SEES_M) ?? free.toSorted((p, q) => q.far - p.far)[0] ?? seeing.filter((x) => x.leaves <= LEAFY_MOST).toSorted((p, q) => p.leaves - q.leaves)[0];
  return best ? `[${Math.round(m)}, ${best.l}, ${best.h}]` : null;
}

function write(files) {
  const parts = files.map((file) => JSON.parse(readFileSync(file)));
  const of = (direction, key) => {
    const all = parts.filter((p) => p.direction === direction).flatMap((p) => p[key]);
    return key === 'stops' ? [...new Map(all.map((stop) => [stop.name, stop])).values()].sort((p, q) => p.mark - q.mark) : all;
  };
  const lines = (direction) => {
    const spots = of(direction, 'spots').map((spot) => spotRow(spot, direction)).filter(Boolean);
    const rows = [];
    for (let i = 0; i < spots.length; i += 8) rows.push(`      ${spots.slice(i, i + 8).join(', ')},`);
    return [`  ${direction}: {`, '    stops: {', ...of(direction, 'stops').map((stop) => stopRow(stop, direction)).filter(Boolean), '    },', '    spots: [', ...rows, '    ],', '  },'];
  };
  writeFileSync(new URL('../src/views/placesTable.js', import.meta.url), [
    '// Written by scripts/camera-places.mjs from the models. Change the script, not this file.',
    '// stops: where Outside\'s usual angle cannot see the train (hidden: from and to, of the track beside the camera, from the',
    '// stopping point), and the angle (metres ahead, toward the platform, up) and the spot on the platform (metres toward it, up,',
    '// past the mark) where the usual ones in places.js do not do. leaving: the spot for a train that turned round there.',
    '// full: the spot for a train that fills the platform (metres toward it, up, short of its end), where the usual one has a wall in the picture.',
    '// spots: where to stand beside the track, [forward arclength, metres left, metres over the rail].',
    'export const PLACES = {', ...lines('north'), ...lines('south'), '};', ''].join('\n'));
  console.log(`${of('north', 'stops').length} stops northbound and ${of('south', 'stops').length} southbound`);
}

const [job, ...rest] = process.argv.slice(2);
if (job === 'measure') await measure(rest);
else if (job === 'write') write(rest);
else throw new Error('measure or write');

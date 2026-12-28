// Films the reel behind the main menu from the shot list in reel-shots.mjs, and encodes it.
//   node scripts/reel.mjs film [shot ...] [--fps=30] [--ratio=2]
//   node scripts/reel.mjs check [shot ...]   the same drive and the same check, two frames a second, no film
//   node scripts/reel.mjs encode <name> [shot ...] [--h264=1] [--av1=1]     into ../assets/ui/<name>_av1.mp4 and _h264.mp4 (or REEL_OUT), or the one named
//
// film turns the page's clock by hand (reel-page.js): each frame is one step of 1/fps second, drawn
// when the Mac gets to it, so the reel is smooth however busy the Mac is. It takes the picture
// straight from the canvas, which holds the cab or the train and none of the HUD. --ratio=2 draws
// twice the size and scales down, for smoother edges. Each shot goes to ../data/reel/<shot>.mkv, or to the folder
// REEL_DIR names (H.264 at CRF 10, near lossless) with three stills beside it to look at.
// Nothing may appear during a shot: it starts once everything has come, the scenery then stays as it is, and a
// shot in which anything still turns up is not kept.
// encode joins the shots with plain cuts, AV1 and H.264, no sound, in two passes to MAX_MB in all.
// Film a few shots at a time, and run each encode on its own.
import { spawn, spawnSync } from 'node:child_process';
import { once } from 'node:events';
import { existsSync, mkdirSync, renameSync, rmSync, statSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { chromium } from 'playwright';
import { pathToFileURL } from 'node:url';
import { seeFurther } from './reel-further.mjs';
import { allCome, handClock, holdScenery, meetATrain, sameAgain, seeFar, takeCamera, watchArrivals } from './reel-page.js';
import { eased, pose, SHOTS as FILM_SHOTS } from './reel-shots.mjs';
import { SETTINGS } from '../src/ui/settings.js';
import { simAddress } from './sim-address.mjs';

// REEL_SHOTS names another file of shots, laid out as reel-shots.mjs, to try places before they join the film.
const SHOTS = process.env.REEL_SHOTS ? (await import(pathToFileURL(process.env.REEL_SHOTS).href)).SHOTS : FILM_SHOTS;

const FILMED = `${process.env.REEL_DIR ?? new URL('../../data/reel', import.meta.url).pathname}/`;
const BUILT = `${process.env.REEL_OUT ?? new URL('../../assets/ui', import.meta.url).pathname}/`; // REEL_OUT for a cut to look at first
const [WIDTH, HEIGHT] = (process.env.REEL_SIZE ?? '1920x1080').split('x').map(Number); // REEL_SIZE=720x1560 films upright, for phones
const QUALITY = SETTINGS.renderQuality.options.includes('best') ? 'best' : 'high'; // the game's finest graphics
const RUN_UP_STEP_MS = 250; // the steps of the drive up to a shot, which is not filmed
const LONGEST_RUN_UP_S = 240;
const LOAD_LIMIT_MS = 240_000; // the slow cores, and more scenery than in play
const REACH = 1.5; // how much further than in play the scenery is shown, unless the shot says
const SAME_SHARE = 0.0002; // of the pixels may differ between two pictures of one moment: about 100 of them
// A browser fetches one of them; about 73 s of film. Chosen by VMAF against the near-lossless shots,
// mean and worst second: AV1 10 MB 92.0 / 86.4, 20 MB at preset 3 96.1 / 91.7,
// 30 MB 96.5 / 92.2 at preset 6, so past 20 MB each 5 MB buys under a point. H.264 needs 30 MB for 94.0 / 88.6.
const MAX_MB = { av1: 20, h264: 30 };

const args = process.argv.slice(3);
const option = (name, fallback) => Number(args.find((a) => a.startsWith(`--${name}=`))?.split('=')[1] ?? fallback);
const names = args.filter((a) => !a.startsWith('--'));

function shotsNamed(wanted) {
  const unknown = wanted.filter((name) => !SHOTS.some((shot) => shot.name === name));
  if (unknown.length) throw new Error(`No shot called ${unknown.join(', ')}; there are ${SHOTS.map((shot) => shot.name).join(', ')}`);
  return wanted.length ? SHOTS.filter((shot) => wanted.includes(shot.name)) : SHOTS;
}

/** Open the sim with the train waiting back down the line from the shot, its clock held. */
export async function openAt(browser, shot, ratio) {
  const page = await (await browser.newContext({ viewport: { width: WIDTH, height: HEIGHT }, deviceScaleFactor: ratio })).newPage();
  await page.routeWebSocket('**', () => {}); // no Vite reloads mid-run
  page.on('pageerror', (error) => console.log(`${shot.name}: ${error.message}`));
  page.on('console', (m) => m.type() === 'error' && console.log(`${shot.name}: ${m.text().slice(0, 200)}`));
  await page.addInitScript((renderQuality) => localStorage.setItem('bartsim.settings', JSON.stringify({ renderQuality, frameRate: 'screen', muted: true, seenIntro: true })), QUALITY);
  await page.addInitScript(handClock);
  await seeFurther(page, Boolean(shot.camera?.onMap), (error) => {
    console.error(error.message);
    process.exit(1); // a film with things appearing in it is worth nothing
  });
  const from = shot.s - (shot.runUpM ?? (shot.doorsFor === undefined ? 300 : 0));
  const train = shot.train ? `&train=${shot.train}` : ''; // 'legacy' films the old train (main.js), the current one when left out
  const weather = shot.weather ? `&weather=${shot.weather}` : ''; // as in ?weather=, such as 'storm'; clear when left out
  await page.goto(`${await simAddress()}?line=red&direction=north&s=${from}&mode=auto&time=${shot.time}${train}${weather}`);
  await page.waitForFunction(() => window.bartsim && !document.querySelector('.screen:not([hidden])') && getComputedStyle(document.getElementById('curtain')).opacity === '0', null, { timeout: LOAD_LIMIT_MS });
  await page.evaluate(() => window.reel.holdClock());
  await page.evaluate(seeFar, shot.reach ?? REACH);
  return page;
}

/** Wait, with time standing still, for everything the page has asked for. */
export async function everythingComes(page) {
  const { missing } = await page.evaluate(allCome, LOAD_LIMIT_MS);
  if (missing.length) throw new Error(`these did not come: ${missing.join(', ')}`);
}

/**
 * Let the train drive itself to the shot. The models come first: people are put on a platform 350 m before it, each
 * only where its floor has come, and this drive takes seconds instead of a minute.
 */
export async function driveUp(page, shot) {
  await everythingComes(page);
  const reached = await page.evaluate(async ({ target, doorsFor, stepMs, limitS }) => {
    const { run } = window.bartsim;
    const breathe = () => new Promise((done) => setTimeout(done)); // let downloads and workers in
    let opened = null;
    for (let t = 0; t < limitS;) {
      if (doorsFor === undefined ? run.train.s >= target : run.clock - (opened ?? Infinity) >= doorsFor) return { s: run.train.s, v: run.train.v, clock: run.clock };
      // Near the moment, steps as short as a filmed frame, so the shot starts where it says.
      const fine = opened !== null || (doorsFor === undefined && target - run.train.s < 20);
      const ms = fine ? 1000 / 30 : stepMs;
      window.reel.step(ms);
      t += ms / 1000; // the game's time, so a long wait at the doors (doorsFor 26) is not cut short by counting fine steps as long ones
      if (run.doors === 'opening') opened ??= run.clock;
      await breathe();
    }
    return null;
  }, { target: shot.s, doorsFor: shot.doorsFor, stepMs: RUN_UP_STEP_MS, limitS: LONGEST_RUN_UP_S });
  if (!reached) throw new Error(`${shot.name}: the train did not get to the shot in ${LONGEST_RUN_UP_S} s`);
  if (shot.meets !== undefined && !(await page.evaluate(meetATrain, shot.meets))) throw new Error('no train comes the other way');
  await everythingComes(page);
  return reached;
}

// No rider on a platform comes nearer the lens than this in a station shot: a face that fills half the frame is the
// first thing a visitor would see.
const RIDER_CLEAR_M = 2.5;

/** The nearest rider in the picture: how far from the lens (m, in metres, to the nearest point of the body, taken as a post
 * RIDER_TALL_M high from the feet) and who it is. A rider behind the camera or outside the frame does not count. */
function nearestRider() {
  const { cameras, people, scene } = window.bartsim;
  const camera = cameras.camera;
  const RIDER_TALL_M = 1.8, FRAME_MARGIN = 1.02; // what the frame shows: a rider walking in counts from the frame it shows in
  const lens = camera.getWorldPosition(camera.position.clone());
  let best = { m: Infinity, who: '' };
  for (const { id, station, state, s, l, u } of people?.where() ?? []) {
    const body = scene.getObjectById(id);
    if (!body) continue;
    const feet = body.getWorldPosition(lens.clone());
    const near = feet.clone().setY(Math.min(Math.max(lens.y, feet.y), feet.y + RIDER_TALL_M));
    const seen = [0, 0.5, 1].some((k) => {
      const point = feet.clone().setY(feet.y + k * RIDER_TALL_M);
      if (point.clone().applyMatrix4(camera.matrixWorldInverse).z >= 0) return false; // behind the lens
      const at = point.project(camera);
      return Math.abs(at.x) < FRAME_MARGIN && Math.abs(at.y) < FRAME_MARGIN;
    });
    const m = near.distanceTo(lens);
    if (seen && m < best.m) best = { m, who: `${station}, ${state}, s ${s.toFixed(1)} l ${l.toFixed(1)} u ${u.toFixed(1)}` };
  }
  return best;
}

/** The train at this moment: where, how fast, its handle and doors, the next station, the camera on show (run.js, operation.js). */
export function trainNow() {
  const { run, track, cameras } = window.bartsim;
  const { train } = run;
  return {
    s: +train.s.toFixed(2), mph: +(train.v * 2.23694).toFixed(2), handle: train.handle, effort: +(train.effort ?? 0).toFixed(3),
    mode: run.mode, phase: run.phase, doors: run.doors, station: track.stations[run.target]?.name ?? null, camera: cameras.current,
  };
}

/** One frame: a step of the clock, then the canvas as a JPEG, read before the browser clears it. Given a list of views it
 * draws one for each, subMs apart and the last at the frame's time, and keeps their mean: an open shutter. With keep false
 * the clock steps just the same and nothing is read: a frame before the part of a take being filmed. */
export const canvasFrame = (page, stepMs, view, subMs = 0, keep = true) =>
  page.evaluate(async ([ms, sub, wanted, keep]) => {
    const views = Array.isArray(wanted) ? wanted : [wanted];
    const canvas = document.getElementById('view');
    let picture = canvas;
    views.forEach((pose, k) => {
      window.reel.pose = pose;
      window.reel.step(k ? sub : ms - sub * (views.length - 1));
      window.reel.step(0); // the sun's two shadow maps take turns, so the second drawing has both of this moment
      if (views.length === 1 || !keep) return;
      if (!k) picture = Object.assign(document.createElement('canvas'), { width: canvas.width, height: canvas.height });
      const pen = picture.getContext('2d');
      pen.globalAlpha = 1 / (k + 1); // the mean of the drawings so far
      pen.drawImage(canvas, 0, 0);
    });
    if (!keep) return null;
    const blob = await new Promise((done) => picture.toBlob(done, 'image/jpeg', 0.97));
    const url = await new Promise((done) => Object.assign(new FileReader(), { onload: (event) => done(event.target.result) }).readAsDataURL(blob));
    return url.slice(url.indexOf(',') + 1);
  }, [stepMs, subMs, view, keep]).then((text) => text && Buffer.from(text, 'base64'));

/** One frame of the system map, which the mouse drags along a little; [x, y] is how far it has dragged so far. */
async function mapFrame(page, stepMs, [x, y]) {
  await page.mouse.move(WIDTH / 2 + x, HEIGHT / 2 + y);
  await page.evaluate((ms) => window.reel.step(ms), stepMs);
  return page.screenshot({ type: 'jpeg', quality: 97, scale: 'device' });
}

/** ffmpeg taking JPEGs on its input and writing the shot. */
function shotWriter(path, fps) {
  const ffmpeg = spawn('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'image2pipe', '-c:v', 'mjpeg', '-framerate', String(fps), '-i', '-',
    '-vf', `scale=${WIDTH}:${HEIGHT}:flags=lanczos:out_color_matrix=bt709:out_range=tv,format=yuv420p`, '-c:v', 'libx264', '-preset', 'medium', '-crf', '10', // near lossless: the film is scored against these
    // REEL_MAXRATE (as 40M) caps it, for takes that must stay small: the trailer's, visually lossless at 1080p
    ...(process.env.REEL_MAXRATE ? ['-maxrate', process.env.REEL_MAXRATE, '-bufsize', `${parseFloat(process.env.REEL_MAXRATE) * 2}M`] : []),
    '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', path], { stdio: ['pipe', 'inherit', 'inherit'] });
  return {
    write: (jpeg) => ffmpeg.stdin.write(jpeg) || once(ffmpeg.stdin, 'drain'),
    async end() {
      ffmpeg.stdin.end();
      const [code] = await once(ffmpeg, 'close');
      if (code) throw new Error(`ffmpeg stopped with ${code} writing ${path}`);
    },
  };
}

/** Stop if two pictures of one moment differ: something is still loading, fading or flickering. */
async function mustStandStill(page, when) {
  const { share, where } = await page.evaluate(sameAgain);
  if (share > SAME_SHARE) throw new Error(`the ${when} frame is not still: ${(share * 100).toFixed(2)} % of it changed in 2 s, ${where}`);
}

async function filmShot(browser, shot, { fps, ratio, keep }) {
  const started = Date.now();
  const page = await openAt(browser, shot, ratio);
  const inCab = shot.camera === 'cab';
  if (!shot.screen) await page.evaluate(takeCamera, !inCab);
  const reached = await driveUp(page, shot);
  await page.evaluate((s) => (window.reel.origin = s), shot.from ?? (shot.doorsFor === undefined ? shot.s : reached.s));
  if (shot.screen === 'map') {
    await page.addStyleTag({ content: '.network-map-bar, .network-map-hint { display: none !important }' }); // the map and its credit only
    await page.keyboard.press('KeyN');
    for (let i = 0; i < 40; i++) await mapFrame(page, 50, [0, 0]); // it opens and its streets come in
    await page.mouse.down();
  }
  let sentAhead = 0; // pictures sent to the graphics card before the first frame
  const viewAt = (t) => (shot.screen || inCab ? null : { ...pose(shot.camera, t), rides: Boolean(shot.camera.rides), onMap: Boolean(shot.camera.onMap) });
  // A shot with shutter: n blends n drawings over the first half of each frame's time, as a film camera's shutter stays open
  // for half of it: what passes the lens a metre a frame (the viaduct's rail posts, the posters past the cab) smears as in
  // real footage instead of strobing.
  const subs = shot.shutter ?? 1;
  const subMs = 1000 / fps / 2 / subs;
  if (!shot.screen) {
    await page.evaluate((view) => (window.reel.pose = view), viewAt(0));
    await everythingComes(page); // what this camera sees, and not the one of the drive
    sentAhead = await page.evaluate(holdScenery);
    await mustStandStill(page, 'first');
    await page.evaluate(watchArrivals);
  }
  const asked = []; // files fetched during the shot
  page.on('request', (request) => /\.(glb|gz|bin|ktx2|webp|avif|png|jpe?g|hdr)(\?|$)/.test(request.url()) && asked.push(request.url().split('/').pop()));
  const turnedUp = [];
  let nearest = { m: Infinity, s: 0, who: '' };
  const frames = Math.round(shot.seconds * fps);
  // part: [from, to] seconds, the stretch of a long take this run films; the frames before it are stepped alike, so the parts
  // of one take join (a 60 fps take runs about a frame a second, and a run must end in 900 s)
  const [keepFrom, keepTo] = shot.screen || !shot.part ? [0, frames] : shot.part.map((s) => Math.min(frames, Math.round(s * fps)));
  const stills = [keepFrom, Math.floor((keepFrom + keepTo) / 2), keepTo - 1];
  const trace = []; // what the train does every 0.1 s, for the sound made to match the take
  const traceEvery = Math.max(1, Math.round(fps / 10));
  const part = `${FILMED}${shot.name}.part.mkv`;
  const film = keep ? shotWriter(part, fps) : null;
  for (let i = 0; i < keepTo; i++) {
    const kept = i >= keepFrom;
    const t = i / (frames - 1);
    const views = Array.from({ length: subs }, (_, k) => viewAt(Math.max(0, t - ((subs - 1 - k) * subMs * fps) / 1000 / (frames - 1))));
    const jpeg = shot.screen ? await mapFrame(page, 1000 / fps, shot.drift.map((pixels) => pixels * eased(t))) : await canvasFrame(page, 1000 / fps, subs > 1 ? views : viewAt(t), subMs, kept);
    if (!kept) {
      if (i % traceEvery === 0) trace.push({ t: +(i / fps).toFixed(2), ...(await page.evaluate(trainNow)) });
      continue;
    }
    if (!shot.screen) {
      for (const what of await page.evaluate(() => window.reel.look())) if (!shot.mayArrive?.test(what)) turnedUp.push(`${(i / fps).toFixed(1)} s: ${what}`);
      const { m, who } = await page.evaluate(nearestRider);
      if (m < nearest.m) nearest = { m, s: i / fps, who };
    }
    if (stills.includes(i)) writeFileSync(`${FILMED}${shot.name}_${i}.jpg`, jpeg);
    if (i % traceEvery === 0) trace.push({ t: +(i / fps).toFixed(2), ...(await page.evaluate(trainNow)) });
    await film?.write(jpeg);
  }
  await film?.end();
  writeFileSync(`${FILMED}${shot.name}.json`, JSON.stringify({ name: shot.name, fps, seconds: shot.seconds, part: shot.part ?? null, train: shot.train ?? 'fotf', direction: 'north', time: shot.time, weather: shot.weather ?? 'clear', camera: shot.camera, trace }));
  if (!shot.screen) await mustStandStill(page, 'last');
  turnedUp.push(...asked.map((file) => `fetched ${file}`));
  if (turnedUp.length) throw new Error(`${turnedUp.length} things turned up in the picture:\n  ${turnedUp.slice(0, 40).join('\n  ')}`);
  // from the cab they stand outside its glass; riderClearM is a shot's own, wider margin
  if (shot.held && !inCab && nearest.m < (shot.riderClearM ?? RIDER_CLEAR_M)) throw new Error(`a rider came ${nearest.m.toFixed(1)} m from the lens at ${nearest.s.toFixed(1)} s (${nearest.who})`);
  if (film) renameSync(part, `${FILMED}${shot.name}.mkv`);
  const people = await page.evaluate(() => window.bartsim.people?.count ?? 0);
  await page.context().close();
  console.log(`${shot.name}: ${QUALITY}, ${people} people, ${sentAhead} pictures sent ahead, ${frames} frames in ${((Date.now() - started) / 1000).toFixed(0)} s; nearest rider ${nearest.m.toFixed(1)} m at ${nearest.s.toFixed(1)} s; front at ${reached.s.toFixed(1)} m, ${(reached.v * 2.23694).toFixed(0)} mph`);
}

async function film(keep) {
  mkdirSync(FILMED, { recursive: true });
  const shots = shotsNamed(names);
  const browser = await chromium.launch({ channel: 'chromium', args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--mute-audio'] });
  try {
    for (const shot of shots) {
      await filmShot(browser, shot, { fps: option('fps', keep ? 30 : 2), ratio: option('ratio', 1), keep }).catch((error) => {
        console.error(`${shot.name} was not filmed:`, error.message); // the others still are
        process.exitCode = 1;
      });
    }
  } finally {
    await browser.close();
  }
}

/** Run ffmpeg, or stop with what it said. */
function ffmpeg(...parts) {
  const { status, stderr } = spawnSync('ffmpeg', ['-y', '-loglevel', 'error', ...parts], { encoding: 'utf8' });
  if (status) throw new Error(`ffmpeg: ${stderr}`);
}

function encode([name, ...wanted]) {
  if (!name) throw new Error('encode needs a name, such as reel or reel_test');
  const shots = shotsNamed(wanted);
  const missing = shots.filter((shot) => !existsSync(`${FILMED}${shot.name}.mkv`));
  if (missing.length) throw new Error(`Not filmed yet: ${missing.map((shot) => shot.name).join(', ')}`);
  const list = `${FILMED}${name}_${process.pid}.txt`; // the two encodes may run side by side
  writeFileSync(list, shots.map((shot) => `file '${FILMED}${shot.name}.mkv'\n`).join(''));
  const seconds = shots.reduce((sum, shot) => sum + shot.seconds, 0);
  const input = ['-f', 'concat', '-safe', '0', '-i', list, '-an'];
  const kbps = (mb) => Math.floor(Math.min((mb * 0.985 * 8000) / seconds, (mb / 48) * 8000 * 1.8)); // the encoders run up to 1 % over what they are asked; a short test cut does not get the whole budget
  const codecs = {
    h264: ['-c:v', 'libx264', '-preset', 'slow', '-profile:v', 'high', '-level', '4.0', '-b:v', `${kbps(MAX_MB.h264)}k`, '-pix_fmt', 'yuv420p'],
    av1: ['-c:v', 'libsvtav1', '-preset', '3', '-svtav1-params', 'tune=0:enable-variance-boost=1:lp=4', '-b:v', `${kbps(MAX_MB.av1)}k`, '-pix_fmt', 'yuv420p', '-g', '240'], // preset 3 scores 0.5 above 4 (0.8 in the worst second) for a third more time; keyframes every 120 or 300 frames changed nothing
  };
  const asked = Object.keys(codecs).filter((codec) => option(codec, 0));
  mkdirSync(BUILT, { recursive: true });
  for (const codec of asked.length ? asked : Object.keys(codecs)) {
    const settings = codecs[codec];
    const log = `${tmpdir()}/${name}_${codec}_pass`;
    const part = `${FILMED}${name}_${codec}.part.mp4`;
    ffmpeg(...input, ...settings, '-pass', '1', '-passlogfile', log, '-f', 'null', '/dev/null');
    ffmpeg(...input, ...settings, '-pass', '2', '-passlogfile', log, '-movflags', '+faststart', part);
    const out = `${BUILT}${name}_${codec}.mp4`;
    renameSync(part, out);
    for (const ending of ['-0.log', '-0.log.mbtree']) rmSync(log + ending, { force: true });
    console.log(`${out}: ${(statSync(out).size / 1e6).toFixed(2)} MB, ${seconds} s`);
  }
  rmSync(list);
}

if (import.meta.url === pathToFileURL(process.argv[1]).href) {
  const command = process.argv[2];
  if (command === 'film' || command === 'check') await film(command === 'film');
  else if (command === 'encode') encode(names);
  else throw new Error('Use: node scripts/reel.mjs film [shot ...], check [shot ...] or encode <name> [shot ...]');
}

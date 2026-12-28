// Browser check for the train: frame time in the outside view, and screenshots of the
// player's train and a southbound train standing at Montgomery St with their doors open,
// from the platform and through the windows.
//
//   npx vite --port 5181 --strictPort                 (in another terminal; or SIM_URL=... for another server)
//   node scripts/train-screens.mjs [--label before] [--frames-only]
//
// Writes data/sim_screens/train_v2/<label>_*.png and data/perf/train_<label>.json.
// Frame time: mean and 95th percentile over 3 s with no vsync, the draw calls and
// triangles of one frame, in the cab and outside views at s 1100 (open air) and at Montgomery St,
// and in the cab view in the tunnel at s 5000.
import { mkdirSync, writeFileSync } from 'node:fs';
import { chromium } from 'playwright';
import { simAddress } from './sim-address.mjs';

const BASE = await simAddress();
const args = process.argv.slice(2);
const label = args.includes('--label') ? args[args.indexOf('--label') + 1] : 'latest';
const shotsDir = new URL('../../data/sim_screens/train_v2/', import.meta.url).pathname;
const perfFile = new URL(`../../data/perf/train_${label}.json`, import.meta.url).pathname;
const SETTLE_MS = 4000;
const FRAME_SAMPLE_MS = 3000;
const MONTGOMERY = 'Montgomery Street'; // the stop for the station checks, on whichever line the page opens
mkdirSync(shotsDir, { recursive: true });

const browser = await chromium.launch({
  channel: 'chromium', // new headless mode, so WebGL runs on the real GPU
  args: ['--use-angle=metal', '--mute-audio', '--enable-gpu', '--ignore-gpu-blocklist', '--disable-gpu-vsync', '--disable-frame-rate-limit'],
});
const page = await browser.newPage({ viewport: { width: 1440, height: 810 } });
await page.routeWebSocket('**', () => {}); // no Vite reloads mid-run
page.on('pageerror', (e) => console.log(`[pageerror] ${e.message}`));
page.on('console', (m) => m.type() === 'error' && console.log(`[console] ${m.text()}`));

async function open(query, view = 'outside') {
  await page.goto(`${BASE}?${query}`);
  await page.waitForFunction(() => window.bartsim, null, { timeout: 120000 });
  await page.evaluate(() => (document.getElementById('hud').hidden = true));
  if (view === 'outside') await page.keyboard.press('KeyV');
  await page.waitForTimeout(view === 'outside' ? 2 * SETTLE_MS : SETTLE_MS); // the outside view loads more scenery
}

function measureFrames() {
  return page.evaluate(async (ms) => {
    const times = [];
    let last = await new Promise(requestAnimationFrame);
    const t0 = last;
    while (last - t0 < ms) {
      const now = await new Promise(requestAnimationFrame);
      times.push(now - last);
      last = now;
    }
    times.sort((a, b) => a - b);
    const { renderer, grade } = window.bartsim;
    renderer.info.autoReset = false;
    renderer.info.reset();
    grade.render();
    const { calls, triangles } = renderer.info.render;
    renderer.info.autoReset = true;
    const mean = times.reduce((a, b) => a + b, 0) / times.length;
    return { meanMs: +mean.toFixed(2), p95Ms: +times[Math.floor(times.length * 0.95)].toFixed(2), drawCalls: calls, triangles };
  }, FRAME_SAMPLE_MS);
}

const shot = async (name) => {
  const path = `${shotsDir}${label}_${name}.png`;
  await page.screenshot({ path });
  console.log(`screenshot ${path}`);
};

/** Hold the camera still at a point in the lead car's frame (x left, y up, z forward), looking at another. */
function aimFromCar(from, to) {
  return page.evaluate(
    ({ from, to }) => {
      const { cameras, holdCamera } = window.bartsim;
      // held through the game, so the orbit does not pull the view back and the light stays the held place's
      const m = cameras.rig.matrixWorld;
      const eye = cameras.camera.position.clone().set(...from).applyMatrix4(m);
      holdCamera(eye, eye.clone().set(...to).applyMatrix4(m));
    },
    { from, to },
  );
}

const results = {};
// The cab view, the most-seen model: open air, a tunnel, and (below) standing at Montgomery St.
for (const [name, s] of [['cab_open_s1100', 1100], ['cab_tunnel_s5000', 5000]]) {
  await open(`s=${s}`, 'cab');
  results[name] = await measureFrames();
  console.log(`cab view, s ${s}:`, JSON.stringify(results[name]));
  if (!args.includes('--frames-only')) await shot(name);
}
await open('s=1100');
results.outside_s1100 = await measureFrames();
console.log('outside view, s 1100:', JSON.stringify(results.outside_s1100));

// Montgomery St: stand on the stopping mark with the doors open (the dwell phase).
await page.goto(`${BASE}?s=9000`);
await page.waitForFunction(() => window.bartsim, null, { timeout: 120000 });
await page.evaluate((name) => {
  const { run, track } = window.bartsim;
  const i = track.stations.findIndex((st) => st.name === name);
  run.train.s = track.stopPoint(track.stations[i]);
  run.train.v = 0;
  run.target = i + 1;
  run.phase = 'dwell';
  run.phaseTime = 600;
  run.doors = 'open';
  document.getElementById('hud').hidden = true;
}, MONTGOMERY);
await page.waitForTimeout(SETTLE_MS + 2000);
results.cab_montgomery = await measureFrames();
console.log('cab view, Montgomery St:', JSON.stringify(results.cab_montgomery));
if (!args.includes('--frames-only')) await shot('cab_montgomery'); // the cab view still shows only the cab
await page.keyboard.press('KeyV');
await page.waitForTimeout(1500);
results.outside_montgomery = await measureFrames();
console.log('outside view, Montgomery St, doors open:', JSON.stringify(results.outside_montgomery));
mkdirSync(new URL('../../data/perf/', import.meta.url).pathname, { recursive: true });
writeFileSync(perfFile, `${JSON.stringify(results, null, 1)}\n`);
console.log(`wrote ${perfFile}`);

if (!args.includes('--frames-only')) {
  await shot('montgomery_orbit');
  // The platform is on the train's left (+X of the car). Second car: 21 m behind the lead car's nose.
  await aimFromCar([6.5, 2.2, -14], [0, 1.9, -34]);
  await page.waitForTimeout(600);
  await shot('platform_second_car');
  await aimFromCar([3.2, 1.9, -30.5], [-1.4, 1.9, -30.5]);
  await page.waitForTimeout(600);
  await shot('through_door_second_car');
  await aimFromCar([2.6, 2.1, -40], [-1.5, 1.7, -30]);
  await page.waitForTimeout(600);
  await shot('through_window_second_car');
  await aimFromCar([0.3, 2.0, -27.0], [0.0, 1.8, -40]);
  await page.waitForTimeout(600);
  await shot('inside_second_car');

  // A southbound train standing at the opposite platform: move the clock until one stands
  // at Montgomery St, then look across at it from the player's platform side.
  const found = await page.evaluate((name) => {
    const { otherTrains, run } = window.bartsim;
    if (!otherTrains) return null;
    const index = otherTrains.track.stations.findIndex((st) => st.name === name);
    const offset = otherTrains.clock - run.clock;
    for (let t = otherTrains.clock; t < otherTrains.clock + 3 * 3600; t += 2) {
      const standing = otherTrains.schedule.running(t).find((r) => r.standing && r.station === index && r.standLeftS > 12);
      if (standing) {
        run.clock = t - offset + 4; // a few seconds into its stand, so the doors have opened
        return { t, standLeftS: standing.standLeftS };
      }
    }
    return null;
  }, MONTGOMERY);
  console.log('southbound train standing at Montgomery St:', JSON.stringify(found));
  if (found) {
    await page.waitForTimeout(3500);
    // Stand on the southbound train's own platform (on its left) beside one of its cars and
    // look at its open doors, then back along it.
    const besideOther = (share, sideM, aheadM) =>
      page.evaluate(
        ({ share, sideM, aheadM }) => {
          const { cameras, otherTrains, holdCamera } = window.bartsim;
          const other = otherTrains.nearby.find((t) => t.standing);
          if (!other) return false;
          const camera = cameras.camera;
          const front = camera.position.clone().fromArray(other.frontPosition);
          const rear = camera.position.clone().fromArray(other.rearPosition);
          const ahead = front.clone().sub(rear).normalize(); // its direction of travel
          const left = camera.up.clone().cross(ahead).normalize();
          const at = rear.clone().lerp(front, share);
          const eye = at.clone().addScaledVector(left, sideM).addScaledVector(ahead, aheadM);
          eye.y += 1.7;
          holdCamera(eye, at.clone().setY(at.y + 1.6));
          return true;
        },
        { share, sideM, aheadM },
      );
    if (await besideOther(0.45, 4.5, -5)) {
      await page.waitForTimeout(800);
      await shot('southbound_doors_open');
    }
    if (await besideOther(0.45, 2.6, 0.5)) {
      await page.waitForTimeout(800);
      await shot('southbound_into_car');
    }
  }
}
await browser.close();

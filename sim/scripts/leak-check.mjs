// Can anything outdoors be seen from underground? Holds the train at places along the
// tunnels and underground stations, paints the sky, the ground and everything else outdoors
// magenta, and counts magenta pixels from the cab and from the outside camera zoomed right out
// at six angles. Also finds holes: where there is no model at all, the magenta background shows.
//
//   SIM_URL=http://localhost:5185/ node scripts/leak-check.mjs <centerline direction> <out dir> <from s> <to s> [step m]
//   direction: north (red toward Richmond) or south
//
// Stops after LIMIT_S and prints "reached s <s>", the place to carry on from; "all checked" means
// every place was looked at. Anything else (killed, an error) means it was not.
//
// Prints every view over SHARE, and saves its picture. Skips places within PORTAL_M of the open
// air, where daylight through the tunnel mouth is right.
import { mkdirSync, writeFileSync } from 'node:fs';
import { chromium } from 'playwright';
import { simAddress } from './sim-address.mjs';

const [direction = 'north', out = '../data/sim_screens/leaks', from = '-18500', to = '41500', step = '100'] = process.argv.slice(2);
const base = await simAddress();
const PORTAL_M = Number(process.env.PORTAL_M ?? 350); // -1 looks everywhere, to see the check fire
const LIMIT_S = Number(process.env.LIMIT_S ?? 240);
const started = Date.now();
const SHARE = 0.002; // of the picture: about 100 of its 57,600 pixels
mkdirSync(out, { recursive: true });

const browser = await chromium.launch({ channel: 'chromium', args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--mute-audio'] });
try {
  const page = await browser.newPage({ viewport: { width: 960, height: 540 } });
  await page.routeWebSocket('**', () => {}); // no Vite reloads mid-run
  page.on('pageerror', (e) => console.log('page error', e.message));
  await page.route('**/src/models.js*', async (route) => { // the files' kinds, for the paint below
    const response = await route.fetch();
    await route.fulfill({ response, body: (await response.text()).replace('let loaded = 0;', 'let loaded = 0; globalThis.leakFiles = files;') });
  });
  await page.goto(`${base}?line=red&direction=${direction}&s=${from}&mode=manual&people=0`);
  await page.waitForFunction(() => window.bartsim, null, { timeout: 180000 });
  const places = await page.evaluate(async ([a, b, stepM, portalM]) => {
    const { createSpaces } = await import('/src/outsideView.js');
    const { run, track } = window.bartsim;
    Object.defineProperty(run.train, 's', { get: () => window.heldS, set() {} });
    Object.defineProperty(run.train, 'v', { get: () => 0, set() {} });
    window.heldS = a;
    const list = [];
    const [{ sectionsAlong, loadChained }, { openStretches }, { LINES }, { AUDIO }] = await Promise.all([import('/src/track.js'), import('/src/environment.js'), import('/src/ui/routes.js'), import('/src/config.js')]);
    const json = async (url) => (await fetch(url)).json();
    const way = new URLSearchParams(location.search).get('direction');
    const red = LINES.find((line) => line.id === 'red');
    const data = await loadChained(red.directions[way === 'north' ? 0 : 1].centerlineUrl, json);
    const sections = sectionsAlong(await json(AUDIO.sectionsUrl), data);
    const spaces = createSpaces(sections, openStretches(sections, data));
    for (let s = a; s <= Math.min(b, track.length); s += stepM) {
      let near = false;
      for (let d = -portalM; d <= portalM; d += 25) if (spaces.openness(s + d) > 0) near = true;
      if (!near) list.push(s);
    }
    return list;
  }, [Number(from), Number(to), Number(step), PORTAL_M]);
  console.log(`${places.length} places`);
  let next = null;
  for (const s of places) {
    if (Date.now() - started > LIMIT_S * 1000) {
      next = s;
      break;
    }
    await page.evaluate((x) => { window.heldS = x; }, s);
    await page.waitForTimeout(250);
    // Everything the sim shows underground from here (MODELS.showAheadM, showBehindM), the scenery aside: deep in a tunnel it is never fetched.
    await page.waitForFunction(([x, way]) => {
      const at = window.bartsim.track.modelS(x);
      const [back, ahead] = way === 'south' ? [600, 300] : [300, 600];
      return window.leakFiles.every((f) => f.root || f.entry.s0 == null || ['above_ground', 'terrain'].includes(f.entry.kind) || f.entry.s1 < at - back + 5 || f.entry.s0 > at + ahead - 5);
    }, [s, direction], { timeout: 30000 }).catch(() => console.log(s, 'models still loading'));
    const found = await page.evaluate(async ([x, share]) => {
      const THREE = window.leakThree ??= await import((await (await fetch('/src/cameras.js')).text()).match(/from "([^"]*deps\/three\.js[^"]*)"/)[1]); // the very copy the sim uses
      const { scene, renderer, cameras } = window.bartsim;
      const W = 320;
      const H = 180;
      const target = window.leakTarget ??= new THREE.WebGLRenderTarget(W, H);
      const pink = window.leakPink ??= new THREE.MeshBasicMaterial({ color: 0xff00ff, fog: false, toneMapped: false, side: THREE.DoubleSide });
      const swapped = [];
      for (const f of window.leakFiles) {
        if (!f.root || !['above_ground', 'terrain'].includes(f.entry.kind)) continue;
        f.root.traverse((o) => { if (o.isMesh) { swapped.push([o, o.material]); o.material = pink; } });
      }
      const { background, fog } = scene;
      scene.background = new THREE.Color(0xff00ff);
      scene.fog = null;
      const pixels = new Uint8Array(W * H * 4);
      const results = [];
      const views = [['cab'], ...[0, 25, 90, 180, 205, 270].map((deg) => ['free', deg])];
      for (const [view, deg] of views) {
        cameras.show(view === 'cab' ? 'cab' : 'outside');
        cameras.update(x);
        if (view !== 'cab') cameras.look((deg / 360) * renderer.domElement.clientHeight, 0); // Outside goes once round for a drag the window's height (orbit.js)
        cameras.update(x);
        renderer.setRenderTarget(target);
        renderer.render(scene, cameras.camera);
        renderer.readRenderTargetPixels(target, 0, 0, W, H, pixels);
        renderer.setRenderTarget(null);
        let n = 0;
        for (let i = 0; i < pixels.length; i += 4) if (pixels[i] > 240 && pixels[i + 1] < 8 && pixels[i + 2] > 240) n += 1;
        if (n / (W * H) < share) continue;
        const canvas = Object.assign(document.createElement('canvas'), { width: W, height: H });
        const image = new ImageData(W, H);
        for (let y = 0; y < H; y++) for (let c = 0; c < W; c++) for (let k = 0; k < 4; k++) image.data[((H - 1 - y) * W + c) * 4 + k] = k === 3 ? 255 : Math.min(255, 255 * Math.sqrt(pixels[(y * W + c) * 4 + k] / 255));
        canvas.getContext('2d').putImageData(image, 0, 0);
        results.push({ view: view + (deg ?? ''), share: n / (W * H), jpg: canvas.toDataURL('image/jpeg', 0.85).split(',')[1] });
      }
      for (const [o, material] of swapped) o.material = material;
      Object.assign(scene, { background, fog });
      return results;
    }, [s, SHARE]);
    for (const { view, share, jpg } of found) {
      console.log(`s ${s} ${view}: ${(share * 100).toFixed(1)}% outdoors`);
      writeFileSync(`${out}/${direction}_${s}_${view}.jpg`, Buffer.from(jpg, 'base64'));
    }
  }
  console.log(next === null ? 'all checked' : `reached s ${next}`);
} finally {
  await browser.close();
}

// Pictures of the landmarks in the sim, from the cab and from a camera placed beside them.
// SIM_URL=http://localhost:5251/ node scripts/landmark-screens.mjs OUT SHOT... [--size=1440x900]
//   cab:<s>:<north|south>           what the driver sees at s (the northbound distance, either way)
//   at:<s>:<id>:<from deg>:<m>:<up> the landmark from that many metres off, standing <from deg> from it (0 east, 90 north)
//   eye:<s>:<id>:<up>               the landmark from over the track at s
// Prints each view's draw calls and triangles.
import { readFileSync } from 'node:fs';
import { chromium } from 'playwright';

// A southbound train counts its distance from Richmond; its track's points carry the northbound distance too.
const southbound = JSON.parse(readFileSync(new URL('../../assets/sf/centerline_red_toward_millbrae.json', import.meta.url))).points;
const ownDistance = (s, direction) => (direction === 'north' ? s
  : southbound.reduce((best, p) => (Math.abs(p[4] - s) < Math.abs(best[4] - s) ? p : best))[0]);

const [out, ...rest] = process.argv.slice(2);
const [width, height] = (rest.find((a) => a.startsWith('--size='))?.slice(7) ?? '1440x900').split('x').map(Number);
const browser = await chromium.launch({ channel: 'chromium', args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--mute-audio'] });
try {
  const page = await browser.newPage({ viewport: { width, height } });
  await page.routeWebSocket('**', () => {}); // no Vite reloads mid-run
  await page.addInitScript(() => localStorage.setItem('bartsim.settings', JSON.stringify({ renderQuality: 'high' })));
  page.on('console', (m) => m.type() === 'error' && console.log(m.text().slice(0, 300)));
  page.on('pageerror', (e) => console.log('ERR', e.message));
  let open = '';
  const take = async (shot) => {
    const [kind, s, ...more] = shot.split(':');
    const direction = kind === 'cab' ? more[0] : 'north';
    if (open !== s + direction) {
      await page.goto(`${process.env.SIM_URL}?line=red&direction=${direction}&s=${ownDistance(Number(s), direction)}&mode=manual&time=13:00&traffic=0${process.env.MORE ?? ''}`);
      await page.waitForFunction(() => window.bartsim, null, { timeout: 120_000 });
      open = s + direction;
    }
    if (kind === 'cab') {
      await page.evaluate(() => window.bartsim.letGoCamera()); // a hold from an earlier shot on this page
      await page.waitForTimeout(6000); // the view swings in from the cab's side
    } else {
      if (kind === 'eye') { // the outside view's own eye over the track, lifted: it settles first
        await page.evaluate(() => { window.bartsim.letGoCamera(); window.bartsim.cameras.show('outside'); });
        await page.waitForTimeout(2000);
      }
      // Held through the game (bartsim.holdCamera), so the light, the fog and the models are those of the held place.
      await page.evaluate(([how, id, a, b, c]) => {
        const { cameras, landmarks, holdCamera } = window.bartsim;
        document.querySelector('#hud').style.display = 'none';
        const { entry, x, y, z } = landmarks.places.find((p) => p.entry.id === id);
        const turn = (Number(a) * Math.PI) / 180;
        const { position } = cameras.camera;
        const eye = how === 'at' ? [x + Math.cos(turn) * Number(b), y + Number(c), z - Math.sin(turn) * Number(b)] : [position.x, position.y + Number(a), position.z];
        holdCamera(eye, [x, y + Math.min(entry.radius, 60) * 0.4, z]);
      }, [kind, ...more]);
    }
    await page.waitForTimeout(6000);
    // The sim clears its counters after each frame, so read them just before that.
    const info = await page.evaluate(() => new Promise((done) => {
      const { info: counters } = window.bartsim.renderer;
      const reset = counters.reset;
      counters.reset = function keepThenReset() {
        const { calls, triangles } = counters.render;
        counters.reset = reset;
        reset.call(counters);
        done({ calls, triangles });
      };
    }));
    const path = `${out}/${shot.replaceAll(':', '_')}_${width}.jpg`;
    await page.screenshot({ path, type: 'jpeg', quality: 90 });
    console.log(path, JSON.stringify(info));
  };
  for (const shot of rest.filter((a) => !a.startsWith('--'))) {
    // The page reloads whenever someone saves a file of the sim, so a picture gets three tries.
    let taken = false;
    for (let tries = 3; tries && !taken; tries -= 1) {
      try { await take(shot); taken = true; } catch (error) { open = ''; console.log(shot, error.message.slice(0, 160)); }
    }
    if (!taken) process.exitCode = 1;
  }
} finally {
  await browser.close();
}

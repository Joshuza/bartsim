// The pictures on the two cards of the train step: each train standing in the open air at noon, from the same place.
//   node sim/scripts/train-cards.mjs [fotf legacy]      SIM_URL for another server, OUT for another folder
// Writes assets/ui/trains/<train>.jpg.
import { mkdirSync, unlinkSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { chromium } from 'playwright';
import { simAddress } from './sim-address.mjs';

const BASE = await simAddress();
const OUT = process.env.OUT ?? new URL('../../assets/ui/trains/', import.meta.url).pathname;
const trains = process.argv.length > 2 ? process.argv.slice(2) : ['fotf', 'legacy'];
const AT_S = 1100; // open air, clear track both sides
const EYE = [4.4, 2.2, 8.5], LOOK = [0.7, 1.75, -4], FOV = Number(process.env.FOV ?? 24); // the lead car's frame: x left, y up, z ahead (m)
const SIZE = { width: 1200, height: 612 }, CARD_WIDTH = 960;

mkdirSync(OUT, { recursive: true });
const browser = await chromium.launch({ channel: 'chromium', args: ['--use-angle=metal', '--mute-audio', '--enable-gpu', '--ignore-gpu-blocklist'] });
for (const train of trains) {
  const context = await browser.newContext({ viewport: SIZE, deviceScaleFactor: 1.5 });
  await context.addInitScript(() => localStorage.setItem('bartsim.settings', JSON.stringify({ seenIntro: true, hudLevel: 'none', showFps: false, renderQuality: 'high', otherTrains: false })));
  const page = await context.newPage();
  await page.routeWebSocket('**', () => {}); // no Vite reloads mid-run
  page.on('pageerror', (e) => console.log(`[pageerror] ${e.message}`));
  await page.goto(`${BASE}?line=red&direction=north&mode=semi&s=${AT_S}&time=12:00&train=${train}`);
  await page.waitForFunction(() => window.bartsim && document.getElementById('loading').hidden, null, { timeout: 300000 });
  await page.keyboard.press('KeyV');
  await page.evaluate(() => {
    document.getElementById('hud').hidden = true;
    window.bartsim.timeScale = 0; // or the train rolls out of the picture
  });
  await page.waitForTimeout(8000); // the outside view loads more scenery
  await page.evaluate(({ EYE, LOOK, FOV }) => {
    const { cameras, holdCamera } = window.bartsim;
    const at = (p) => cameras.camera.position.clone().set(...p).applyMatrix4(cameras.rig.matrixWorld);
    holdCamera(at(EYE), at(LOOK), FOV);
  }, { EYE, LOOK, FOV });
  await page.waitForTimeout(2500);
  await page.screenshot({ path: `${OUT}/${train}.png` });
  execFileSync('sips', ['-s', 'format', 'jpeg', '-s', 'formatOptions', '82', '--resampleWidth', String(CARD_WIDTH), `${OUT}/${train}.png`, '--out', `${OUT}/${train}.jpg`]);
  unlinkSync(`${OUT}/${train}.png`);
  console.log(`${OUT}/${train}.jpg`);
  await context.close();
}
await browser.close();

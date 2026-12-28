// Browser check that nothing in the interface reaches outside the box it sits in:
// every screen and the HUD with its panels out, at window sizes from a small pane to 4K.
// A box is an element with a background, a border or its own scrolling. Reported: an element that
// sticks out of its box or the window, and text cut off without an ellipsis.
//
//   node scripts/ui-overflow-check.mjs [base URL] [output folder]
//   SIZES=1100x640,900x700 node scripts/ui-overflow-check.mjs http://localhost:5181
//
// Exits 1 when it finds any. Needs a dev server; one browser at a time on this machine
// (node scripts/ui-overflow-check.mjs).
import { mkdirSync } from 'node:fs';
import { chromium } from 'playwright';
import { simAddress } from './sim-address.mjs';

const base = await simAddress(process.argv[2]);
const out = process.argv[3] ?? '../data/sim_screens/ui_overflow';
const SIZES = (process.env.SIZES ?? '800x600,1024x640,1100x900,1280x720,1512x860,1920x1080,2560x1300,3840x2160').split(',').map((s) => s.split('x').map(Number));
mkdirSync(out, { recursive: true });

/** Runs in the page: what sticks out of its box, as readable lines. */
function findOverflow() {
  const SLACK = 1.5; // px: borders and rounding
  const name = (e) => (e.id ? `#${e.id}` : `${e.tagName.toLowerCase()}${e.classList.length ? `.${[...e.classList].join('.')}` : ''}`);
  const visible = (e) => e.checkVisibility({ opacityProperty: true, visibilityProperty: true }) && e.getBoundingClientRect().width > 0;
  const isBox = (s) => s.overflowX !== 'visible' || s.borderTopWidth !== '0px' || s.borderLeftWidth !== '0px' || !/rgba\(.*, 0\)|transparent/.test(s.backgroundColor);
  const found = [];
  for (const e of document.body.querySelectorAll('*')) {
    if (!visible(e) || e.closest('svg') || e.tagName === 'OPTION' || e.tagName === 'VIDEO') continue;
    const r = e.getBoundingClientRect();
    const style = getComputedStyle(e);
    if (style.overflowX === 'hidden' && style.textOverflow !== 'ellipsis' && e.scrollWidth > e.clientWidth + 1 && !e.children.length) found.push(`${name(e)} cuts off "${e.textContent.trim().slice(0, 40)}"`);
    if (!e.closest('.strip-window') && (r.right > innerWidth + SLACK || r.left < -SLACK)) found.push(`${name(e)} runs off the window by ${Math.round(Math.max(r.right - innerWidth, -r.left))} px`);
    let box = e.parentElement;
    while (box && box !== document.body && !isBox(getComputedStyle(box))) box = box.parentElement;
    if (!box || box === document.body) continue;
    const b = box.getBoundingClientRect();
    const s = getComputedStyle(box);
    const cut = /auto|scroll|hidden|clip/; // cut off at the box's edge, so nothing shows past it
    const past = Math.max(cut.test(s.overflowX) ? 0 : Math.max(r.right - b.right, b.left - r.left), cut.test(s.overflowY) ? 0 : Math.max(r.bottom - b.bottom, b.top - r.top));
    if (past > SLACK) found.push(`${name(e)} sticks out of ${name(box)} by ${past.toFixed(1)} px`);
  }
  return [...new Set(found)];
}

const browser = await chromium.launch({ args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--mute-audio'] });
const problems = new Map(); // line -> the sizes and screens it was seen at
try {
  const page = await browser.newPage();
  await page.routeWebSocket('**', () => {}); // no Vite reloads mid-run
  await page.addInitScript(() => localStorage.getItem('bartsim.settings') ?? localStorage.setItem('bartsim.settings', JSON.stringify({ seenIntro: true, renderQuality: 'performance' })));

  /** Check one screen at every size. */
  async function check(screen) {
    for (const [width, height] of SIZES) {
      await page.setViewportSize({ width, height });
      await page.waitForTimeout(250); // the HUD refits, the menus settle
      for (const line of await page.evaluate(findOverflow)) {
        const [, what, px] = line.match(/^(.*?) by ([\d.]+) px$/) ?? [null, line, ''];
        problems.set(what, [...(problems.get(what) ?? []), `${screen} ${width}x${height}${px && ` (${px} px)`}`]);
      }
      await page.screenshot({ path: `${out}/${screen}_${width}x${height}.png` });
    }
  }
  const open = (id) => page.click(`.screen:not([hidden]) [data-open="${id}"]`);
  const back = () => page.click('.screen:not([hidden]) [data-back]');

  await page.setViewportSize({ width: 1280, height: 720 });
  await page.goto(base);
  await page.waitForSelector('#trip:not([data-state="loading"])');
  await page.waitForTimeout(800);
  await check('title');
  for (const id of ['settings', 'controls', 'credits']) {
    await page.setViewportSize({ width: 1280, height: 720 });
    await open(id);
    await page.waitForTimeout(400);
    await check(id);
    for (const tab of await page.locator(`#${id} .settings-tabs label`).all()) {
      await tab.click();
      await check(`${id}_${await tab.innerText()}`);
    }
    await back();
    await page.waitForTimeout(400);
  }

  await page.goto(`${base}?line=red&direction=north&from=Ashby&mode=auto&play=1`);
  await page.waitForFunction(() => window.bartsim?.run, null, { timeout: 120000 });
  await page.waitForTimeout(4000);
  await check('hud');
  await page.click('#timetable > summary');
  await page.waitForTimeout(400);
  await check('timetable');
  await page.keyboard.press('KeyN');
  await page.waitForTimeout(800);
  await check('network_map');
  await page.keyboard.press('KeyN');
  await page.keyboard.press('Shift+Slash');
  await page.waitForTimeout(500);
  await check('legend');
  await page.keyboard.press('Escape');
  await page.waitForTimeout(400);
  await page.setViewportSize({ width: 1280, height: 720 });
  await page.keyboard.press('Escape');
  await page.waitForTimeout(500);
  await check('pause');
} finally {
  await browser.close();
}
for (const [line, where] of problems) console.log(`${line}\n    ${where.slice(0, 6).join(', ')}${where.length > 6 ? ` and ${where.length - 6} more` : ''}`);
console.log(`${problems.size} things outside their box; pictures in ${out}`);
process.exitCode = problems.size ? 1 : 0;

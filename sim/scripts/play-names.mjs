// The names on the Play map, at many window sizes and on each step of the Play screen: no two cover each other.
// The rule is play-look.mjs's: names compared by their outlines, a slanted one by its turned rectangle, 2 px of slack.
//   node scripts/play-names.mjs   (SIM_URL from the caller; WIDTHS and HEIGHTS, comma lists, to change the sweep)
import { chromium } from 'playwright';

const list = (name, fallback) => (process.env[name] ?? fallback).split(',').map(Number);
const WIDTHS = list('WIDTHS', '1024,1152,1280,1366,1440,1536,1680,1920');
const HEIGHTS = list('HEIGHTS', '600,620,700,768,800,900,1080');

/** The pairs of names that cover each other, as play-look.mjs finds them. */
const covered = () => {
  const shown = (e) => getComputedStyle(e).visibility === 'visible' && e.getBoundingClientRect().width > 0;
  const names = [...document.querySelectorAll('.play-name')].filter(shown);
  const origin = document.getElementById('play-map').getBoundingClientRect();
  const corners = (e) => {
    const b = e.getBoundingClientRect();
    if (!e.classList.contains('up')) return [[b.left, b.top], [b.right, b.top], [b.right, b.bottom], [b.left, b.bottom]];
    const [x, y] = e.style.translate.split(' ').map(parseFloat);
    const [w, h, c, s] = [e.offsetWidth, e.offsetHeight, Math.cos((40 * Math.PI) / 180), Math.sin((40 * Math.PI) / 180)];
    const [fx, fy] = [origin.left + x, origin.top + y + h];
    return [[fx, fy], [fx + w * c, fy - w * s], [fx + w * c - h * s, fy - w * s - h * c], [fx - h * s, fy - h * c]];
  };
  const cover = (a, b) => [a, b].every((outline) => [0, 1].every((k) => {
    const [[x1, y1], [x2, y2]] = [outline[k], outline[k + 1]];
    const along = (points) => points.map(([x, y]) => ((y2 - y1) * x - (x2 - x1) * y) / Math.hypot(x2 - x1, y2 - y1));
    const [pa, pb] = [along(a), along(b)];
    return Math.max(...pa) - 2 > Math.min(...pb) && Math.max(...pb) - 2 > Math.min(...pa);
  }));
  const found = [];
  names.forEach((a, i) => names.slice(i + 1).forEach((b) => cover(corners(a), corners(b)) && found.push(`${a.textContent} on ${b.textContent}`)));
  return found;
};

const browser = await chromium.launch({ channel: 'chromium', args: ['--disable-gpu', '--mute-audio'] });
const context = await browser.newContext({ viewport: { width: WIDTHS[0], height: HEIGHTS[0] } });
await context.addInitScript(() => {
  localStorage.setItem('bartsim.phone', 'play');
  localStorage.setItem('bartsim.settings', '{}');
  localStorage.setItem('bartsim.trip', JSON.stringify({ line: 'red', direction: 'south', from: 'Powell St' }));
});
const page = await context.newPage();
await page.routeWebSocket('**', () => {}); // no Vite reloads mid-run
await page.route(/\/ui\/reel_.*mp4|\/src\/game\.js/, (route) => route.abort());
await page.goto(process.env.SIM_URL);
await page.waitForFunction(() => !document.getElementById('title').hidden && Number(getComputedStyle(document.getElementById('curtain')).opacity) < 0.01, null, { timeout: 90000 });
await page.click('#title [data-open="play"]');
await page.waitForSelector('.play-name[data-code="R10"]', { state: 'attached' });
await page.waitForTimeout(1500);
const asks = () => page.getAttribute('#trip', 'data-asks');
const press = async (...keys) => { for (const key of keys) await page.keyboard.press(key); await page.waitForTimeout(700); };
let failed = 0;
for (const width of WIDTHS) {
  for (const height of HEIGHTS.filter((h) => h < width)) {
    await page.setViewportSize({ width, height });
    await page.waitForTimeout(700);
    for (const step of ['start', 'way', 'time']) {
      if (step === 'way') await press('Enter');
      if (step === 'time') await press('ArrowDown', 'Enter');
      const at = await asks();
      const found = at === step ? await page.evaluate(covered) : [`asked ${at}, not ${step}`];
      if (found.length) failed += 1;
      console.log(found.length ? 'FAIL' : 'ok  ', `${width}x${height} ${step}`, found.length ? JSON.stringify(found) : '');
    }
    await press('Escape', 'Escape');
  }
}
await browser.close();
console.log(failed ? `${failed} failed` : 'all ok');
process.exit(failed ? 1 : 0);

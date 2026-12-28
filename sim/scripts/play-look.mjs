// The Play screen on the plain page (game.js is never fetched, so no 3D), in every step and window size: checks and pictures.
//   node scripts/play-look.mjs OUT_FOLDER [desktop tablet ...]   (SIM_URL from the caller)
import { mkdirSync } from 'node:fs';
import { chromium } from 'playwright';

const [out, ...only] = process.argv.slice(2);
mkdirSync(out, { recursive: true });
const SIZES = {
  desktop: { viewport: { width: 1440, height: 900 } },
  tablet: { viewport: { width: 1180, height: 820 }, hasTouch: true },
  large: { viewport: { width: 1920, height: 1080 } },
  laptop: { viewport: { width: 1280, height: 800 } }, // where Continue covered a card's words
  low: { viewport: { width: 1280, height: 620 } }, // a browser's window on a 720 px screen
  small: { viewport: { width: 1024, height: 600 } }, // a small laptop's
  middle: { viewport: { width: 1280, height: 720 } }, // between the two, with a normal panel
  phone: { viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true, deviceScaleFactor: 2 },
  side: { viewport: { width: 844, height: 390 }, hasTouch: true, isMobile: true, deviceScaleFactor: 2 },
};
const browser = await chromium.launch({ channel: 'chromium', args: ['--disable-gpu', '--mute-audio'] });
let failed = 0;
const check = (what, ok, detail = '') => {
  failed += ok ? 0 : 1;
  console.log(ok ? 'ok  ' : 'FAIL', what, ok ? '' : JSON.stringify(detail));
};

/** What the names, the key and the panel cover of one another, and what of the panel's own does not fit it. */
const overlaps = () => {
  const box = (e) => e.getBoundingClientRect();
  const shown = (e) => e && getComputedStyle(e).visibility === 'visible' && box(e).width > 0;
  const meet = (a, b) => a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1;
  const names = [...document.querySelectorAll('.play-name')].filter(shown);
  const panel = document.getElementById('trip');
  const over = [panel, ...document.querySelectorAll('#trip-lines.placed')].filter(shown);
  const found = [];
  const label = (e) => e.id || e.className;
  for (const o of over) for (const n of names) if (meet(box(o), box(n))) found.push(`${label(o)} on ${n.textContent}`);
  // A slanted name's page box is far larger than its words, so names are compared by their outlines: the turned
  // rectangle for a slanted one (play.css turns it -40 degrees about its foot's left corner), and 2 px of slack.
  const corners = (e) => {
    if (!e.classList.contains('up')) {
      const b = box(e);
      return [[b.left, b.top], [b.right, b.top], [b.right, b.bottom], [b.left, b.bottom]];
    }
    const origin = document.getElementById('play-map').getBoundingClientRect();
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
  names.forEach((a, i) => names.slice(i + 1).forEach((b) => cover(corners(a), corners(b)) && found.push(`${a.textContent} on ${b.textContent}`)));
  for (const e of names) if (box(e).left < 0 || box(e).right > innerWidth || box(e).top < 0 || box(e).bottom > innerHeight) found.push(`${e.textContent} off the edge`);
  // The panel's own: nothing wider than it, and the answer of the step in sight without scrolling.
  for (const e of panel.querySelectorAll('.trip-top, h2, .trip-card, .trip-step:not([inert]) > *')) if (shown(e) && box(e).right > box(panel).right + 1) found.push(`${label(e)} wider than the panel`);
  const answers = { start: ['#trip-from', '#trip-take:not([hidden])'], way: ['#trip-ways button:not([hidden])'], train: ['#trip-train-next'], time: ['#drive-button'] }[panel.dataset.asks];
  for (const answer of answers) {
    const end = [...document.querySelectorAll(answer)].at(-1);
    if (end && box(end).bottom > Math.min(innerHeight, box(panel).bottom) + 1) found.push(`${answer} below the panel's foot`);
  }
  return found;
};

/** What is wrong with the two train cards: words under Continue or cut off, uneven gaps, or a picture squeezed to a strip. */
const cardFaults = () => {
  const box = (e) => e.getBoundingClientRect();
  const cards = [...document.querySelectorAll('#trip-trains label')].map((card) => ({ card: box(card), words: box(card.querySelector('span')), picture: box(card.querySelector('img')) }));
  const next = box(document.getElementById('trip-train-next'));
  const found = cards.filter(({ words }) => words.bottom > next.top).map(() => 'words under Continue');
  if (cards.some(({ card, words, picture }) => words.bottom > card.bottom + 1 || picture.bottom > words.top + 1)) found.push('words off their card');
  if (cards.some(({ picture }) => picture.height < 56)) found.push(`a picture ${Math.round(Math.min(...cards.map(({ picture }) => picture.height)))} px high`);
  const [between, below] = [cards[1].card.top - cards[0].card.bottom, next.top - cards[1].card.bottom];
  if (below < between - 1) found.push(`${between.toFixed(0)} px between the cards, ${below.toFixed(0)} px to Continue`);
  return found;
};

/** What of the steps' names or the time step does not fit: a name on two lines, or rows that scroll under Drive. */
const timeFaults = () => {
  const panel = document.getElementById('trip');
  const found = [...document.querySelectorAll('.trip-steps li')].filter((e) => e.offsetHeight > 24).map((e) => `${e.textContent} on two lines`);
  const lines = (e) => Math.round(e.offsetHeight / parseFloat(getComputedStyle(e).lineHeight));
  for (const id of ['trip-facts', 'trip-waiting', 'trip-weather-hint']) if (lines(document.getElementById(id)) > 1) found.push(`${id} on two lines`);
  const steps = document.querySelector('.trip-steps').getBoundingClientRect(), last = document.querySelector('.trip-steps li:last-child').getBoundingClientRect();
  if (last.right > document.querySelector('.trip-top').getBoundingClientRect().right + 1) found.push(`the steps' names ${Math.round(last.right - steps.left)} px wide`);
  if (panel.scrollHeight > panel.clientHeight) found.push(`${panel.scrollHeight - panel.clientHeight} px under Drive`);
  return found;
};

async function look(name, options) {
  const context = await browser.newContext(options);
  await context.addInitScript(() => {
    // A save in the source while the look runs would reload the page from under it: vite's reload socket goes nowhere.
    const RealSocket = window.WebSocket;
    window.WebSocket = function (url, protocols) {
      if (String(protocols).includes('vite')) return Object.assign(new EventTarget(), { readyState: 0, send() {}, close() {} });
      return new RealSocket(url, protocols);
    };
    localStorage.setItem('bartsim.phone', 'play');
    localStorage.setItem('bartsim.settings', '{}'); // a returning player: no question before the menu
    const buttons = Array.from({ length: 17 }, () => ({ pressed: false, value: 0 }));
    window.padButtons = buttons; // a standard pad that only this script presses
    navigator.getGamepads = () => [{ index: 0, id: 'check pad', mapping: 'standard', connected: true, axes: [0, 0, 0, 0], buttons, timestamp: performance.now() }];
    localStorage.setItem('bartsim.trip', JSON.stringify({ line: 'red', direction: 'south', from: 'Glen Park' }));
  });
  const page = await context.newPage();
  await page.routeWebSocket('**', () => {}); // no Vite reloads mid-run
  page.on('pageerror', (e) => check(`${name}: no page error`, false, e.message));
  await page.route(/\/ui\/reel_.*mp4|\/src\/game\.js/, (route) => route.abort());
  await page.goto(process.env.SIM_URL);
  await page.waitForFunction(() => !document.getElementById('title').hidden && Number(getComputedStyle(document.getElementById('curtain')).opacity) < 0.01, null, { timeout: 90000 });
  const touch = Boolean(options.hasTouch);
  await (touch ? page.tap('#title [data-open="play"]') : page.click('#title [data-open="play"]'));
  await page.waitForSelector('.play-name[data-code="R10"]', { state: 'attached' });
  await page.waitForTimeout(1500);
  const middle = async (code) => {
    const { x, y, width, height } = await page.locator(`.play-name[data-code="${code}"]`).boundingBox();
    return [x + width / 2, y + height / 2];
  };
  const visible = (code) => page.evaluate((c) => getComputedStyle(document.querySelector(`.play-name[data-code="${c}"]`)).visibility === 'visible', code);
  const tapOrClick = async (code) => {
    const at = await middle(code);
    await (touch ? page.touchscreen.tap(...at) : page.mouse.click(...at));
    await page.waitForTimeout(1300);
  };
  const asks = () => page.getAttribute('#trip', 'data-asks');
  const asksTrain = await page.evaluate(() => !document.getElementById('trip-step-train').hidden); // with one train there is nothing to ask
  const shot = async (step) => {
    const found = await page.evaluate(overlaps);
    check(`${name} ${step}: nothing covers anything`, !found.length, found);
    await page.screenshot({ path: `${out}/${name}_${step}.png` });
  };
  const pannable = await page.evaluate(() => document.getElementById('play-map').classList.contains('pannable'));
  const fit = await page.getAttribute('#play-map', 'data-fit'); // the unit the whole map would take, and the room
  if (pannable) {
    console.log(name, 'drawn larger than the screen:', (await page.getAttribute('#play-map', 'data-crowded')) || 'too small', fit);
    check(`${name}: a map too large for the screen opens on the last trip's station`, await visible('M70'));
  } else {
    console.log(name, 'whole map at', fit);
    check(`${name}: the whole Red Line is on the screen`, (await Promise.all(['R60', 'M30', 'W40', 'Y10'].map(visible))).every(Boolean));
  }
  await shot('1_start');
  if (!touch) {
    for (const code of pannable ? ['M30', 'M70', 'M10'] : ['M30', 'R60', 'K10', 'W40', 'Y10', 'M10']) {
      await page.mouse.move(...(await middle(code)));
      await page.waitForTimeout(700);
      if (code === 'M30' || code === 'K10' || (pannable && code === 'M70')) await shot(`2_point_${code}`);
      else check(`${name} pointing at ${code}: nothing covers anything`, !(await page.evaluate(overlaps)).length, await page.evaluate(overlaps));
    }
    check(`${name}: the panel names the station pointed at`, (await page.textContent('#trip-from')) === 'West Oakland', await page.textContent('#trip-from'));
  }
  if (touch) {
    // A touch map too large for the screen opens on the last trip's station: drag Powell St into view first, as a
    // player would, since a tap where its hidden name lies picks the nearest station shown.
    for (let i = 0; i < 8 && !(await visible('M30')); i++) {
      const map = await page.locator('#play-map').boundingBox();
      const [x, y] = [map.x + map.width / 2, map.y + map.height / 2];
      const [, nameY] = await middle('M30');
      await page.mouse.move(x, y);
      await page.mouse.down();
      await page.mouse.move(x, y + Math.sign(y - nameY) * map.height * 0.3, { steps: 6 });
      await page.mouse.up();
      await page.waitForTimeout(400);
    }
    await tapOrClick('M30');
    check(`${name}: a first tap shows the station`, (await asks()) === 'start' && (await page.textContent('#trip-from')) === 'Powell St', [await asks(), await page.textContent('#trip-from')]);
    check(`${name}: and offers Start here`, await page.isVisible('#trip-take'));
    await shot('2_tapped');
    await tapOrClick('M30');
  } else {
    await tapOrClick('M30');
  }
  check(`${name}: the way is asked`, (await asks()) === 'way', await asks());
  // The ways sit at the panel's foot, where Last trip and Drive sit; on an upright phone's sheet, under the start.
  const foot = await page.evaluate(() => {
    const panel = document.getElementById('trip').getBoundingClientRect();
    const last = [...document.querySelectorAll('#trip-ways button:not([hidden])')].at(-1).getBoundingClientRect();
    const hint = document.querySelector('.way-hint');
    return { gap: Math.round(panel.bottom - last.bottom), hint: hint.offsetParent ? hint.innerText : '' };
  });
  if (name !== 'phone') check(`${name}: the ways sit at the panel's foot`, foot.gap <= 48, foot);
  check(`${name}: the hint says how to pick a way, and none on touch`, foot.hint === (touch ? '' : 'Click an end of the line on the map, or pick a way with the up and down keys.'), foot);
  await shot('3_way');
  if (!touch && !pannable) {
    await page.mouse.move(...(await middle('R10')));
    await page.waitForTimeout(900);
    // The chosen station's picture does not change on hover. The way shows on the map and on its button.
    check(`${name}: the way pointed at leaves the start on the card`, (await page.textContent('#trip-from')) === 'Powell St', await page.textContent('#trip-from'));
    const lit = await page.evaluate(() => ({
      end: document.querySelector('.play-name[data-code="R60"]').classList.contains('plate'),
      button: document.querySelector('#trip-ways button.near')?.textContent ?? '',
    }));
    check(`${name}: and lights its end and its button`, lit.end && lit.button.startsWith('Richmond'), JSON.stringify(lit));
    await shot('4_way_north');
    await tapOrClick('R10');
  } else {
    // A map too large for the screen draws the whole line while the way is asked, so both ends show,
    // and a tap on one takes the way there, as a click does on a map shown whole.
    const named = await Promise.all(['R60', 'M30', 'W40'].map(visible));
    check(`${name}: both ends and the start are in view while the way is asked`, named.every(Boolean), named);
    await tapOrClick('R60');
  }
  if (asksTrain) {
    check(`${name}: the train is asked`, (await asks()) === 'train', await asks());
    check(`${name}: with one train picked and every picture there`, await page.evaluate(() => document.querySelectorAll('#trip-trains input:checked').length === 1 && [...document.querySelectorAll('#trip-trains img')].every((img) => img.naturalWidth > 0)));
    await shot('4_train');
    await (touch ? page.tap('#trip-trains label:last-child') : page.click('#trip-trains label:last-child'));
    check(`${name}: a click picks the other and stays on the step`, (await asks()) === 'train' && (await page.evaluate(() => document.querySelector('#trip-trains label:last-child input').checked)));
    await page.waitForTimeout(300);
    await shot('4_train_other');
    if (!touch) check(`${name}: the train cards fit`, !(await page.evaluate(cardFaults)).length, await page.evaluate(cardFaults));
    if (name === 'laptop') await cardsInEveryWindow(page, options.viewport);
    await (touch ? page.tap('#trip-train-next') : page.click('#trip-train-next'));
    await page.waitForTimeout(900);
  }
  check(`${name}: the time is asked`, (await asks()) === 'time', await asks());
  check(`${name}: the trip is named`, (await page.getAttribute('#trip', 'data-trip')) === 'Powell St to Richmond', await page.getAttribute('#trip', 'data-trip'));
  if (!touch) await page.mouse.move(5, 300);
  await page.waitForTimeout(500);
  await shot('5_time');
  if (!touch) check(`${name}: the time step fits with nothing under Drive`, !(await page.evaluate(timeFaults)).length, await page.evaluate(timeFaults));
  if (name === 'laptop') await timeInEveryWindow(page, options.viewport);
  if (pannable) await dragMap(name, page, middle); // on a step that shows the map at its own size: asking the way shows the whole line, not to be dragged
  if (name === 'desktop') await byKeys(page, asks, shot, asksTrain);
  if (name === 'large') await byPad(page, asks, shot, asksTrain);
  await backAndMark(name, page, touch, asks, shot, middle, asksTrain);
  await context.close();
}

/** The train cards at every height a window may have, at four widths. */
async function cardsInEveryWindow(page, back) {
  const wrong = [];
  for (const width of [1024, 1280, 1600, 1920]) for (let height = 560; height <= 1200; height += 40) {
    await page.setViewportSize({ width, height });
    const found = await page.evaluate(cardFaults);
    if (found.length) wrong.push(`${width}x${height}: ${found.join(', ')}`);
  }
  check('the train cards fit in windows from 1024x560 to 1920x1200', !wrong.length, wrong);
  await page.setViewportSize(back);
  await page.waitForTimeout(300);
}

/** The time step in every window from 1024x600 to 1920x1200. */
async function timeInEveryWindow(page, back) {
  const wrong = [];
  const heights = [600, 651, 701, 761, 801, 850, 900, 1000, 1080, 1200]; // the lowest, and just over each height where the rows close up (screenSizes.css)
  for (const width of [1024, 1280, 1366, 1399, 1400, 1600, 1680, 1920]) for (const height of heights) {
    await page.setViewportSize({ width, height });
    const found = await page.evaluate(timeFaults);
    if (found.length) wrong.push(`${width}x${height}: ${found.join(', ')}`);
  }
  check('the time step fits in windows from 1024x600 to 1920x1200', !wrong.length, wrong);
  await page.setViewportSize(back);
  await page.waitForTimeout(300);
}

/** A map larger than the screen moves with a drag, and a drag picks nothing. */
async function dragMap(name, page, middle) {
  const asksBefore = await page.getAttribute('#trip', 'data-asks');
  const [x, y] = await middle('M70');
  const box = await page.locator('#play-map').boundingBox();
  const [fromX, fromY] = [box.width / 2, 120];
  await page.mouse.move(fromX, fromY);
  await page.mouse.down();
  for (let k = 1; k <= 8; k++) await page.mouse.move(fromX, fromY + k * 15);
  await page.mouse.up();
  await page.waitForTimeout(500);
  const [x2, y2] = await middle('M70');
  check(`${name}: a drag moves the map`, Math.abs(y2 - y) > 40 && Math.abs(x2 - x) < 2, [y, y2]);
  check(`${name}: and picks nothing`, (await page.getAttribute('#trip', 'data-asks')) === asksBefore);
}

/** The keys alone, from the last step back to the first and through again. */
async function byKeys(page, asks, shot, asksTrain) {
  const press = async (...keys) => { for (const key of keys) await page.keyboard.press(key); await page.waitForTimeout(900); };
  if (asksTrain) {
    await press('Escape');
    check('keys: Esc goes back to the train', (await asks()) === 'train', await asks());
  }
  await press('Escape');
  check('keys: Esc goes back to the way', (await asks()) === 'way');
  await press('Escape');
  check('keys: and to the start', (await asks()) === 'start');
  await press('Home');
  check('keys: Home goes to Millbrae', (await page.textContent('#trip-from')) === 'Millbrae', await page.textContent('#trip-from'));
  await press('ArrowUp', 'ArrowUp', 'ArrowUp');
  check('keys: up goes north', (await page.textContent('#trip-from')) === 'South San Francisco', await page.textContent('#trip-from'));
  check('keys: the station reached is marked on the map', (await page.evaluate(() => [...document.querySelectorAll('.play-name.plate')].map((e) => e.textContent))).join() === 'South San Francisco');
  await shot('6_keys');
  await press('Enter');
  await shot('7_keys_way');
  await press('ArrowDown', 'Enter');
  if (asksTrain) await press('Enter');
  check('keys: down and Enter take the way south', (await page.getAttribute('#trip', 'data-trip')) === 'South San Francisco to Millbrae', await page.getAttribute('#trip', 'data-trip'));
  await shot('8_keys_short_trip');
  check('keys: Drive is in focus', await page.evaluate(() => document.activeElement.id === 'drive-button'));
}

/** Back twice from the time step leaves the screen as it was before each step; a station pointed at and pressed is marked. */
async function backAndMark(name, page, touch, asks, shot, middle, asksTrain) {
  const back = async () => {
    await (touch ? page.tap('#trip .play-back') : page.click('#trip .play-back'));
    if (!touch) await page.mouse.move(5, 300);
    await page.waitForTimeout(900);
  };
  const plates = () => page.evaluate(() => [...document.querySelectorAll('.play-name.plate')].map((e) => e.textContent));
  const backBox = await page.locator('#trip .play-back').boundingBox();
  check(`${name}: Back is a finger's size`, !touch || backBox.height >= 44, backBox);
  await back();
  if (asksTrain) {
    check(`${name}: Back from the time asks the train`, (await asks()) === 'train', await asks());
    await back();
  }
  check(`${name}: Back from there asks the way again`, (await asks()) === 'way', await asks());
  check(`${name}: with no way taken`, !(await page.$('#trip-ways button[aria-pressed="true"]')));
  // After a gamepad (the large window's run) the first way is in focus, so A would take it: its end is marked as well.
  const padWay = await page.evaluate(() => (document.documentElement.dataset.input === 'pad' ? 1 : 0));
  check(`${name}: and only the start marked`, (await plates()).length === 1 + padWay, await plates());
  await shot('12_back_way');
  await back();
  check(`${name}: Back again asks the start`, (await asks()) === 'start', await asks());
  check(`${name}: with none picked`, (await page.getAttribute('#trip', 'data-station')) === 'none', await page.textContent('#trip-from'));
  check(`${name}: no station marked`, !(await plates()).length, await plates());
  await shot('13_back_start');
  if (touch) return;
  await page.mouse.move(...(await middle('M30')));
  await page.waitForTimeout(400);
  check(`${name}: the station pointed at is marked`, (await plates()).join() === 'Powell St', await plates());
  await page.mouse.down();
  await page.waitForTimeout(150);
  check(`${name}: and looks pressed while held`, await page.evaluate(() => Boolean(document.querySelector('.play-name.plate.pressed'))));
  await shot('14_pressed');
  await page.mouse.up();
  await page.waitForTimeout(900);
  check(`${name}: the click takes it`, (await asks()) === 'way', await asks());
}

const PAD = { A: 0, B: 1, UP: 12, DOWN: 13, LEFT: 14, RIGHT: 15 };

/** The gamepad alone, from the last step back to the first and through again. */
async function byPad(page, asks, shot, asksTrain) {
  const press = async (...names) => {
    for (const name of names) {
      await page.evaluate((i) => (window.padButtons[i].pressed = true), PAD[name]);
      await page.waitForTimeout(120);
      await page.evaluate((i) => (window.padButtons[i].pressed = false), PAD[name]);
      await page.waitForTimeout(250);
    }
    await page.waitForTimeout(700);
  };
  const from = () => page.textContent('#trip-from');
  if (asksTrain) await press('B');
  await press('B');
  check('pad: B goes back to the way', (await asks()) === 'way', await asks());
  await press('B');
  check('pad: and to the start', (await asks()) === 'start', await asks());
  check('pad: the screen knows it is a pad', (await page.evaluate(() => document.documentElement.dataset.input)) === 'pad');
  const was = await from();
  await press('LEFT', 'LEFT');
  check('pad: left goes along the line', (await from()) !== was, [was, await from()]);
  await shot('9_pad_start');
  await press('A');
  check('pad: A takes the station', (await asks()) === 'way', await asks());
  await shot('10_pad_way');
  await press('DOWN', 'A');
  if (asksTrain) await press('A');
  check('pad: down and A take a way', (await asks()) === 'time', await asks());
  await shot('11_pad_time');
  check('pad: Drive is in focus', await page.evaluate(() => document.activeElement.id === 'drive-button'), await page.evaluate(() => document.activeElement.id || document.activeElement.className));
}

for (const [name, options] of Object.entries(SIZES)) if (!only.length || only.includes(name)) await look(name, options);
await browser.close();
console.log(failed ? `${failed} failed` : 'all ok');
process.exit(failed ? 1 : 0);

// Browser check for the trains on the other track (src/otherTrains.js), the whole Red Line both
// ways: a train met on the aerial track, in the freeway, in the subway and at a station, the place
// in a tunnel where one leaves the line, and the two-floor stations. Each view moves the trains'
// clock (not the player's train) to a moment that shows what it is about, found in the timetable.
//
//   npx vite --port 5187 --strictPort                       (in another terminal)
//   node scripts/other-trains-screens.mjs [port] [view]     screenshots go to ../data/sim_screens/other_trains/
import { mkdirSync, writeFileSync } from 'node:fs';
import { chromium } from 'playwright';

const port = process.argv[2] ?? '5187';
const only = process.argv[3]; // part of a view's name, to take just those
const outDir = new URL('../../data/sim_screens/other_trains/', import.meta.url).pathname;
const SETTLE_MS = 9000; // stations and tunnels are large files; let them load and draw

mkdirSync(outDir, { recursive: true });
const browser = await chromium.launch({ channel: 'chromium', args: ['--use-angle=metal', '--mute-audio', '--enable-gpu', '--ignore-gpu-blocklist'] });
const page = await browser.newPage({ viewport: { width: 1440, height: 810 } });
await page.routeWebSocket('**', () => {}); // no Vite reloads mid-run
const log = [];
page.on('console', (m) => log.push(`[${m.type()}] ${m.text()}`));
page.on('pageerror', (e) => log.push(`[pageerror] ${e.message}`));
page.on('response', (r) => r.status() >= 400 && log.push(`[http ${r.status()}] ${r.url()}`));

/** Open the sim with the player's train at s (or at its start), wait for the models and the other trains. */
async function open(query) {
  await page.goto(`http://localhost:${port}/?${query}`);
  await page.waitForFunction(() => window.bartsim?.otherTrains, null, { timeout: 90000 });
  await page.waitForTimeout(SETTLE_MS);
}

/**
 * Move the trains' clock to the first moment (from 15:00) where `want` holds for some train, given
 * { sMain, where, train, at } with sMain the train's front beside the player's track and at the station it stands at. Returns a description.
 */
function setClockWhere(want) {
  return page.evaluate((source) => {
    const test = eval(`(${source})`); // eslint-disable-line no-eval
    const { otherTrains: other, run } = window.bartsim;
    for (let t = 54000; t < 64800; t += 0.5) {
      for (const train of other.schedule.trains) {
        const where = other.schedule.at(train, t);
        if (!where) continue;
        const sMain = other.sMainAt(where.s);
        if (test({ sMain, where, train, at: where.station === null ? null : other.track.stations[where.station].name })) {
          run.clock += t - other.clock;
          return `${train.trip.line} to ${train.trip.destination}, ${train.trip.cars} cars, front beside s ${sMain.toFixed(0)}, ${(where.v / 0.44704).toFixed(0)} mph${where.standing ? ', standing' : ''}`;
        }
      }
    }
    return 'no such moment';
  }, want.toString());
}

async function shot(name) {
  await page.waitForTimeout(1200);
  await page.screenshot({ path: `${outDir}${name}.png` });
  const nearby = await page.evaluate(() => window.bartsim.otherTrains.nearby.map((t) => `${t.line} gap ${t.gapM.toFixed(0)} m closing ${t.closingMps.toFixed(1)} m/s`));
  console.log(`${name}: nearby ${JSON.stringify(nearby)}`);
}

// Other people edit sim/src while this runs, and Vite then reloads the page: try a view again.
async function retried(what, job) {
  for (let attempt = 1; ; attempt++) {
    try {
      return await job();
    } catch (error) {
      if (attempt === 3) throw error;
      console.log(`${what}: ${error.message.split('\n')[0]}; trying again`);
    }
  }
}

/** Open at query, set the clock where `want` holds, hide the HUD and take the shot (and the outside view too). */
const view = (name, query, want, outside = false) =>
  (!only || name.includes(only)) && retried(name, async () => {
    await open(query);
    console.log(`${name}:`, await setClockWhere(want));
    await page.keyboard.press('KeyH');
    await shot(`${name}`);
    if (outside) {
      await page.keyboard.press('KeyV');
      await shot(`${name}_outside`);
    }
  });

/** A train on the move with its front `aheadM` ahead of the player's front at s. */
const meets = (s, aheadM = 130) => new Function('{ sMain, where }', `return !where.standing && Math.abs(sMain - ${s + aheadM}) < 12`);
const standsAt = (name) => new Function('{ where, at }', `return at === ${JSON.stringify(name)} && where.standLeftS > 8`);
const NORTH = 'line=red&direction=north&time=15:00';
const SOUTH = 'line=red&direction=south&time=15:00';

try {
  await view('01_aerial_el_cerrito', `${NORTH}&s=36400`, meets(36400), true);
  await view('02_freeway_macarthur', `${NORTH}&s=24700`, meets(24700), true);
  await view('03_subway_station_berkeley', `${NORTH}&s=29800`, standsAt('Downtown Berkeley'));
  await view('03_subway_double_box', `${NORTH}&s=10010`, meets(10010, 100));
  await view('04_station_del_norte', `${NORTH}&s=38020`, standsAt('El Cerrito Del Norte'));
  await view('05_station_colma', `${NORTH}&s=-5160`, standsAt('Colma'));
  // The player driving south meets the northbound trains (a southbound s is about 42406 less the northbound one).
  await view('06_south_aerial_el_cerrito', `${SOUTH}&s=6000`, meets(6000), true);
  await view('07_south_station_west_oakland', `${SOUTH}&s=22400`, standsAt('West Oakland'));
  await view('07_south_subway_powell', `${SOUTH}&s=33300`, standsAt('Powell Street'));
  await view('08_richmond_terminal', `${NORTH}&s=41600`, standsAt('Richmond'));
  await view('09_two_floors_12th_street', `${NORTH}&s=22180`, standsAt('12th Street / Oakland City Center'));
} finally {
  writeFileSync(`${outDir}console.txt`, log.join('\n'));
  await browser.close();
}
console.log(`screenshots and console.txt in ${outDir}`);

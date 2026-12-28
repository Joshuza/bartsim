// Browser check for the weight of the ride (src/ride.js): drives in manual from
// s 4250 through the tight curve before 24th St, brakes to a stand, then pulls away over
// the switch at s 5058, logging every frame what the cab view does. Also logs the handle's
// travel after a quick run of key presses.
//
//   (the dev server on 5181, or SIM_URL=... for another)
//   node scripts/ride-check.mjs        (from sim/)
//
// Writes ../data/sim_screens/ride/ride_log.csv (time, arclength, speed, acceleration, handle,
// lever, roll, pitch, heave, sway, jolts, the camera's pitch above the track ahead), a few
// screenshots there, and prints a summary: the largest lean and where, the head pitch while
// braking and after the stop, the jolts, and how long the handle took to reach its notch.
// Exits with 1 after a page error, or when the train did not get past the switch in time.
import { mkdirSync, writeFileSync } from 'node:fs';
import { chromium } from 'playwright';
import { simAddress } from './sim-address.mjs';

const outDir = new URL('../../data/sim_screens/ride/', import.meta.url).pathname;
const base = await simAddress();
const START_S = 4250;
const BRAKE_AT_S = 4560; // past the curve, short of 24th St
const SWITCH_S = 5058.5; // sections.json landmark
const DONE_S = SWITCH_S + 40;
const TIMEOUT_MS = 4 * 60 * 1000;
const deg = (rad) => (rad * 180) / Math.PI;

mkdirSync(outDir, { recursive: true });
const browser = await chromium.launch({ channel: 'chromium', args: ['--use-angle=metal', '--mute-audio', '--enable-gpu', '--ignore-gpu-blocklist'] });
try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 810 } });
  await page.routeWebSocket('**', () => {}); // no Vite reloads mid-run
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  page.on('console', (m) => m.type() === 'error' && errors.push(m.text()));
  await page.goto(`${base}?s=${START_S}&mode=manual`);
  // The run opens with the doors closing at the stop behind; then the train is the player's.
  await page.waitForFunction(() => window.bartsim?.run.phase === 'running', null, { timeout: 180000 });

  // Log every frame from inside the page.
  await page.evaluate(() => {
    const { run, ride, cameras } = window.bartsim;
    const dir = cameras.camera.position.clone();
    window.rideLog = [];
    const start = performance.now();
    const frame = () => {
      const t = run.train;
      cameras.camera.getWorldDirection(dir);
      window.rideLog.push([(performance.now() - start) / 1000, t.s, t.v, t.a, t.handle, t.lever, ride.roll, ride.pitch, ride.heave, ride.sway, ride.jolts, Math.asin(dir.y)]);
      requestAnimationFrame(frame);
    };
    requestAnimationFrame(frame);
  });
  const state = () => page.evaluate(() => ({ s: window.bartsim.run.train.s, v: window.bartsim.run.train.v, roll: window.bartsim.ride.roll }));
  const shot = (name) => page.screenshot({ path: `${outDir}${name}.png` });

  await shot('ride_01_standing');
  const pressedAt = await page.evaluate(() => performance.now());
  for (let i = 0; i < 10; i++) await page.keyboard.press('KeyW'); // Brake 5 to Power 5, as fast as keys go
  await page.waitForFunction(() => window.bartsim.run.train.lever === 5, null, { timeout: 5000 });
  const travelMs = (await page.evaluate(() => performance.now())) - pressedAt;

  const started = Date.now();
  let phase = 'power';
  let mostRoll = 0;
  for (;;) {
    const now = await state();
    if (Date.now() - started > TIMEOUT_MS || now.s > DONE_S) break;
    if (phase === 'power' && now.v > 15) {
      for (let i = 0; i < 5; i++) await page.keyboard.press('KeyS'); // coast through the curve
      phase = 'coast';
    }
    if (Math.abs(now.roll) > Math.abs(mostRoll) + 0.001 && now.s < BRAKE_AT_S) {
      mostRoll = now.roll;
      await shot('ride_02_curve_lean');
    }
    if (phase === 'coast' && now.s > BRAKE_AT_S) {
      for (let i = 0; i < 5; i++) await page.keyboard.press('KeyS'); // Brake 5
      phase = 'brake';
      await page.waitForTimeout(1500);
      await shot('ride_03_braking');
    }
    if (phase === 'brake' && now.v === 0) {
      await page.waitForTimeout(2500); // the head settles after the stop
      for (let i = 0; i < 10; i++) await page.keyboard.press('KeyW');
      phase = 'away';
    }
    if (phase === 'away' && now.s > SWITCH_S - 2 && now.s < SWITCH_S + 3) await shot('ride_04_switch');
    await page.waitForTimeout(100);
  }
  const log = await page.evaluate(() => window.rideLog);
  writeFileSync(`${outDir}ride_log.csv`, ['t,s,v,a,handle,lever,roll,pitch,heave,sway,jolts,view_pitch', ...log.map((r) => r.map((x) => (typeof x === 'number' ? +x.toFixed(5) : x)).join(','))].join('\n'));

  const lean = log.reduce((m, r) => (Math.abs(r[6]) > Math.abs(m[6]) ? r : m), log[0]);
  const braking = log.filter((r) => r[3] < -1);
  const brakePitch = braking.reduce((m, r) => Math.min(m, r[7]), 0);
  const stopIndex = log.findIndex((r, i) => i > 0 && log[i - 1][2] > 0 && r[2] === 0);
  const afterStop = stopIndex > 0 ? log.slice(stopIndex, stopIndex + 120).reduce((m, r) => Math.max(m, r[7]), -1) : null;
  const atSwitch = log.filter((r) => r[1] > SWITCH_S && r[1] < SWITCH_S + 25);
  console.log(`handle Brake 5 to Power 5 in ${travelMs.toFixed(0)} ms`);
  console.log(`largest lean ${deg(lean[6]).toFixed(2)} degrees at s ${lean[1].toFixed(0)}, ${(lean[2] * 2.23694).toFixed(0)} mph`);
  console.log(`head pitch while braking at full service: ${deg(brakePitch).toFixed(2)} degrees (down); the rock back after the stop: ${afterStop === null ? 'no stop' : deg(afterStop).toFixed(2)} degrees`);
  console.log(`over the switch: ${atSwitch.at(-1)?.[10] ?? 0} jolts, lowest heave ${(Math.min(...atSwitch.map((r) => r[8])) * 1000).toFixed(1)} mm, most sway ${(Math.max(...atSwitch.map((r) => Math.abs(r[9]))) * 1000).toFixed(1)} mm`);
  console.log(`${log.length} frames logged to ${outDir}ride_log.csv`);
  if (errors.length) console.log('page errors:\n' + errors.join('\n'));
  if (!atSwitch.length) console.log(`the train only got to s ${log.at(-1)?.[1].toFixed(0)}, so the switch at s ${SWITCH_S} was not checked`);
  if (errors.length || !atSwitch.length) process.exitCode = 1;
} finally {
  await browser.close();
}

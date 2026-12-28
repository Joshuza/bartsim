// The small line under the action line (#just-now), on the real HUD: what it says when a key does nothing.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import './hudPage.js';
import { createHud } from '../src/hud.js';
import { closeDoors, moveHandle, openDoors } from '../src/operation.js';
import { createRun, stepRun } from '../src/run.js';
import { createTrack } from '../src/track.js';
import { LINES } from '../src/ui/routes.js';
import { defaultSettings } from '../src/ui/settings.js';

const track = createTrack(JSON.parse(readFileSync(new URL('../../assets/sf/centerline_red.json', import.meta.url), 'utf8')));
const red = LINES.find((line) => line.id === 'red');
const cameras = { mode: 'cab', view: 'cab', current: 'cab', spot: null, opening: null, looked: true, project: () => null };
const STEP_S = 1 / 30;
const shown = () => document.getElementById('just-now').textContent;

/** A manual trip that has left its first station, with its HUD. */
function drive() {
  const hud = createHud(track, { route: { ...red, line: 'Red', lineColour: '#f00' }, actions: {}, driving: () => true });
  hud.begin({ first: false });
  const run = createRun(track, { operation: 'manual' });
  const settings = { ...defaultSettings(), hudLevel: 'full' };
  const go = (seconds) => {
    for (let t = 0; t < seconds; t += STEP_S) {
      stepRun(run, track, STEP_S);
      run.timeOfDayS = 54000 + run.clock;
      hud.update(run, cameras, settings);
    }
  };
  go(1);
  closeDoors(run);
  go(12);
  return { run, settings, go };
}
const power = (run) => [1, 1, 1].forEach((step) => moveHandle(run, step));

test('the same refused key pressed again later is answered again', () => {
  const { run, go } = drive();
  power(run);
  go(10);
  openDoors(run);
  go(0.5);
  assert.equal(shown(), 'Stop the train first.');
  go(10);
  assert.equal(shown(), '');
  openDoors(run);
  go(0.5);
  assert.equal(shown(), 'Stop the train first.');
});

test('words from while the HUD was off do not come up as news when it is turned on', () => {
  const { run, settings, go } = drive();
  settings.hudLevel = 'off';
  power(run);
  go(8);
  openDoors(run);
  go(60);
  settings.hudLevel = 'full';
  go(0.5);
  assert.equal(shown(), '');
});

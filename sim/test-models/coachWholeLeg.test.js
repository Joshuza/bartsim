// Checks that a newcomer in manual who only follows the action line never ends up crawling between stations.
// The player of stopCoach.test.js drives every leg from a stand at one mark to the next, both ways, with both trains
// and the speed limits on. A passing note is off the line once it has been read, as in the game.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { after, test } from 'node:test';
import { HANDLE_NOTCHES, HANDLE_TRAVEL, MPH, setTrain } from '../src/config.js';
import { limitAhead } from '../src/hud.js';
import { setOperation } from '../src/operation.js';
import { createRun, stepRun } from '../src/run.js';
import { createTrack, loadChained, reversedFront, withFilmLimits, withPlatformCodes } from '../src/track.js';
import { createPassingNotes, createSteadyLine, nextAction, slowingOf } from '../src/ui/coach.js';

const read = (url) => JSON.parse(readFileSync(new URL(`../../assets${url}`, import.meta.url), 'utf8'));
const chained = (name) => loadChained(`/sf/${name}.json`, async (url) => read(url));
const DT = 1 / 20;
const PRESS_S = 0.4; // between two presses of a key
const CRAWL_MPS = 15 * MPH;
const MAY_CRAWL_S = 20; // of one leg, pulling away included
const LOW_LIMIT_MPS = 18 * MPH + 0.1; // where the code itself is this low, slow is right
const APPROACH_M = 200; // the run in to the mark, or down to a limit as low as that
const GIVE_UP_S = 900;

/** Reads a new line for reactS, then presses its key until the line changes. */
function createPlayer(train, reactS) {
  let shown = '';
  let wait = 0;
  let nudging = false; // power is on, and the brake comes straight after it
  const notch = (by) => (train.handle = Math.max(-HANDLE_NOTCHES, Math.min(HANDLE_NOTCHES, train.handle + by)));
  return (action) => {
    const keys = (action?.parts ?? []).filter((part) => part.key).map((part) => part.key);
    const line = action ? action.parts[0].b + keys : '';
    if (line !== shown) wait = reactS;
    shown = line;
    wait -= DT;
    if (nudging) wait = Math.min(wait, PRESS_S);
    if (wait > 0) return;
    wait = PRESS_S;
    if (nudging || (keys.length === 2 && train.handle > 0)) {
      notch(-1);
      nudging = train.handle > -1;
    } else if (keys[0]) notch(keys[0] === 'W' ? 1 : -1);
  };
}

/** One leg to station i: how it ended, and how long the train crawled with nothing in its way. */
function driveLeg(track, i, reactS, passing) {
  const run = createRun(track, { limits: true });
  setOperation(run, 'manual');
  const { train } = run;
  const mark = track.stopPoint(track.stations[i]);
  const before = track.stations[i - 1];
  const from = before.reverse ? reversedFront(track.stopPoint(before), before.reverse.fold_s) : track.stopPoint(before);
  Object.assign(run, { phase: 'running', doors: 'closed', target: i });
  Object.assign(train, { leverNotchS: HANDLE_TRAVEL.notchS, s: from, v: 0, handle: 0, lever: 0, effort: 0 });
  const player = createPlayer(train, reactS);
  const steadyLine = createSteadyLine();
  let crawledS = 0;
  for (let t = 0; t < GIVE_UP_S; t += DT) {
    stepRun(run, track, DT);
    if (run.atMark) return { went: 'ok', crawledS };
    if (train.penalty) return { went: 'penalty brake', crawledS };
    if (run.results.length) return { went: run.results[0].status, crawledS };
    const toStopM = mark - train.s;
    const at = { units: 'imperial', touch: false, toStopM, stationName: '', slowingMps2: slowingOf(track, train, toStopM), ...limitAhead(track, run, 'imperial') };
    const lowLimit = run.speedCommand <= LOW_LIMIT_MPS || (at.lower?.limit <= LOW_LIMIT_MPS && at.lower.s0 - train.s < APPROACH_M);
    if (train.v < CRAWL_MPS && toStopM > APPROACH_M && !lowLimit) crawledS += DT;
    player(passing(steadyLine(nextAction(run, at), DT), run, DT));
  }
  return { went: 'never stopped', crawledS };
}

after(() => setTrain('fotf'));

for (const kind of ['fotf', 'legacy']) {
  for (const reactS of [0.5, 1.5, 2.2]) {
    test(`${kind}: a player who answers the line in ${reactS} s never crawls between stations`, async () => {
      setTrain(kind);
      const tracks = [
        createTrack(withPlatformCodes(withFilmLimits(await chained('centerline_red_millbrae'), read('/sf/speed_profile.json')))),
        createTrack(withPlatformCodes(await chained('centerline_red_toward_millbrae'))),
      ];
      const slow = [];
      const missed = [];
      let legs = 0;
      for (const track of tracks) {
        const passing = createPassingNotes(); // one trip: what was read on the first leg is not shown again
        for (let i = 1; i < track.stations.length; i += 1) {
          if (track.stations[i].reverse) continue; // SFO is left the other way, after a change of ends
          const { went, crawledS } = driveLeg(track, i, reactS, passing);
          legs += 1;
          if (crawledS > MAY_CRAWL_S) slow.push(`${track.stations[i].name} ${crawledS.toFixed(0)} s`);
          if (went !== 'ok') missed.push(`${track.stations[i].name}: ${went}`);
        }
      }
      assert.deepEqual(slow, [], `crawled: ${slow.join(', ')}; missed: ${missed.join(', ')}`);
      assert.ok(missed.length <= legs * 0.05, `${missed.length} of ${legs}: ${missed.join(', ')}`);
    });
  }
}

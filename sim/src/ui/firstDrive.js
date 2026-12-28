// A player's very first drive: short prompts in the place of the action line, one at a time, each with
// its key. At the first station: drag to look round, change the view, and close the doors when ready to go,
// each row gone once done. Then power to leave, and the doors at the first stop. Braking has no prompt
// here: one came right after power, so a player who did as told stopped a train that had barely moved. The action line
// asks for the brake where it is needed, with the notch and the reason. Semi-automatic has no prompt for power either:
// the train leaves and drives itself once the doors are shut.
// A prompt goes the moment the player does it, whichever key or button did it, and driving on
// without it skips it. After them, with the train on its way and nothing else to do, the same line points out
// the horn and the menu, in every operation. hud.js shows them, and ui/hintExit.js moves the used ones away; they never come back (settings.js seenIntro).
import { HANDLE_NOTCHES } from '../config.js';
import { info, NEW_ROW, turn } from './coach.js';

const PROMPT_S = 7; // on the move, power stays this long at most
const MOVING_MPS = 0.5;
const INVITE_S = 6; // each invitation on the way
const SETTLE_S = 3; // under way before the first, and between two

// What to try while the doors stand open, and how it shows that the player has.
const AT_THE_PLATFORM = [
  { control: 'look', words: 'to look around', taken: (seen) => seen.looked },
  { control: 'nextView', words: 'to change the view', taken: (seen, start) => seen.view !== start.view },
];
const ON_THE_WAY = [
  { control: 'horn', words: 'for the horn' },
  { control: 'pause', words: 'for the menu and all the controls' },
];

/** At the first platform: what is still to try, a row each, and last how the ride begins. */
function createWelcome(done) {
  let left = AT_THE_PLATFORM;
  let start = null;
  return (run, key, seen) => {
    if (!run.held || run.doors !== 'open') {
      if (start && run.doors === 'closing') done.add('close');
      return null;
    }
    start ??= seen;
    if (seen) {
      left = left.filter(({ control, taken }) => {
        if (taken(seen, start)) done.add(control);
        return !done.has(control);
      });
    }
    const rows = left.flatMap(({ control, words }) => [key(control), words, NEW_ROW]);
    const controls = left.map(({ control }) => control);
    if (run.canCloseDoors) return { ...turn(...rows, key('close'), 'when you are ready to go'), controls: [...controls, 'close'] };
    return { ...info(...rows, 'The train leaves on its own.'), controls: [...controls, null] }; // in automatic it closes the doors itself
  };
}

/** The invitations, one at a time, each once: called every frame, with free: false while the line has something to ask. */
function createInvitations(done) {
  let left = [...ON_THE_WAY];
  let shownS = -SETTLE_S;
  return (run, dt, key, seen) => {
    if (!left.length || !seen?.free || run.phase !== 'running' || run.atMark || run.train.v < MOVING_MPS) return null;
    shownS += dt;
    if (shownS > INVITE_S || (shownS >= 0 && done.has(left[0].control))) {
      left.shift();
      shownS = -SETTLE_S;
    }
    left = left.filter(({ control }) => !done.has(control)); // used before its turn came
    if (shownS < 0 || !left.length) return null;
    const [{ control, words }] = left;
    return { ...info(key(control), words), controls: [control] };
  };
}

/**
 * @returns {(run: object, dt: number, key: (control: string) => {key: string}, seen?: {free: boolean, looked: boolean, view: string}) => object | null}
 *   seen: free while the action line only tells; looked and view as cameras.js has them;
 *   the prompt to show now, as a line of ui/coach.js, or null; controls: what each of its rows is about; lever: true
 *   when it is about the throttle lever. On the function itself, done: the controls the player has used so far, and
 *   used(control) to tell of one this file cannot see, the horn and the menu
 */
export function createFirstDrive() {
  const done = new Set();
  let powered = false; // the player has given power, or drove on without the prompt
  let shownS = 0;
  let before = 0; // where the handle was last frame, or would be for what the train was doing by itself
  let over = false;
  const invite = createInvitations(done);
  const welcome = createWelcome(done);

  const prompt = (run, dt, key, seen) => welcome(run, key, seen) ?? drivingPrompt(run, dt, key) ?? invite(run, dt, key, seen);
  return Object.assign(prompt, { done, used: (control) => done.add(control) });

  function drivingPrompt(run, dt, key) {
    const { train } = run;
    const player = run.mode === 'manual';
    const notch = player ? train.handle : Math.round(train.effort * HANDLE_NOTCHES); // as operation.js setOperation hands it over
    const held = Boolean(run.held); // at the first station, until the train leaves it
    if (run.phase === 'running') {
      if (train.v > MOVING_MPS) shownS += dt;
      // On the handle with power on already counts.
      if (player && notch > 0 && notch >= before) done.add('power');
      powered ||= shownS > PROMPT_S || done.has('power');
    }
    before = notch;
    over ||= run.results.length > 0; // the first stop is made, or missed
    if (over || run.operation === 'auto' || (run.phase !== 'running' && !held)) return null;
    if (run.atMark && run.canOpenDoors) {
      done.add('open'); // this one only goes as the doors open
      return { ...turn({ b: 'Open the doors' }, key('open')), controls: ['open'] };
    }
    if (run.operation === 'semi' || run.doors !== 'closed') return null;
    return powered ? null : { ...turn({ b: 'Power' }, key('power')), controls: ['power'], lever: true };
  }
}

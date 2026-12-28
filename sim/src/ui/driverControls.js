// The operator's controls in the HUD: the switch in the instruments with the three modes, the one in
// force lit, and the doors panel over the instruments. The switch is the whole answer to "who is
// driving": it moves to Manual by itself when the player moves the lever, and one click on Semi gives the
// train back. T goes along it.
//
// BART trains run under automatic train operation, which also stops on the mark and opens the doors, and the
// operator closes them at each platform. Semi-automatic is that: the
// train drives itself between stations and opens the doors, the player closes them, and the train leaves once they
// are shut. In manual the player drives and opens and closes the doors too; in automatic the train does
// everything.
//
// The buttons call the same actions as the keys (game.js), which go to sim/src/operation.js
// (openDoors, closeDoors, setOperation); operation.js decides what is allowed,
// and this file only shows the run's own answers (run.canOpenDoors, run.canCloseDoors). The
// button that is the next step (Open on the mark, Close once the dwell is up) is lit in BART blue.
// controlsState is plain arithmetic on the run, so node tests
// it (test/hud.test.js). Writes only the #drive-mode and #doors-panel elements in index.html.
import { platformSideAt } from '../doors.js';
import { dwellLeftS, dwellShare, hasTaken } from '../operation.js';
import { setData, setText, setVar } from './dom.js';
import { BINDINGS } from './input.js';

const DOOR_WORDS = { closed: 'Closed', opening: 'Opening', open: 'Open', closing: 'Closing' };

/**
 * What the controls show, from the run.
 * @param {object} run from createRun
 * @param {object | undefined} station the station the train stands at, if any
 * @param {object} [ahead] the next stop, while running to it
 * @param {boolean} [arriving] the train is coming in to it
 */
export function controlsState(run, station, ahead, arriving = false) {
  const doors = DOOR_WORDS[run.doors] ? run.doors : 'closed';
  const at = platformSideAt(station, run.train?.s);
  const side = at && at !== 'both' ? at : null;
  return {
    operation: run.operation ?? 'manual',
    doors,
    doorsWord: DOOR_WORDS[doors],
    side: doors === 'closed' || !side ? '' : `${side[0].toUpperCase()}${side.slice(1)} side`,
    canOpen: Boolean(run.canOpenDoors || run.canReopenDoors),
    canClose: Boolean(run.canCloseDoors),
    note: note(run, doors, ahead, arriving),
    next: nextStep(run, doors),
  };
}

/**
 * The line under the door buttons: the dwell left while the doors are open, what happens next,
 * or between stations which side the next platform is on, as an operator checks before the stop.
 */
function note(run, doors, ahead, arriving) {
  const left = dwellLeftS(run);
  if (run.phase === 'dwell' && doors === 'open' && run.operation !== 'auto') return left > 0 ? `${left} s of dwell left` : 'Close the doors to leave';
  const manual = run.operation === 'manual'; // the train waits for the player's power, as the coach says (ui/coach.js)
  if (doors === 'closed' && manual && run.canReopenDoors) return 'Doors closed. Power when ready';
  if (doors === 'closing') return manual ? 'Power available once they are closed' : 'The train leaves once the doors are shut';
  if (run.phase === 'doors_closing') return 'Doors closed. The train is about to leave';
  const side = ahead?.platform_side;
  if (run.phase === 'running' && !run.atMark && side) return `${arriving ? 'Platform' : 'Next platform'} on ${side === 'both' ? 'both sides' : `the ${side}`}`;
  return '';
}

/**
 * The button that is the player's next step, lit as the panel's one primary button: Open on
 * the mark, Close once the dwell is up. null when there is nothing to do yet, or in automatic.
 */
function nextStep(run, doors) {
  if (run.operation === 'auto') return null;
  if (run.canOpenDoors && run.atMark) return 'open';
  const dwellUp = dwellLeftS(run) === 0;
  if (run.canCloseDoors && run.phase === 'dwell' && doors === 'open' && dwellUp) return 'close';
  return null;
}

/** The first key bound to an action in ui/input.js, for a button's key cap, or ''. */
function keyFor(action) {
  return BINDINGS.find((binding) => binding.action === action)?.keyNames[0] ?? '';
}

/**
 * @param {{openDoors: Function, closeDoors: Function, setOperation: (operation: string) => void}} actions
 *   from game.js; they call sim/src/operation.js
 * @param {() => boolean} driving true while the train takes input (not paused, not in a menu)
 */
export function createDriverControls(actions, driving) {
  const $ = (id) => document.getElementById(id);
  const modes = [...$('drive-mode').querySelectorAll('button')];
  const open = $('doors-open');
  const close = $('doors-close');
  let shownOperation = null;
  let taken = false; // the player has the throttle on this leg: a click on the mode that shows gives it back

  // The key on each button comes from the bindings, so a key changed in ui/input.js shows here.
  for (const [button, action] of [
    [open, 'openDoors'],
    [close, 'closeDoors'],
    [$('drive-mode'), 'toggleMode'],
  ]) setText(button.querySelector('kbd'), keyFor(action));

  const act = (fn) => () => driving() && fn();
  open.addEventListener('click', act(() => actions.openDoors()));
  close.addEventListener('click', act(() => actions.closeDoors()));
  for (const button of modes) button.addEventListener('click', act(() => (button.dataset.operation !== shownOperation || taken) && actions.setOperation(button.dataset.operation)));

  return {
    /** Show the run's state on the controls. */
    update(run, station, ahead, arriving) {
      const state = controlsState(run, station, ahead, arriving);
      taken = hasTaken(run);
      if (state.operation !== shownOperation) {
        shownOperation = state.operation;
        for (const button of modes) button.setAttribute('aria-pressed', String(button.dataset.operation === state.operation));
      }
      setText($('doors-state'), state.doorsWord);
      setText($('doors-side'), state.side);
      setData($('doors-panel'), 'doors', state.doors);
      open.disabled = !state.canOpen;
      close.disabled = !state.canClose;
      open.classList.toggle('primary', state.next === 'open');
      close.classList.toggle('primary', state.next === 'close');
      setText($('doors-note'), state.note);
      setVar($('dwell-bar'), '--left', dwellShare(run).toFixed(3));
    },
  };
}

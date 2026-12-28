// The in-game HUD: strips of plain HTML and CSS at the edges of the 3D view, dark at the edge and
// faded toward the picture, as modern train simulators draw theirs (DESIGN.md). Nothing here is 3D.
//   top left            the next stop: its name, then on one row how far and how long; that row
//                       opens the timetable under it. Nothing judges the train against it.
//                       Under the sign the action line: what to do next, and in small type what has
//                       just happened (ui/coach.js)
//   top right           the map, View, Menu and Help buttons, and the line map (ui/minimap.js)
//   bottom left         one column: the doors (ui/driverControls.js); the speed; the limit, and the
//                       next lower one with how far off it is; the throttle lever, with the handle's
//                       notch and what the train is doing in words; and who drives. The stop gauge
//                       joins them for the last stretch to the mark
// The bottom right and the middle of the console stay empty, so the cab's own displays are in view. The Line map button hides the
// map. Settings > HUD, or H, steps the HUD through Full, Off (the buttons at the top right only) and None.
// On a player's first drive, prompts take the action line's place (ui/firstDrive.js) and slide away once used (ui/hintExit.js).
// Every item explains itself when focused with Tab, and ? names them all (ui/hudHelp.js).
// Reads the run each frame and writes an element only when what it shows has changed
// (ui/dom.js). The elements are in index.html and the look is in hud.css.
import { CAB, HANDLE_NOTCHES, STOP } from './config.js';
import { speedCode } from './track.js';
import { leverNotch } from './train.js';
import { brakeAdvice, BRAKE_ADVICE_REACTION_S, createPassingNotes, createSteadyLine, keyCap, newsMessage, nextAction, OVER_MPS, slowingOf, stopsInM } from './ui/coach.js';
import { setData, setHidden, setText, setVar } from './ui/dom.js';
import { createDriverControls } from './ui/driverControls.js';
import { notchAtPoint } from './ui/lever.js';
import { createHudFit } from './ui/hudFit.js';
import { createFirstDrive } from './ui/firstDrive.js';
import { askedOf, createActionLine, createNews } from './ui/hintExit.js';
import { createHudHelp } from './ui/hudHelp.js';
import { otherTrainSpans, shortName } from './ui/mapGeometry.js';
import { createMapWords } from './ui/mapWords.js';
import { createMinimap } from './ui/minimap.js';
import { slowPlace } from './ui/slowPlaces.js';
import { formatTimeOfDay, runTimetable, secondsToMark, stationsAhead } from './ui/timetable.js';
import { createTrackAhead } from './ui/trackAhead.js';
import { wantedHudScale } from './ui/settings.js';
import { clock, distanceIn, preciseDistanceIn, roundDistanceIn, speedIn, stopDistanceIn, timeToGo } from './ui/units.js';

const $ = (id) => document.getElementById(id);
const MARKER_RANGE_M = 600; // the STOP label shows from this far out
const LOW_MARK_RANGE_M = 150; // without track labels, the low stop mark shows this close (the stop gauge's range)
const TAG_IN_BY_RISE = 0.05; // the train's tag fades in over the first of the way up and over, from 300 to about 350 m off
const STOPS_SHOWN_FROM_MPS = 0.5; // slower than this the outline on the gauge would only tremble under the train
const GAUGE_RANGE_M = 150; // the stop gauge's scale reaches this far before the mark
const MESSAGE_S = 6; // what has just happened stays under the action line this long

const LIMIT_NEWS_M = 1609.344; // a lower limit further off than a mile is not news yet
const OTHER_TRAINS_EVERY_S = 0.25; // the timetable is asked where the other trains are this often
const TIMETABLE_ROWS = 3; // the next stations listed with their times
const ETA_EVERY_S = 0.5; // the time to the stop is worked out this often
const ETA_STEP_S = 5; // and shown to the nearest 5 s until the last half minute

/**
 * The HUD during the opening move (views/opening.js), for hud.css: 'move' hides it while the camera is on
 * its way into the cab, and it fades in once the camera is there; 'none' otherwise.
 * @param {{opening: number | null}} cameras
 */
export function hudInOpening({ opening }) {
  return opening === null ? 'none' : 'move';
}

/** How much of the "Front of train" tag shows: from high up, where the train is a thin line, all of it. With Track labels on, everywhere out of the cab. */
export function trainTagShare({ mode, rise }, labels) {
  if (mode !== 'outside') return 0;
  return labels ? 1 : Math.min(rise / TAG_IN_BY_RISE, 1);
}

function pin(element, spot) {
  setHidden(element, !spot);
  // A tag stands on a stem above its point; the low mark sits centred on it.
  const lift = element.classList.contains('low') ? '-50%' : 'calc(-100% - 14px)';
  if (spot) element.style.transform = `translate(${spot.x}px, ${spot.y}px) translate(-50%, ${lift})`;
}

/**
 * Where a distance from the mark sits on the gauge, from -1 (far short) through 0
 * (on the mark) to 1 (far past). Logarithmic, so the last few metres, where the
 * stop is won or lost, take most of the scale.
 */
export function gaugePosition(errorM) {
  const scale = (m) => Math.log1p(Math.abs(m) / 2) / Math.log1p(GAUGE_RANGE_M / 2);
  return Math.sign(errorM) * Math.min(1, scale(errorM));
}

/**
 * True when the cab speed command is in force: with speed limits on, and whenever automatic
 * train operation guards the train (semi-automatic and automatic operation, operation.js).
 */
export function commandInForce(run) {
  return run.limits || run.operation !== 'manual' || Boolean(run.endInForce); // the end of the track is always in force
}

// The automatic operation's state changes word only once the new one has held this long, so a
// tenth of a second of "Braking" between two "Coasting"s never shows. A stop and a hold
// show at once: they matter the moment they start.
const ATO_LABEL_HOLD_S = 0.5;
const ATO_LABEL_AT_ONCE = new Set(['Station stop', 'Holding']);

/**
 * A label that changes only once a new value has held for holdS seconds, or at once for the
 * values in atOnce. Returns a function of (wanted, dt) giving the label to show.
 * @param {number} holdS
 * @param {Set<string>} atOnce
 */
export function steadyLabel(holdS = ATO_LABEL_HOLD_S, atOnce = ATO_LABEL_AT_ONCE) {
  let shown = null;
  let pending = null;
  let heldS = 0;
  return (wanted, dt) => {
    if (shown === null || wanted === shown || atOnce.has(wanted)) {
      shown = wanted;
      pending = null;
      return shown;
    }
    if (wanted !== pending) {
      pending = wanted;
      heldS = 0;
    }
    heldS += dt;
    if (heldS >= holdS) {
      shown = wanted;
      pending = null;
    }
    return shown;
  };
}

/**
 * The words under the speed limit: why it is so low, for how long and what comes after,
 * what it drops to next, or that nothing holds the train to it. Near the end of the track the limit runs down to a hair above 0, so the line
 * goes by the run's own flag and not by the figure.
 */
export function limitNote(run, lower, units, slow = null) {
  if (run.endInForce) return 'End of track ahead';
  if (slow && commandInForce(run)) return `${slow.name}\n${roundDistanceIn(units, slow.leftM)}, then ${speedIn(units, slow.next).value}`;
  const aheadM = lower ? lower.s0 - run.train.s : Infinity;
  if (aheadM < LIMIT_NEWS_M) return `${lower.words} in ${roundDistanceIn(units, aheadM)}`;
  return commandInForce(run) ? '' : 'Advice only';
}

/** The handle in words: "Power 3", "Coast", "Brake 2". */
export function notchWords(handle) {
  return handle > 0 ? `Power ${handle}` : handle < 0 ? `Brake ${-handle}` : 'Coast';
}

/**
 * What the train is doing, in a word or two: "Power 60%", "Coasting", "Brake 40%", "Holding"
 * (standing on the brake), "Stopped", or the penalty or emergency brake once it has acted. To the
 * nearest 5%, so the figure can be read; the lever's bar beside it shows the rest, and how the brake splits
 * into electric and friction.
 */
export function effortWords({ v, effort, brakeElectric, brakeFriction, penalty, emergency }) {
  const pct = (share) => Math.max(5, Math.round(share * 20) * 5);
  const brake = brakeElectric + brakeFriction;
  if (emergency) return 'Emergency brake';
  if (penalty) return 'Penalty brake';
  if (effort > 0.005) return `Power ${pct(effort)}%`;
  if (v === 0) return brake > 0.005 ? 'Holding' : 'Stopped';
  return brake < 0.005 ? 'Coasting' : `Brake ${pct(brake)}%`;
}

/**
 * The next lower speed limit ahead, with its figure in the player's units, and the braking that
 * slowing for it would take (m/s²) once the driver has had time to react.
 */
export function limitAhead(track, run, units) {
  const { train } = run;
  const next = track.nextLowerLimit(train.s);
  if (!next || speedCode(next.limit) >= run.speedCommand) return { lower: null, brakeNeeded: 0 };
  const limit = speedCode(next.limit);
  const room = next.s0 - train.s - train.v * BRAKE_ADVICE_REACTION_S;
  const needed = room > 0 ? (train.v ** 2 - limit ** 2) / (2 * room) : Infinity;
  return { lower: { s0: next.s0, limit, words: String(speedIn(units, limit).value) }, brakeNeeded: train.v > limit + OVER_MPS ? needed : 0 };
}

/**
 * @param {object} track from createTrack
 * @param {{route: {id: string, line: string, lineColour: string}, actions: Record<string, Function>, driving: () => boolean}} options
 *   route: from ui/routes.js; actions: what the keys do (game.js), which the HUD's buttons call too
 */
export function createHud(track, { route, actions, driving }) {
  document.documentElement.style.setProperty('--route-colour', route.lineColour);
  const map = createMinimap($('route-map'), track, route.id);
  const words = createMapWords($('route-map'), track.stations);
  const trackAhead = createTrackAhead($('track-ahead'), track);
  const controls = createDriverControls(actions, driving);
  const table = runTimetable(track);
  const fit = createHudFit();
  const steadyLine = createSteadyLine();
  const passing = createPassingNotes();

  // The timetable's rows: station and BART's time there. The first row names them: BART's timetable, there to read
  // and never a time the player must keep.
  const [head, ...rows] = Array.from({ length: TIMETABLE_ROWS + 1 }, () => {
    const cells = ['name', 'due'].map((name) => Object.assign(document.createElement('span'), { className: name }));
    const row = document.createElement('li');
    row.append(...cells);
    $('timetable-rows').append(row);
    return { row, name: cells[0], due: cells[1] };
  });

  head.row.className = 'head';
  setText(head.name, 'BART timetable');

  // Gauge ticks: the mark, the stop tolerance either side, and a few distances out.
  for (const m of [-100, -50, -25, -10, -STOP.toleranceM, 0, STOP.toleranceM, 10]) {
    const tick = Object.assign(document.createElement('i'), { className: m === 0 ? 'mark' : '' });
    tick.style.setProperty('--at', String(gaugePosition(m)));
    $('gauge-scale').append(tick);
  }
  $('gauge-tolerance').style.setProperty('--from', String(gaugePosition(-STOP.toleranceM)));
  $('gauge-tolerance').style.setProperty('--to', String(gaugePosition(STOP.toleranceM)));

  // The buttons on the top right call the same actions as the keys.
  $('bar-menu').addEventListener('click', () => actions.pause());
  // The view's dropdown. Once a view is picked the keys go back to the drive, so W, S or an arrow never
  // picks another view by mistake.
  $('bar-view').addEventListener('change', (event) => {
    if (driving()) actions.chooseView(event.target.value);
    event.target.blur();
  });
  $('hud-bar').hidden = false;

  // The whole next-stop sign opens and closes the timetable, not only its second row: a click on the name
  // went through to the view.
  $('next').addEventListener('click', (event) => {
    if (!event.target.closest('summary') && driving()) $('timetable').open = !$('timetable').open;
  });

  // The lever takes a click and a drag: the notch under the pointer, through the same steps as W and S, so
  // the keys and the lever always agree.
  let leverTrain = null; // the run's train, from update
  function leverTo(event) {
    if (!leverTrain || !driving()) return;
    const box = $('lever').getBoundingClientRect();
    const notch = notchAtPoint(event.clientY - box.top, box.height);
    for (let step = 0; step < 2 * HANDLE_NOTCHES && leverTrain.handle !== notch; step++) {
      const was = leverTrain.handle;
      actions[notch > leverTrain.handle ? 'powerUp' : 'brakeUp']();
      if (leverTrain.handle === was) return; // the run would not move it (operation.js moveHandle)
    }
  }
  $('lever').addEventListener('pointerdown', (event) => {
    if (event.button !== 0) return;
    $('lever').setPointerCapture(event.pointerId);
    leverTo(event);
  });
  $('lever').addEventListener('pointermove', (event) => {
    if ($('lever').hasPointerCapture(event.pointerId)) leverTo(event);
  });

  $('bar-help').addEventListener('click', () => driving() && actions.toggleLegend());
  const help = createHudHelp();

  const actionLine = createActionLine($('action'));
  const showNews = createNews($('just-now'));
  const handsOn = createHandsOn();
  let firstDrive = null; // the prompts of a player's first drive (ui/firstDrive.js)
  let opening = 'none'; // hudInOpening's answer
  let shownLevel = null; // the HUD level last frame, so the note on how to get it back shows again on a change
  let begun = false; // the panels wait for the drive, so a first one never shows some and takes them away

  let shownMessage = '';
  let shownAction = '';
  let shownHints = false; // the line on show is a first drive's, with its own record of what the player has done
  let messageAge = 0;
  let shownRefusals = 0;
  const atoLabel = steadyLabel(); // the ATO state, steadied (steadyLabel)
  let etaAge = Infinity;
  let lastClock = 0;
  let spans = []; // the trains on the other track, for the map and the track-ahead view
  let spansAge = Infinity;

  /**
   * The speed, the speed limit (the cab speed command) and under it the next lower one, once it is
   * near enough to matter. A rise ahead asks nothing of the driver, so it is not shown.
   * Returns the lower limit and the braking slowing for it would take (m/s²), for the action line.
   */
  function updateSpeed(run, units) {
    const { train } = run;
    const speed = speedIn(units, train.v);
    setText($('speed'), String(speed.value));
    setText($('speed-unit'), speed.unit);
    $('cluster').classList.toggle('metric', units === 'metric');
    $('cluster').classList.toggle('over', run.overspeed);
    // The limit is in force with limits on, and always when the train drives itself. In manual
    // with limits off it still shows, as an outline, for advice.
    const inForce = commandInForce(run);
    $('cluster').classList.toggle('commanded', inForce);
    setText($('limit'), String(speedIn(units, run.speedCommand).value));

    const { lower, brakeNeeded } = limitAhead(track, run, units);
    setText($('next-limit'), limitNote(run, lower, units, slowPlace(track, train.s)));
    $('next-limit').classList.toggle('brake', brakeNeeded > brakeAdvice());
    return { lower, brakeNeeded };
  }

  /**
   * The throttle: the lever stands where the handle is, the bar behind it grows to what the motors
   * and the brakes give, and beside it are the handle's notch and the same effort in words. While
   * the train drives itself the lever follows what the train asks for, dimmed. The handle moves
   * without a click.
   */
  function updateTrain(run, dt) {
    const { train } = run;
    const notch = leverNotch(train);
    const automatic = run.mode === 'auto';
    $('effort').classList.toggle('alarm', train.emergency || train.penalty);
    $('effort').classList.toggle('automatic', automatic);
    const lever = $('lever');
    const brake = Math.min(1, train.brakeElectric + train.brakeFriction);
    setVar(lever, '--power', Math.max(0, train.effort).toFixed(2));
    setVar(lever, '--electric', train.brakeElectric.toFixed(2));
    // In an emergency the friction brakes are full on beside the electric ones: the bar ends at full braking.
    setVar(lever, '--friction', Math.min(train.brakeFriction, 1 - train.brakeElectric).toFixed(2));
    setVar(lever, '--handle', (automatic ? Math.max(0, train.effort) - brake : notch / HANDLE_NOTCHES).toFixed(2));
    const handle = automatic ? atoLabel(run.ato.state, dt) : notchWords(notch);
    const effort = effortWords(train);
    setText($('handle-text'), handle);
    setText($('effort-text'), effort === handle ? '' : effort); // never the same word twice
  }

  /** The next stop sign; returns the next stop's name. While the doors are open, run.target is already the next stop. */
  function updateSign(run, units, toStop, dt) {
    const finished = run.phase === 'finished';
    const last = track.stations.length - 1;
    const station = track.stations[Math.min(run.target, last)];
    const here = track.stations[run.target - 1];
    const running = run.phase === 'running';
    // Inside the stop gauge's range the gauge has the distance, and the sign says only where.
    const arriving = running && toStop <= GAUGE_RANGE_M;
    setText($('next-label'), finished ? 'Last stop' : !running || run.atMark ? 'At the platform' : arriving ? 'Arriving' : 'Next stop');
    setData($('next'), 'ahead', String(running && !run.atMark && !arriving)); // the distance says it is the next stop, so hud.css drops the words
    setText($('next-name'), shortName(running ? station.name : here.name));
    setText($('next-distance'), running && !arriving ? distanceIn(units, toStop) : '');
    etaAge += dt;
    if (etaAge >= ETA_EVERY_S) {
      etaAge = 0;
      const eta = running ? secondsToMark(run, track) : 0;
      const step = eta > 30 ? ETA_STEP_S : 1;
      setText($('next-time'), running && !arriving ? timeToGo(Math.round(eta / step) * step) : '');
    }

    const tripS = finished ? (run.endedS ?? run.clock) : run.clock; // the trip ends as the train stops
    setText($('leg'), clock(running ? run.clock - run.leftAtS : tripS));
    setText($('leg-caption'), running ? 'Since the last stop' : 'Trip so far'); // what the stopwatch counts
    return shortName(station.name);
  }

  /** What has just happened, and for how long: also while the HUD is off, so old words are not news when it comes back. */
  function hearMessage(run, units, dt) {
    const message = newsMessage(inUnits(run.message, units));
    const refusals = run.refusals ?? 0; // the same key refused again says so again
    if (message !== shownMessage || refusals !== shownRefusals) messageAge = 0;
    shownMessage = message;
    shownRefusals = refusals;
    messageAge += dt;
  }

  /**
   * The action line (ui/coach.js): what to do next, and under it in small type what has just happened, for a
   * few seconds. With nothing to do it empties once the note has been read (createPassingNotes).
   * On a first drive its prompts come first, and an alarm before
   * them. Rebuilt only when it changes.
   */
  function updateAction(run, cameras, units, dt, at) {
    showNews(messageAge < MESSAGE_S ? shownMessage : '');
    handsOn.watch(run);

    const next = steadyLine(nextAction(run, at), dt);
    if (!driving() && shownAction?.includes('"controls":["pause"]')) firstDrive?.used('pause'); // the menu is open
    const prompt = firstDrive?.(run, dt, (control) => keyCap(control, at.touch, at.pad), { free: next.tone === 'info', looked: cameras.looked, view: cameras.current });
    const action = (next.tone !== 'alarm' && prompt) || passing(next, run, dt);
    const key = JSON.stringify(action);
    if (key === shownAction) return;
    shownAction = key;
    setData($('effort'), 'prompt', String(Boolean(action && action === prompt && prompt.lever))); // a first drive points at the lever too
    actionLine.show(action || null, shownHints ? firstDrive?.done : handsOn.since); // before the line is hidden: a leaving hint is measured where it stood
    shownHints = Boolean(action?.controls);
    handsOn.asked(askedOf(action));
    setHidden($('action'), !action);
    if (action) setData($('message'), 'tone', action.tone); // after: a leaving hint is measured in its own weight
  }

  /**
   * The stop gauge, for the last GAUGE_RANGE_M to the mark and while the train stands: running,
   * the front against the mark, and by hand where the brake will stop it; standing, how the stop here ended.
   */
  function updateGauge(run, units, toStop, slowingMps2) {
    const running = run.phase === 'running';
    const result = running ? null : run.results.at(-1);
    const justStopped = Boolean(result && result.status !== 'ran_through');
    const shown = running ? toStop <= GAUGE_RANGE_M : justStopped;
    setData($('stop-gauge'), 'near', String(shown)); // hud.css folds it away otherwise
    if (!shown) return;
    const error = running ? -toStop : result.errorM; // positive is past the mark
    const within = Math.abs(error) <= STOP.toleranceM;
    setVar($('gauge-train'), '--at', gaugePosition(error).toFixed(3));
    // Driving by hand with the brake on: where the train would stop if it stayed as it is.
    const stopsM = running && run.operation === 'manual' && run.train.v > STOPS_SHOWN_FROM_MPS ? stopsInM(run.train, slowingMps2) : Infinity;
    setData($('stop-gauge'), 'stops', String(stopsM < Infinity));
    if (stopsM < Infinity) setVar($('gauge-stops'), '--at', gaugePosition(stopsM - toStop).toFixed(3));
    setData($('stop-gauge'), 'state', within ? 'good' : error > 0 ? 'past' : 'short');
    const onMark = Math.abs(error) < 0.05;
    setText($('gauge-readout'), onMark ? 'On the mark' : stopDistanceIn(units, error));
    let words = onMark ? '' : error < 0 ? 'to go' : 'past';
    if (justStopped && result.status !== 'ok') words = 'overshot';
    else if (justStopped && !onMark) words = error < 0 ? 'short' : 'past';
    setText($('gauge-words'), words);
  }

  /** The time of day, and the next stations with BART's time at each. */
  function updateTimetable(run, settings) {
    const { units } = settings;
    const now = run.timeOfDayS; // the time of day, which game.js sets each frame and the cab screens show too
    const offset = now - run.clock; // the time of day when the run's clock read 0
    setText($('time-of-day'), formatTimeOfDay(now, units));
    const ahead = stationsAhead(run, table, TIMETABLE_ROWS);
    const hm = (s) => (s == null ? '' : formatTimeOfDay(offset + s, units).replace(/ [ap]m$/, ''));
    rows.forEach((row, i) => {
      const station = ahead[i];
      setHidden(row.row, !station);
      if (!station) return;
      setText(row.name, shortName(station.name));
      setText(row.due, hm(station.dueS));
    });
  }

  /**
   * Changing ends at a reversal (run.js endChange): while the view glides to the other cab
   * (cameras.js), a caption near the bottom fades in over the first sixth and out over the last.
   */
  function updateChangeEnds(run) {
    const change = run.endChange;
    const element = $('change-ends');
    const shown = change ? Math.max(0, Math.min(1, (6 * Math.min(STOP.changeEndsS - change.leftS, change.leftS)) / STOP.changeEndsS)) : 0;
    setVar(element, '--shown', shown.toFixed(3));
    setText(element.firstElementChild, change ? `Changing ends at ${shortName(change.station.name)}` : '');
  }

  /**
   * Labels pinned to track points, with Track labels on: the stopping mark, and the train in the
   * outside view. From high over the city the train has its label either way. Off, a driver on the handle still gets a small mark low on the track at the
   * stop, which never covers the view ahead.
   */
  function updatePins(run, cameras, { trackLabels: labels, units }, station, toStop) {
    const { train } = run;
    const running = run.phase === 'running' && toStop > 0;
    const showStop = labels ? running && toStop < MARKER_RANGE_M : running && run.mode === 'manual' && toStop < LOW_MARK_RANGE_M;
    $('marker').classList.toggle('low', !labels);
    setText($('marker'), labels ? `Stop ${stopDistanceIn(units, toStop)}` : '');
    pin($('marker'), showStop ? cameras.project(track.stopPoint(station), labels ? 0.3 : 0) : null);
    const tag = trainTagShare(cameras, labels);
    setVar($('train-label'), 'opacity', tag.toFixed(2));
    pin($('train-label'), tag ? cameras.project(train.s, CAB.eyeHeightM) : null);
  }

  /** How much of the HUD shows, and whether the line map is part of it. */
  function updateLevel(settings) {
    // Settings > HUD, or H: Full, Off, which leaves the buttons, or None, which leaves nothing. Each looks
    // different at any moment, so H always does something.
    // Esc still opens the menu. Off and None say for a few seconds how to get the HUD back, then fade (hudButtons.css).
    const level = settings.hudLevel;
    const bare = level === 'off' || level === 'none';
    setData($('hud'), 'level', level);
    setHidden($('hud'), bare || !begun);
    setHidden($('hud-bar'), level === 'none');
    setHidden($('hud-off'), !bare || !begun);
    // A note the player must act on, such as Try again while the train waits, shows at every level: with the HUD off it
    // stands by itself at the top left.
    const noticeHome = bare && begun ? document.body : $('top-left');
    if ($('notice').parentElement !== noticeHome) noticeHome.append($('notice'));
    if (bare && level !== shownLevel) {
      setText($('hud-off-what'), level === 'none' ? 'Nothing on screen.' : 'HUD off.');
      setText($('hud-off-next'), level === 'none' ? 'turns the HUD on.' : 'hides the buttons too.'); // what the next press does
      // the few seconds again, from Off to None
      for (const fade of $('hud-off').getAnimations()) {
        fade.cancel();
        fade.play();
      }
    }
    shownLevel = level;
    if ($('hud').dataset.map !== (settings.showLineMap ? 'on' : 'off')) $('hud').dataset.map = settings.showLineMap ? 'on' : 'off';
    // The BART map button sits on the line map's corner while it shows, and in the bar when it does not.
    const button = $('bar-network-map');
    const onMap = settings.showLineMap && level !== 'off' && begun;
    if (button && onMap !== (button.parentElement === $('map-corner'))) {
      if (onMap) $('map-corner').append(button);
      else $('bar-menu').before(button);
    }
  }

  return {
    /** The drive has begun. first: the player's very first, which has prompts. */
    begin({ first }) {
      begun = true;
      if (first) firstDrive = createFirstDrive();
    },

    /** The player has used this control, which ends the first drive's hint about it. */
    used(control) {
      firstDrive?.used(control);
    },

    /**
     * @param {object} run from createRun
     * @param {object} cameras from createCameras
     * @param {{units: string, trackLabels: boolean, otherTrains: boolean, serviceTime: string}} settings
     * @param {object | null} otherTrains from createOtherTrains, once the train model has loaded
     */
    update(run, cameras, settings, otherTrains = null, boarding = false) {
      const { train } = run;
      const { units } = settings;
      const dt = Math.max(0, run.clock - lastClock);
      lastClock = run.clock;
      const station = track.stations[Math.min(run.target, track.stations.length - 1)];
      const toStop = track.stopPoint(station) - train.s;
      // At a platform: stopped on the mark (run.atMark, operation.js), doors open or closing.
      const standing = run.phase === 'dwell' || run.phase === 'doors_closing' || run.phase === 'finished';
      const atPlatform = run.atMark || standing;

      updateChangeEnds(run);
      setData($('hud'), 'view', cameras.mode); // out of the cab a phone folds more away (hudPhone.css)
      opening = hudInOpening(cameras);
      setData(document.documentElement, 'opening', opening);
      const { spot } = cameras; // asked once: Trackside looks for its other angles each time
      setHidden($('bar-spot'), !spot);
      if (spot) setText($('bar-spot-name'), spot);
      leverTrain = train;
      if ($('bar-view').value !== cameras.current) $('bar-view').value = cameras.current; // the view chosen, also by V
      updateLevel(settings);
      fit.update(wantedHudScale(settings.hudScale, window.innerWidth, window.innerHeight));
      help.update();
      hearMessage(run, units, dt);
      if ($('hud').hidden) return;

      const { lower, brakeNeeded } = updateSpeed(run, units);
      updateTrain(run, dt);
      const stationName = updateSign(run, units, toStop, dt);
      updateTimetable(run, settings);
      const touch = document.documentElement.classList.contains('touch');
      const pad = document.documentElement.dataset.input === 'pad'; // the last thing the player used (ui/input.js)
      const at = { units, touch, pad, stationName, toStopM: toStop, lower, brakeNeeded, slowingMps2: slowingOf(track, run.train, toStop), boarding };
      updateAction(run, cameras, units, dt, at);
      updateGauge(run, units, toStop, at.slowingMps2);
      controls.update(run, run.atMark ? station : standing ? track.stations[run.target - 1] : undefined, station, toStop <= GAUGE_RANGE_M);
      spansAge += dt;
      if (spansAge >= OTHER_TRAINS_EVERY_S) {
        spansAge = 0;
        const on = otherTrains && settings.otherTrains;
        spans = on ? otherTrainSpans(otherTrains.running(), otherTrains.sMainAt) : [];
      }
      map.update(run, spans, settings.units);
      words.update(run);
      trackAhead.update(run, settings, atPlatform, spans);

      updatePins(run, cameras, settings, station, toStop);
    },
  };
}

/** What the player has done with the handle and the doors since the line first asked for this control, so it can say so as it leaves (ui/hintExit.js). */
function createHandsOn() {
  const since = new Set();
  let was = null;
  let control = null;
  return {
    since,
    watch(run) {
      const { mode, doors, operation, train: { handle } } = run;
      if (was && mode === 'manual' && was.mode === 'manual' && handle !== was.handle) since.add(handle > was.handle ? 'power' : 'brake');
      if (was && doors !== was.doors && operation !== 'auto') {
        if (doors === 'closing') since.add('close');
        if (doors === 'opening' && operation === 'manual') since.add('open');
      }
      was = { mode, doors, handle };
    },
    asked(next) {
      if (next !== control) since.clear();
      control = next;
    },
  };
}

/** The run writes its stop distances in metres ("0.3 m past"); the HUD shows them in the player's units. */
export function inUnits(message, units) {
  return message.replace(/(\d+(?:\.\d+)?) m\b/g, (_, m) => preciseDistanceIn(units, Number(m)));
}

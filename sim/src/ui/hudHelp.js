// The HUD explains itself. HELP is the one list of what each item on screen is, in
// words a first-time player follows, shown as a note beside an item focused with Tab (#explain). The ? key opens
// the controls at a glance instead (ui/controlsScreen.js): nine labels with lines over the picture were hard
// to read. Help the player asks for works better than help pushed at them (Nielsen Norman Group,
// https://www.nngroup.com/articles/onboarding-tutorials/), so neither shows by itself. A note under the
// mouse covered much of the picture wherever the pointer rested, so the mouse no longer brings one.

/**
 * Every item: the element's id, its name and what it is. touch: the words for a touch screen, where the keys mean
 * nothing. more: a second part, said while that element is on screen.
 */
import { make } from './dom.js';

export const HELP = [
  { id: 'next', name: 'Next stop', text: 'The next station, the distance and the estimated time to it.', more: { id: 'timetable', text: 'Open it for the times at the next stations on this trip, the time since the last stop and the time of day. Click it, or reach it with Tab and press Enter.' } },
  { id: 'message', name: 'Action line', text: 'The next action and its key. Yellow is your turn.', touch: 'The next action. Yellow is your turn.' },
  { id: 'bar-network-map', name: 'BART map', text: 'The whole system. Drag to move, scroll to zoom.' },
  { id: 'bar-view-pick', name: 'View', text: 'Pick a view. V goes to the next one, E to the next spot or angle in it.', touch: 'Pick a view. Tap the picture twice for the next spot or angle in it.' },
  { id: 'bar-menu', name: 'Menu', text: 'Pause, settings and controls.' },
  { id: 'bar-help', name: 'Help', text: 'The controls at a glance.' },
  { id: 'route-map', name: 'Line map', text: 'Your train is the white arrow. The next stop is in bold.' },
  { id: 'speed-readout', name: 'Speed', text: 'Train speed.' },
  { id: 'command', name: 'Limit', text: 'The speed limit, the next lower one, and the reason for a long slow stretch. A gray outline is advice only.' },
  { id: 'effort', name: 'Throttle', text: 'The lever: up is power, down is brake. The bar behind it is what the train gives, green for power and orange for braking. W is power, S is brake.', touch: 'The handle position and what the train gives.' },
  { id: 'drive-mode', name: 'Who drives', text: 'Manual: you drive and work the doors. Semi: the train drives and opens the doors, and you close them. Auto: the train does it all. In Semi, moving the lever lets you drive until the next stop, which the train makes itself. In Auto it goes to Manual.' },
  { id: 'stop-gauge', name: 'Stop', text: 'Distance to the stopping mark. The green zone is the stop tolerance.' },
  { id: 'doors-panel', name: 'Doors', text: 'O opens and X closes at a platform.', touch: 'Open and close at a platform.' },
];

const GAP_PX = 10; // between the note and its panel, and from the window's edge

const clamp = (value, low, high) => Math.max(low, Math.min(high, value));

const $ = (id) => document.getElementById(id);
const boxOf = (element) => {
  const r = element.getBoundingClientRect();
  return { x0: r.left, y0: r.top, x1: r.right, y1: r.bottom };
};
const shown = (element) => Boolean(element) && element.getBoundingClientRect().height > 0; // the action line can be empty
/** What an item is, and the second part of it while that is on screen. */
const textOf = (item) => {
  const text = (document.documentElement.classList.contains('touch') && item.touch) || item.text;
  return item.more && shown($(item.more.id)) ? `${text} ${item.more.text}` : text;
};

/** Builds the note. Call update() each frame. */
export function createHudHelp() {
  const note = make('div', { id: 'explain', role: 'tooltip', hidden: true }, make('b', {}), make('span', {}));
  document.body.append(note);

  function show(item) {
    const element = item && $(item.id);
    note.hidden = !shown(element);
    if (note.hidden) return;
    note.firstChild.textContent = item.name;
    note.lastChild.textContent = textOf(item);
    // Clear of the whole panel the item sits in, above it at the bottom of the window and under it at the top.
    const panel = boxOf(element.closest('.hud-panel, #hud-bar') ?? element);
    const box = boxOf(element);
    const size = note.getBoundingClientRect();
    const above = panel.y0 > window.innerHeight / 2;
    const x = clamp(box.x0, GAP_PX, window.innerWidth - size.width - GAP_PX);
    note.style.transform = `translate(${Math.round(x)}px, ${Math.round(above ? panel.y0 - size.height - GAP_PX : panel.y1 + GAP_PX)}px)`;
  }

  window.addEventListener('keydown', () => show(null)); // a note opened with Tab; the next Tab opens its own

  for (const item of HELP) {
    const element = $(item.id);
    if (!element) continue;
    const button = element.matches('button') ? element : null;
    // The keyboard reaches the panels too: Tab to one and its note shows.
    if (!button && item.id !== 'message') {
      element.tabIndex = 0;
      if (!element.matches('section, canvas')) element.setAttribute('role', 'group');
    }
    element.setAttribute('aria-description', textOf(item));
    element.addEventListener('focusin', (event) => event.target.matches(':focus-visible') && (event.target === element || item.id === 'drive-mode') && show(item));
    element.addEventListener('focusout', () => show(null));
  }

  return {
    /** The ? page covers the HUD, so a note left open by Tab closes as it opens. */
    update() {
      if (!$('legend').hidden) show(null);
    },
  };
}

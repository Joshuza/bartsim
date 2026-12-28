// Fills the Controls screen (index.html #controls) and the controls at a glance (#legend) from
// the one list of controls, input.js BINDINGS. The Controls screen has a picture of the keyboard
// with a word on each key a player needs, and under it every control, grouped by what the
// player wants to do. A group has one colour in both. Styles are in ui/controlsScreen.css.
import { make } from './dom.js';
import { BINDINGS } from './input.js';

export const GROUPS = [
  { id: 'drive', name: 'Driving' },
  { id: 'doors', name: 'Doors' },
  { id: 'look', name: 'Views' },
  { id: 'maps', name: 'Maps and help' },
  { id: 'screen', name: 'Display and sound' },
  { id: 'menu', name: 'Menu' },
  { id: 'test', name: 'Testing' },
];

// The keyboard's rows as a US keyboard has them: [key code, the letter on it, width in keys]. A key
// with no code of ours is drawn blank, so the rest sit where the player's fingers find them.
const letters = (word) => [...word].map((letter) => [`Key${letter}`, letter]);
const ROWS = [
  [['Escape', 'Esc'], ...[1, 2, 3, 4, 5, 6, 7, 8, 9, 0].map((n) => [`Digit${n}`, String(n)]), ['', '', 1.5]],
  [['', '', 1.5], ...letters('QWERTYUIOP'), ['', '']],
  [['', '', 1.8], ...letters('ASDFGHJKL'), ['', '', 1.7]],
  [['', '', 2.3], ...letters('ZXCVBNM'), ['', ''], ['', ''], ['Slash', '?', 1.2]],
  [['', '', 2.5], ['Space', 'Space', 5.5], ['ArrowLeft', '←'], ['ArrowUp', '↑'], ['ArrowDown', '↓'], ['ArrowRight', '→'], ['', '', 0.5]],
];

/** Key caps for names like "W"; words such as "Mouse drag" stay plain. */
const caps = (names) => names.flatMap((name, i) => [...(i ? [' or '] : []), make(name.includes(' ') ? 'span' : 'kbd', { textContent: name })]);

function keyboardRow(row) {
  return make('div', { className: 'keyboard-row' }, ...row.map(([code, name, width = 1]) => {
    const binding = BINDINGS.find(({ keys }) => code && keys.includes(code));
    const key = make('span', { className: 'key' });
    key.style.flexGrow = width;
    if (!binding?.cap) return key;
    key.dataset.group = binding.group;
    key.append(make('b', { textContent: name }), binding.cap);
    return key;
  }));
}

function groupRows({ id, name }) {
  const body = make('tbody', {}, make('tr', { className: 'group' }, make('th', { textContent: name, colSpan: 3, scope: 'rowgroup' })));
  body.dataset.group = id;
  for (const binding of BINDINGS.filter(({ group }) => group === id)) {
    body.append(make('tr', {},
      make('th', { textContent: binding.what, scope: 'row' }),
      make('td', {}, ...caps(binding.keyNames)),
      make('td', { textContent: binding.padNames.join(' or ') })));
  }
  return body;
}

// The controls at a glance (the ? key): the few a driver needs, in four groups by what they do. Each row is
// a word, the keys and the gamepad buttons. Train sims list controls this way, by task and by device (Train Sim
// World's Controls settings: https://support.dovetailgames.com/hc/en-us/articles/36105734473234-Train-Sim-World-Control-Guide).
export const AT_A_GLANCE = [
  { name: 'Drive', actions: ['powerUp', 'brakeUp', 'emergency', 'toggleMode', 'horn'] },
  { name: 'Doors', actions: ['openDoors', 'closeDoors'] },
  { name: 'Look', actions: ['look', 'nextView', 'nextSpot', 'recentre'] },
  { name: 'Maps and menus', actions: ['toggleLineMap', 'toggleNetworkMap', 'toggleHud', 'pause'] },
];
// Where the key's own word says too little to a new player.
const GLANCE_WORDS = { toggleMode: 'Who drives', look: 'Look around', nextSpot: 'Next camera spot', toggleHud: 'Hide the display' };
// Keys in groups: the groups joined by "or", the keys of one group side by side. Drag is a mouse move, not a key.
const GLANCE_KEYS = { look: [['Drag'], ['←', '→']] };
const NOT_KEYS = new Set(['Drag']);

/** One row of the sheet: its name, its keys in groups, its gamepad buttons (null where the gamepad has none). */
export function glanceRow(action) {
  const { cap, keyNames, padNames } = BINDINGS.find((binding) => binding.action === action);
  return { label: GLANCE_WORDS[action] ?? cap, keys: GLANCE_KEYS[action] ?? keyNames.map((name) => [name]), pad: padNames.join(' or ') || null };
}

const keyGroups = (groups) => groups.flatMap((group, i) => [...(i ? [' or '] : []),
  ...group.flatMap((name, j) => [...(j ? [' '] : []), make(NOT_KEYS.has(name) || name.includes(' ') ? 'span' : 'kbd', { textContent: name })])]);

function glanceGroup({ name, actions }) {
  const head = make('thead', {}, make('tr', {}, ...[name, 'Keys', 'Gamepad'].map((textContent) => make('th', { textContent, scope: 'col' }))));
  const rows = actions.map((action) => {
    const { label, keys, pad } = glanceRow(action);
    return make('tr', {},
      make('th', { textContent: label, scope: 'row' }),
      make('td', {}, ...keyGroups(keys)),
      pad ? make('td', { textContent: pad }) : make('td', { className: 'none', textContent: '–', title: 'No gamepad button' }));
  });
  return make('table', { className: 'help-group' }, head, make('tbody', {}, ...rows));
}

export function fillControls() {
  document.getElementById('keyboard').append(...ROWS.map(keyboardRow));
  document.getElementById('controls-table').append(...GROUPS.map(groupRows));
  document.getElementById('legend-groups').append(...AT_A_GLANCE.map(glanceGroup));
}

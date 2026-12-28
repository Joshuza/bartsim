// How the action line's words are drawn, and how a first ride's hints leave it. A hint the player has used
// first shows that it was: its key cap presses in and turns green. Then its row slides toward the window's edge and
// fades, and the rows that stay glide up into the gap with the strip behind them. When the ride starts, whatever is
// left goes the same way, all together, and the next line fades in after it. Every other line that asked for something,
// or whose time is up, leaves in the same way; a new request takes its place at once, so nobody reads it late.
//
// The page is laid out once, at the change. From there only transform and opacity move, which the browser does without
// a layout. A change in the middle of a move starts from where everything is then. With Settings > Interface
// animation off, or a system that asks for less motion (the still-ui class, menus.js), the hints go at once.
import { lineNodes, NEW_ROW } from './coach.js';

export const DONE_MS = 200; // the key cap's press
export const LEAVE_MS = 340; // the slide, the fade and the glide
const GLIDE_AFTER_MS = 80; // the rows that stay set off once the used one is on its way, so words never cross
const SLIDE_PX = 36; // toward the window's edge
const EASE = 'cubic-bezier(0.4, 0, 0.2, 1)';

/**
 * Which hints leave as one line gives way to the next.
 * @param {{tone: string, controls?: (string | null)[]} | null} shown the line on show; controls: what each row is about, on a hint (firstDrive.js)
 * @param {{tone: string, controls?: (string | null)[]} | null} next
 * @param {Set<string>} done the controls the player has used
 * @returns {{whole: boolean, gone: {control: string | null, done: boolean}[]} | null} whole: the line goes, with every row; null: no hint leaves
 */
export function whatLeaves(shown, next, done) {
  if (!shown) return null;
  if (!shown.controls) return plainLeaves(shown, next, done);
  const stays = (control) => next?.tone === shown.tone && Boolean(next.controls?.includes(control));
  const gone = shown.controls.filter((control) => !stays(control));
  if (!gone.length) return null;
  return { whole: gone.length === shown.controls.length, gone: gone.map((control) => ({ control, done: done.has(control) })) };
}

/** The control a line without hint rows asks for first, or null. */
export const askedOf = (action) => action?.parts.find((part) => part.control)?.control ?? null;

/** A line that asked for something gives way to one that only tells, or a line's time is up. */
function plainLeaves(shown, next, done) {
  if (shown.tone === 'alarm' || (next && (shown.tone !== 'do' || next.tone !== 'info'))) return null;
  const control = askedOf(shown);
  const hint = { control, done: done.has(control) };
  return { whole: true, gone: [hint] };
}

const element = (tag, className) => Object.assign(document.createElement(tag), { className });

/** The line's nodes: the strip behind the words, then the words, each hint in a row of its own. */
function drawn(action) {
  const strip = element('i', 'line-back');
  if (!action.controls) return [strip, ...lineNodes(action.parts)];
  const rows = [[]];
  for (const part of action.parts) {
    if (part === NEW_ROW) rows.push([]);
    else rows.at(-1).push(part);
  }
  return [strip, ...rows.map((parts, i) => {
    const row = element('span', 'hint-row');
    row.dataset.control = action.controls[i] ?? '';
    row.append(...lineNodes(parts));
    return row;
  })];
}

/** Where an element is seen, in its parent: where the layout has it, with the move it is in the middle of. */
function seenAt(node) {
  const moving = new DOMMatrix(getComputedStyle(node).transform);
  return { left: node.offsetLeft + moving.e, top: node.offsetTop + moving.f, width: node.offsetWidth * moving.a, height: node.offsetHeight * moving.d };
}

/** @param {HTMLElement} line #action; what has just happened (#just-now) follows it */
export function createActionLine(line) {
  const below = line.nextElementSibling;
  let shown = null;

  /** Show this line, or null for none. done: the controls the player has used, which marks their hints on the way out. */
  function show(action, done = new Set()) {
    const leaving = whatLeaves(shown, action, done);
    const nodes = action ? drawn(action) : [];
    const before = shown;
    shown = action;
    if (!leaving || document.documentElement.classList.contains('still-ui')) return line.replaceChildren(...nodes);

    const signMs = leaving.gone.some((hint) => hint.done) ? DONE_MS : 0;
    const glide = { delay: signMs + (leaving.whole ? 0 : GLIDE_AFTER_MS), duration: LEAVE_MS, easing: EASE, fill: 'backwards' };
    const belowFrom = seenAt(below);
    if (leaving.whole) {
      line.parentElement.querySelector('.leaving-line')?.remove(); // one from a moment ago
      const old = Object.assign(element('p', 'leaving-line'), { ariaHidden: 'true' });
      old.dataset.tone = before.tone;
      old.style.width = `${line.offsetWidth + 1}px`; // offsetWidth is rounded, and a hair too narrow would wrap the words
      if (!before.controls) old.style.whiteSpace = 'normal'; // a hint row is never wrapped, a line may be
      line.before(old);
      old.append(...line.childNodes);
      line.replaceChildren(...nodes);
      sign(old, leaving.gone, signMs);
      slideOut(old, signMs);
      // An alarm does not wait for a hint to go.
      if (action && action.tone !== 'alarm') line.animate([{ opacity: 0 }, { opacity: 1 }], { delay: signMs + LEAVE_MS * 0.7, duration: 200, fill: 'backwards' });
    } else {
      leaveRows(leaving.gone, nodes, signMs, glide);
    }
    from(below, belowFrom, glide);
  }

  /** Some rows go, the others stay in the same strip. */
  function leaveRows(gone, nodes, signMs, glide) {
    const going = new Set(gone.map((hint) => hint.control ?? ''));
    const seen = new Map();
    const out = [];
    // All of them are measured before any leaves: taking one out moves the rows under it. One going since a moment ago goes on.
    const spots = [...line.children].filter((node) => !node.classList.contains('going')).map((node) => [node, seenAt(node)]);
    for (const [node, spot] of spots) {
      if (node.dataset.control !== undefined && going.has(node.dataset.control)) out.push([node, spot]);
      else {
        seen.set(node.dataset.control, spot); // undefined: the strip
        node.remove();
      }
    }
    for (const [node, spot] of out) {
      for (const move of node.getAnimations()) move.cancel();
      node.classList.add('going');
      node.ariaHidden = 'true';
      Object.assign(node.style, { left: `${spot.left}px`, top: `${spot.top}px` });
    }
    line.prepend(...nodes);
    sign(line, gone, signMs);
    for (const [node] of out) slideOut(node, signMs);
    for (const node of nodes) from(node, seen.get(node.dataset.control), glide);
  }

  return { show };
}

/** Move an element from where it was seen to where it is now. The strip changes its size too. */
function from(node, seen, glide) {
  if (!seen) return;
  for (const move of node.getAnimations()) if (move.id === 'glide') move.cancel();
  const now = seenAt(node);
  const size = node.className === 'line-back' ? ` scale(${seen.width / now.width}, ${seen.height / now.height})` : '';
  if (!size && Math.abs(seen.top - now.top) < 0.5) return;
  node.animate([{ transform: `translateY(${seen.top - now.top}px)${size}` }, { transform: 'none' }], { ...glide, id: 'glide' });
}

/** The key cap of a hint the player has used presses in and turns green. */
function sign(parent, gone, ms) {
  for (const hint of gone) {
    if (!hint.done) continue;
    const row = parent.querySelector(`[data-control='${hint.control}']`) ?? parent;
    const cap = row.querySelector('kbd') ?? row.querySelector('b'); // touch screens have a word in place of the key
    cap?.classList.add('used');
    if (ms) cap?.animate([{ scale: 1 }, { scale: 0.82, offset: 0.4 }, { scale: 1 }], { duration: ms, easing: 'ease-out' });
  }
}

/** What has just happened (#just-now): new words show at once, and slide away once their time is up. */
export function createNews(node) {
  let shown = node.textContent;
  let leaving = null;
  return (words) => {
    if (words === shown) return;
    shown = words;
    leaving?.cancel();
    leaving = null;
    if (words || document.documentElement.classList.contains('still-ui')) {
      node.textContent = words;
      return;
    }
    leaving = slideOut(node, 0);
    leaving.onfinish = () => {
      node.textContent = '';
      leaving.cancel();
    };
  };
}

/** Slide toward the window's edge and fade, then leave the page. */
function slideOut(node, delay) {
  const end = { transform: `translateX(${-SLIDE_PX}px)`, opacity: 0 };
  const move = node.animate([{ transform: 'none', opacity: 1 }, end], { delay, duration: LEAVE_MS, easing: EASE, fill: 'both' });
  move.onfinish = () => node.remove();
  return move;
}

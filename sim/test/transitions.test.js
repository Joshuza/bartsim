// How menu screens change (src/ui/transitions.js showScreen): a screen closes with the motion it opened
// with played backwards, a screen asked for again while it is closing turns back from where it is, and the next
// screen comes in as the last one goes. Run with `npm test` in sim/. The page is a small stand-in here.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { beforeEach, test } from 'node:test';

const playing = new Set();

/** Just enough of the Web Animations API: a clock moved by hand, and finishing at either end. */
class Motion {
  constructor(keyframes, options) {
    Object.assign(this, { keyframes, options, currentTime: 0, playbackRate: 1, playState: 'running', onfinish: null });
    playing.add(this);
  }
  play() {
    if (this.playbackRate < 0 && this.currentTime <= 0) this.currentTime = this.options.duration;
    this.playState = 'running';
    playing.add(this);
  }
  cancel() {
    this.playState = 'idle';
    playing.delete(this);
  }
  /** The screen's opacity now: 0 before the start (waiting), 1 at the end. */
  get progress() {
    return Math.min(1, Math.max(0, this.currentTime / this.options.duration));
  }
}

function advance(ms) {
  for (let t = 0; t < ms; t += 1) {
    for (const motion of [...playing]) {
      if (motion.playState !== 'running') continue;
      motion.currentTime += motion.playbackRate;
      const end = motion.playbackRate > 0 ? motion.options.duration : 0;
      if ((motion.playbackRate > 0 && motion.currentTime >= end) || (motion.playbackRate < 0 && motion.currentTime <= end)) {
        motion.currentTime = end;
        motion.playState = 'finished';
        playing.delete(motion);
        motion.onfinish?.();
      }
    }
  }
}

function fakeScreen(id) {
  const classes = new Set();
  return {
    id,
    hidden: true,
    inert: false,
    motions: [],
    classList: { add: (c) => classes.add(c), remove: (c) => classes.delete(c), contains: (c) => classes.has(c) },
    animate(keyframes, options) {
      const motion = new Motion(keyframes, options);
      this.motions.push(motion);
      return motion;
    },
    get motion() {
      return this.motions.findLast((m) => m.playState !== 'idle');
    },
  };
}

const rootClasses = new Set();
let screens = {};
globalThis.window = { matchMedia: () => ({ matches: false }) };
globalThis.requestAnimationFrame = (fn) => setTimeout(fn, 0);
globalThis.document = {
  documentElement: { classList: { contains: (c) => rootClasses.has(c) } },
  fonts: { load: () => Promise.resolve() },
  querySelectorAll: () => Object.values(screens),
  getElementById: (id) => screens[id] ?? null,
};
const { showScreen } = await import('../src/ui/transitions.js');

beforeEach(() => {
  for (const motion of [...playing]) motion.cancel();
  rootClasses.clear();
  screens = { title: fakeScreen('title'), settings: fakeScreen('settings') };
  showScreen('title');
  advance(2000);
});

test('a screen closes with the motion it opened with, played backwards, and is hidden once it has gone', () => {
  showScreen('settings');
  advance(2000);
  showScreen('title');
  const closing = screens.settings.motion;
  const opening = screens.settings.motions[0];
  assert.equal(closing.playbackRate, -1);
  assert.deepEqual(closing.keyframes, opening.keyframes);
  assert.deepEqual(closing.options, opening.options);
  assert.equal(screens.settings.hidden, false, 'still in sight while it fades');
  advance(2000);
  assert.equal(screens.settings.hidden, true);
  assert.equal(screens.title.hidden, false);
});

test('a screen asked for again while it closes turns back from where it is, without starting over', () => {
  showScreen('settings');
  advance(2000);
  showScreen('title');
  advance(60);
  const turning = screens.settings.motion;
  const shown = turning.progress;
  assert.ok(shown > 0.2 && shown < 1, `part way out: ${shown}`);
  showScreen('settings');
  assert.equal(screens.settings.motion, turning, 'the same motion, turned round');
  assert.equal(turning.progress, shown, 'no jump back to the start');
  assert.equal(turning.playbackRate, 1);
  advance(2000);
  assert.equal(screens.settings.hidden, false);
  assert.equal(screens.title.hidden, true);
});

test('the next screen comes in as the last one goes, never both in full at once', () => {
  showScreen('settings');
  for (let t = 0; t < 600; t += 8) {
    advance(8);
    const title = screens.title.motion?.progress ?? (screens.title.hidden ? 0 : 1);
    const settings = screens.settings.motion?.progress ?? (screens.settings.hidden ? 0 : 1);
    assert.ok(Math.min(title, settings) < 0.5, `at ${t + 8} ms the title is at ${title} and Settings at ${settings}`);
  }
  assert.equal(screens.title.hidden, true);
});

// The trip screen covers the window: with the title gone first there was a moment of its bare ground.
test('the trip screen comes and goes straight over the title, with no empty moment between', () => {
  screens.play = fakeScreen('play');
  const opacity = (id) => screens[id].motion?.progress ?? (screens[id].hidden ? 0 : 1);
  for (const [from, to] of [['title', 'play'], ['play', 'title']]) {
    showScreen(to);
    for (let t = 0; t < 160; t += 8) {
      advance(8);
      assert.ok(opacity(from) + opacity(to) > 0.95, `${from} to ${to} at ${t + 8} ms: ${opacity(from)} and ${opacity(to)}`);
    }
    assert.equal(screens[from].hidden, true, `${from} is gone after 160 ms`);
    assert.equal(opacity(to), 1);
  }
  assert.ok(screens.play.motions[0].keyframes.every((frame) => !('translate' in frame)), 'a shift would bare the film along the edge');
});

test('pressed twice quickly, nothing is left half shown', () => {
  showScreen('settings');
  advance(16);
  showScreen('title');
  advance(16);
  showScreen('settings');
  advance(2000);
  assert.equal(screens.settings.hidden, false);
  assert.equal(screens.settings.motion, undefined, 'settled');
  assert.equal(screens.title.hidden, true);
});

test('with interface animation off a screen changes at once', () => {
  rootClasses.add('still-ui');
  showScreen('settings');
  assert.equal(screens.title.hidden, true);
  assert.equal(screens.settings.hidden, false);
  assert.equal(screens.settings.motions.length, 0);
});

// --- The film behind the main menu ---------------------------------------------------------------------
// Two layers lie over the menu's film (screens.css): the title's shade (#backdrop::after) and the veil behind the
// other screens (#menu-veil). Play's own ground fades with Play. In any
// change the film must go from the old screen's darkness to the new one's without ever being brighter than the
// brighter of the two, and be settled once the next screen is in (280 ms). The darkness of each at a spot on the film
// that no panel covers, from their colours: the shade is 62 % black mid-way out from its corner, the veil 72 %.
const css = (file) => readFileSync(new URL(`../src/ui/${file}`, import.meta.url), 'utf8');
const SCREENS_CSS = css('screens.css');
const ROOT_VARS = Object.fromEntries([...css('base.css').matchAll(/(--[\w-]+):\s*([^;]+);/g)].map(([, name, value]) => [name, value.trim()]));
const STILL_VARS = Object.fromEntries([...SCREENS_CSS.slice(SCREENS_CSS.indexOf(':root.still-ui')).matchAll(/(--[\w-]+):\s*([^;]+);/g)].slice(0, 8).map(([, n, v]) => [n, v.trim()]));
const OVER_REEL = new Set(['title', 'play', 'loading', 'quality']); // menus.js: the screens without the veil
const DARK = { shade: 0.62, veil: 0.72, land: 1 };

/** The opacity transition of the rule with exactly this selector, as numbers: ms, ms and an easing function; null without one. */
function transitionOf(selector, vars) {
  const blocks = SCREENS_CSS.split(/\n(?=[^\s}])/).filter((block) => block.startsWith(`${selector} {`) && /\btransition:/.test(block));
  assert.ok(blocks.length <= 1, `one rule for ${selector} with a transition`);
  if (!blocks.length) return null;
  const value = blocks[0].match(/transition:\s*opacity\s+((?:\([^)]*\)|[^,;(])+)/)[1]; // up to the next transition, past the commas in brackets
  const resolve = (text) => text.replace(/var\((--[\w-]+)\)/g, (_, name) => resolve(vars[name] ?? ROOT_VARS[name]));
  const words = resolve(value).match(/cubic-bezier\([^)]*\)|calc\([^)]*\)|\S+/g);
  const ms = (word) => (word.endsWith('ms') ? parseFloat(word) : parseFloat(word) * 1000);
  const [duration, delay = '0s'] = words.filter((word) => /^[\d.]+m?s$/.test(word));
  const curve = words.find((word) => word.startsWith('cubic-bezier')).match(/[\d.]+/g).map(Number);
  return { duration: ms(duration), delay: ms(delay), ease: bezier(...curve) };
}

/** A CSS cubic-bezier easing: progress in time to progress in value. */
function bezier(x1, y1, x2, y2) {
  const at = (a, b, s) => 3 * a * s * (1 - s) ** 2 + 3 * b * s * s * (1 - s) + s ** 3;
  return (t) => {
    let low = 0;
    let high = 1;
    for (let i = 0; i < 40; i += 1) {
      const mid = (low + high) / 2;
      if (at(x1, x2, mid) < t) low = mid;
      else high = mid;
    }
    return at(y1, y2, (low + high) / 2);
  };
}

/** One layer over the film: its opacity eases from where it is to 0 or 1, by the rule for where it is going (an on
 * rule without a transition of its own keeps the layer's). A layer the page does not have stays clear. */
function layer(off, on = off) {
  if (!off) return { set() {}, at: () => 0 };
  on ??= off;
  const self = { value: 0, from: 0, to: 0, since: 0, rule: off };
  self.set = (wanted, now) => {
    const to = wanted ? 1 : 0;
    if (to === self.to) return;
    Object.assign(self, { from: self.value, to, since: now, rule: wanted ? on : off });
  };
  self.at = (now) => {
    const { duration, delay, ease } = self.rule;
    const p = duration + delay <= 0 ? 1 : Math.min(1, Math.max(0, (now - self.since - delay) / Math.max(duration, 1e-9)));
    self.value = self.from + (self.to - self.from) * ease(p);
    return self.value;
  };
  return self;
}

/** The film's brightness, 1 for bare, through the layers and Play's ground. */
function filmModel(vars) {
  const layers = {
    shade: layer(transitionOf('#backdrop::after', vars), transitionOf('body:has(#title:not([hidden], .leaving), #menu-veil.on) #backdrop::after', vars)),
    veil: layer(transitionOf('#menu-veil', vars), transitionOf('#menu-veil.on', vars)),
  };
  const shown = (id) => screens[id] && !screens[id].hidden && !screens[id].classList.contains('leaving');
  const evenEase = bezier(0.45, 0, 0.55, 1); // transitions.js SCREEN_EASE
  const opacity = (id) => {
    const screen = screens[id];
    if (screen.hidden) return 0;
    return screen.motion ? evenEase(screen.motion.progress) : 1;
  };
  return {
    show(top, now) {
      showScreen(top);
      const veil = Boolean(top) && !OVER_REEL.has(top);
      layers.veil.set(veil, now);
      layers.shade.set(shown('title') || veil, now);
    },
    light(now) {
      let light = 1 - opacity('play') * DARK.land; // Play's ground is the land's colour, opaque
      for (const [name, part] of Object.entries(layers)) light *= 1 - part.at(now) * DARK[name];
      return light;
    },
  };
}

const MENU = ['title', 'settings', 'controls', 'credits', 'legend', 'play', 'quality', 'loading'];
// The changes a player can make over the film: from the title to each screen it opens and back, Play to its question
// and back, and on to the loading screen.
const PAIRS = [
  ...['settings', 'controls', 'credits', 'legend', 'play'].flatMap((id) => [['title', id], [id, 'title']]),
  ['play', 'quality'],
  ['quality', 'play'],
  ['play', 'loading'],
  ['quality', 'loading'],
];

function filmThroughChange(from, to, vars = {}) {
  screens = Object.fromEntries(MENU.map((id) => [id, fakeScreen(id)]));
  const film = filmModel(vars);
  film.show(from, 0);
  advance(2000);
  const before = film.light(2000);
  film.show(to, 2000);
  const seen = [];
  for (let t = 0; t <= 600; t += 1) {
    if (t) advance(1);
    seen.push(film.light(2000 + t));
  }
  return { before, after: seen.at(-1), seen };
}

test('in every change over the film, it is never brighter than the brighter of the two screens, and settled by 280 ms', () => {
  for (const [from, to] of PAIRS) {
    const { before, after, seen } = filmThroughChange(from, to);
    const most = Math.max(before, after);
    const worst = seen.reduce((top, light, t) => (light > top.light ? { light, t } : top), { light: -1, t: 0 });
    assert.ok(worst.light <= most + 0.005, `${from} to ${to}: ${worst.light.toFixed(3)} at ${worst.t} ms, the screens are ${before.toFixed(3)} and ${after.toFixed(3)}`);
    assert.ok(Math.abs(seen[280] - after) < 0.01, `${from} to ${to}: ${seen[280].toFixed(3)} at 280 ms, settles at ${after.toFixed(3)}`);
  }
});

test('with reduced motion the film goes from one screen to the next at once, never brighter on the way', () => {
  rootClasses.add('still-ui');
  for (const [from, to] of PAIRS) {
    const { before, after, seen } = filmThroughChange(from, to, STILL_VARS);
    assert.ok(Math.max(...seen) <= Math.max(before, after) + 0.005, `${from} to ${to}`);
    assert.ok(Math.abs(seen[2] - after) < 0.005, `${from} to ${to}: settled in the first frame`);
  }
});

test('each layer over the film darkens at once and lightens only once the screen before has all but gone', () => {
  const cases = [
    ['#backdrop::after', 'body:has(#title:not([hidden], .leaving), #menu-veil.on) #backdrop::after'],
    ['#menu-veil', '#menu-veil.on'],
  ];
  for (const [offRule, onRule] of cases) {
    const off = transitionOf(offRule, {});
    const on = transitionOf(onRule, {}) ?? off;
    assert.ok(off, `${offRule} has a transition`);
    assert.equal(on.delay, 0, `${onRule} starts at once`);
    assert.ok(on.ease(0.75) > 0.97, `${onRule} is all but in by the time the next screen starts`);
    assert.equal(off.delay, 120, `${offRule} waits until the screen before has all but gone`);
    assert.ok(off.delay + off.duration <= 280, `${offRule} is gone by 280 ms`);
  }
});

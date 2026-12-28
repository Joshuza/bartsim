// The phone page: index.html asks for a computer on phones and tablets, and nothing but the
// page itself may be named where a browser could fetch it before that check has run.
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { test } from 'node:test';
import vm from 'node:vm';
import { computerOnly, holdBackFiles } from '../scripts/computer-only.mjs';
import { FIXED } from '../scripts/site-files.mjs';

const PAGE = readFileSync(new URL('../index.html', import.meta.url), 'utf8');
const CHECK = PAGE.match(/<script>([\s\S]*?)<\/script>/)[1];

/** Run the page's own inline check as a given device; true when it asks for a computer. */
function asksForComputer(device) {
  return openAs(device).classes.has('phone');
}

/** The same, with what the check leaves: the page's classes and data, what is stored, and the address. */
function openAs({ userAgent, maxTouchPoints = 0, coarse = false, anyFine = !coarse, stored = null, kept = {}, search = '' }) {
  const classes = new Set();
  const dataset = {};
  const store = new Map(Object.entries(stored === null ? kept : { 'bartsim.phone': stored, ...kept }));
  const address = { search, pathname: '/', hash: '' };
  const media = { '(pointer: coarse)': coarse, '(any-pointer: fine)': anyFine };
  vm.runInNewContext(CHECK, {
    navigator: { userAgent, maxTouchPoints },
    localStorage: { getItem: (key) => store.get(key) ?? null, setItem: (key, value) => store.set(key, String(value)), removeItem: (key) => store.delete(key) },
    location: address,
    history: { replaceState: (state, title, url) => (address.search = url.includes('?') ? url.slice(url.indexOf('?')) : '') },
    matchMedia: (query) => ({ matches: media[query] }),
    addEventListener() {},
    document: { hidden: false, addEventListener() {}, documentElement: { dataset, classList: { add: (name) => classes.add(name) } } },
  });
  return { classes, dataset, store, address };
}

const UA = {
  iphone: 'Mozilla/5.0 (iPhone; CPU iPhone OS 19_0 like Mac OS X) AppleWebKit/605.1.15 Version/19.0 Mobile/15E148 Safari/604.1',
  mac: 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Version/19.0 Safari/605.1.15',
  pixel: 'Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 Chrome/143.0.0.0 Mobile Safari/537.36',
  androidTablet: 'Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 Chrome/143.0.0.0 Safari/537.36',
  linux: 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/143.0.0.0 Safari/537.36',
  windows: 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/143.0.0.0 Safari/537.36',
  chromebook: 'Mozilla/5.0 (X11; CrOS x86_64 14541.0.0) AppleWebKit/537.36 Chrome/143.0.0.0 Safari/537.36',
};

test('phones and tablets are asked for a computer', () => {
  const touch = { maxTouchPoints: 5, coarse: true };
  assert.ok(asksForComputer({ userAgent: UA.iphone, ...touch }));
  assert.ok(asksForComputer({ userAgent: UA.pixel, ...touch }));
  assert.ok(asksForComputer({ userAgent: UA.androidTablet, ...touch }));
  assert.ok(asksForComputer({ userAgent: UA.mac, ...touch }), 'an iPad calls itself a Mac');
  assert.ok(asksForComputer({ userAgent: UA.mac, ...touch, anyFine: true }), 'an iPad with a trackpad is still an iPad');
  assert.ok(asksForComputer({ userAgent: UA.linux, ...touch }), 'an Android phone asking for the desktop site');
});

test('computers get the game, with or without a touch screen', () => {
  assert.ok(!asksForComputer({ userAgent: UA.mac }));
  assert.ok(!asksForComputer({ userAgent: UA.mac, maxTouchPoints: 10 }), 'a Mac with a touch screen, should there be one');
  assert.ok(!asksForComputer({ userAgent: UA.windows }));
  assert.ok(!asksForComputer({ userAgent: UA.windows, maxTouchPoints: 10 }), 'a touch laptop, whose main pointer is its trackpad');
  assert.ok(!asksForComputer({ userAgent: UA.windows, maxTouchPoints: 10, coarse: true, anyFine: true }), 'a touch laptop that puts touch first');
  assert.ok(!asksForComputer({ userAgent: UA.windows, maxTouchPoints: 10, coarse: true }), 'a Windows laptop folded into a tablet');
  assert.ok(!asksForComputer({ userAgent: UA.linux, maxTouchPoints: 10 }));
  assert.ok(!asksForComputer({ userAgent: UA.chromebook, maxTouchPoints: 10, coarse: true }));
});

test('the touch checks in scripts/ can open the game as a phone', () => {
  assert.ok(!asksForComputer({ userAgent: UA.iphone, coarse: true, stored: 'play' }));
});

test('?phone=test opens the test version, once chosen it stays, and a computer is not changed by it', () => {
  const touch = { maxTouchPoints: 5, coarse: true };
  const chosen = openAs({ userAgent: UA.iphone, ...touch, search: '?phone=test' });
  assert.ok(!chosen.classes.has('phone') && chosen.classes.has('phone-test'));
  assert.equal(chosen.address.search, '', 'the address is left plain');
  assert.equal(chosen.store.get('bartsim.phone'), 'play');
  assert.ok(chosen.store.get('bartsim.phoneRunning'), 'a page in view is marked as running');
  const again = openAs({ userAgent: UA.iphone, ...touch, kept: { 'bartsim.phone': 'play', 'bartsim.phoneTest': '1' } });
  assert.ok(again.classes.has('phone-test'));
  assert.ok(!openAs({ userAgent: UA.iphone, ...touch, stored: 'play' }).classes.has('phone-test'), 'the touch checks in scripts/ open the game as before');
  const mac = openAs({ userAgent: UA.mac, search: '?phone=test' });
  assert.deepEqual([...mac.classes], []);
  assert.equal(mac.store.size, 0);
});

test('?phone=off ends the test version: the phone page again, with nothing kept, and a computer is not changed by it', () => {
  const touch = { maxTouchPoints: 5, coarse: true };
  const off = openAs({ userAgent: UA.iphone, ...touch, search: '?phone=off', kept: { 'bartsim.phone': 'play', 'bartsim.phoneTest': '1' } });
  assert.ok(off.classes.has('phone') && !off.classes.has('phone-test'));
  assert.equal(off.store.size, 0);
  assert.equal(off.address.search, '', 'the address is left plain');
  const mac = openAs({ userAgent: UA.mac, search: '?phone=off', kept: { 'bartsim.settings': '{}' } });
  assert.deepEqual([...mac.classes], []);
  assert.equal(mac.store.size, 1);
});

test('a phone that stopped the game last time gets the phone page, and the choice is forgotten', () => {
  const touch = { maxTouchPoints: 5, coarse: true };
  const stopped = openAs({ userAgent: UA.iphone, ...touch, kept: { 'bartsim.phone': 'play', 'bartsim.phoneTest': '1', 'bartsim.phoneRunning': '1766650000000' } });
  assert.ok(stopped.classes.has('phone') && !stopped.classes.has('phone-test'));
  assert.equal(stopped.store.size, 0, 'the next load is the phone page too, until ?phone=test is opened again');
});

test('no file is named in the page where a phone would fetch it', () => {
  const built = holdBackFiles(PAGE.replace('</head>', '<script type="module" crossorigin src="/assets/index-abc.js"></script>\n<link rel="modulepreload" crossorigin href="/assets/three.js">\n</head>'));
  const outsideScripts = built.replace(/<!--[\s\S]*?-->/g, '').replace(/<script>[\s\S]*?<\/script>/g, '').replace(/<noscript>[\s\S]*?<\/noscript>/g, ''); // a browser that runs scripts fetches nothing from <noscript>
  assert.doesNotMatch(outsideScripts, /<script\b[^>]*\bsrc=/);
  assert.doesNotMatch(outsideScripts, /<link\b(?![^>]*rel="(?:icon|canonical)")/); // the icon is a few KB, and the canonical address is no file
  assert.doesNotMatch(outsideScripts, /<(img|video|audio|source|iframe)\b[^>]*\s(src|poster|srcset)=/);
  // the phone page's typeface is the one file named there: a font is fetched only where its name is used, which is on that page
  assert.doesNotMatch(outsideScripts.replace(/@font-face \{ font-family: 'Phone Open Sans';[^}]*\}/, ''), /@import|url\(/);
});

test('the pages about the game are served as they are, and only the game page has its files held back', () => {
  const serve = (path) => {
    const page = readFileSync(new URL(`..${path}`, import.meta.url), 'utf8');
    return { page, served: computerOnly().transformIndexHtml.handler(page, { path }) };
  };
  for (const path of ['/about/index.html', '/privacy/index.html']) {
    const { page, served } = serve(path);
    assert.equal(served, page, path);
  }
  assert.match(serve('/index.html').served, /document\.write\(/);
});

test('a computer is still given every file, in the order the page had them', () => {
  const html = '<head><!-- game files --><link rel="stylesheet" href="/a.css"></head><body><script type="module" src="/b.js"></script></body>';
  let written = '';
  const script = holdBackFiles(html).match(/<script>([\s\S]*?)<\/script>/)[1];
  vm.runInNewContext(script, { document: { documentElement: { classList: { contains: () => false } }, write: (text) => (written += text) } });
  assert.equal(written, '<link rel="stylesheet" href="/a.css"><script type="module" src="/b.js"></script>');
});

/** Run the phone page's own script with a pretend page; returns what it set on the film, the address, the buttons and a picture. */
function runPhonePage({ phone = true, reducedMotion = false, saveData = false, hevc = true, canShare = true } = {}) {
  const script = PAGE.match(/<main id="phone">[\s\S]*?<script>([\s\S]*?)<\/script>/)[1];
  const element = () => ({ hidden: true, textContent: '' });
  const address = element();
  const picture = { dataset: { src: 'ui/phone/cab.webp' } };
  const brought = []; // the parts of the page brought into view
  const tops = [0, 800, 1600];
  const sections = tops.map((_, i) => ({ getBoundingClientRect: () => ({ top: tops[i] }), scrollIntoView: () => brought.push(i) }));
  const listeners = {};
  const parts = { 'section, footer': sections, '[data-copy]': [element(), element()], '[data-share]': [element(), element()], 'img[data-src]': [picture] };
  const film = { canPlayType: () => (hevc ? 'probably' : '') };
  const elements = { phone: { querySelector: () => address, querySelectorAll: (selector) => parts[selector] }, 'phone-film': film };
  const scrollTo = []; // what the page watches for, called as the picture comes near
  const page = {
    innerWidth: 390,
    innerHeight: 800,
    addEventListener: (type, run) => (listeners[type] = run),
    setTimeout: (run) => run(),
    clearTimeout() {},
    document: { documentElement: { classList: { contains: (name) => name === 'phone' && phone } }, getElementById: (id) => elements[id] },
    location: { origin: 'https://bartsimulator.com', pathname: '/' },
    navigator: { connection: { saveData }, clipboard: {}, ...(canShare ? { share() {} } : {}) },
    matchMedia: (query) => ({ matches: query === '(prefers-reduced-motion: reduce)' && reducedMotion }),
    IntersectionObserver: class {
      constructor(seen) { this.seen = seen; }
      observe(target) { scrollTo.push(() => this.seen([{ isIntersecting: true, target }])); }
      unobserve() {}
    },
  };
  vm.runInNewContext(script, page);
  const turn = ({ scrolledTo, width }) => {
    tops.forEach((_, i) => (tops[i] = (i - scrolledTo) * 800));
    listeners.scroll();
    page.innerWidth = width;
    listeners.resize();
  };
  return { turn, brought, film, address: address.textContent, copy: parts['[data-copy]'], share: parts['[data-share]'], picture, scrollTo };
}

test('a phone gets a film made for it, and a computer is given none of it', () => {
  const { film, address, copy, share } = runPhonePage();
  assert.equal(film.src, 'ui/phone/film.mp4?v=1227a');
  assert.equal(film.poster, 'ui/phone/film.jpg?v=1227a');
  assert.equal(runPhonePage({ hevc: false }).film.src, 'ui/phone/film_h264.mp4?v=1227a');
  assert.equal(address, 'bartsimulator.com');
  assert.ok([...copy, ...share].every((button) => !button.hidden));
  assert.ok(runPhonePage({ canShare: false }).share.every((button) => button.hidden), 'no share button where there is no share sheet');
  assert.equal(runPhonePage({ phone: false }).film.src, undefined);
});

test('a phone that saves data, or whose owner prefers less motion, keeps the still picture', () => {
  for (const visitor of [{ reducedMotion: true }, { saveData: true }]) {
    const { film } = runPhonePage(visitor);
    assert.equal(film.src, undefined);
    assert.equal(film.poster, 'ui/phone/film.jpg?v=1227a');
  }
});

test('the pictures further down are fetched as they come near', () => {
  const { picture, scrollTo } = runPhonePage();
  assert.equal(picture.src, undefined);
  scrollTo.forEach((arrives) => arrives());
  assert.equal(picture.src, 'ui/phone/cab.webp');
});

test('the phone page is set in the typeface of the game, from the same file', () => {
  const file = PAGE.match(/@font-face \{ font-family: 'Phone Open Sans'; src: url\('([^']+)'\)/)[1];
  assert.ok(existsSync(new URL(`..${file}`, import.meta.url)), file);
  assert.equal(PAGE.match(/<link rel="preload" as="font"[^>]*href="([^"]+)"/)[1], file);
  const styles = PAGE.match(/<style>([\s\S]*?)<\/style>/)[1];
  assert.match(styles, /#phone \{[^}]*font: [^;]*'Phone Open Sans'/);
  assert.equal([...styles.matchAll(/'Phone Open Sans'/g)].length, 2, 'named once for the file and once for the page');
});

test('turning the phone keeps the part that was on the screen', () => {
  const { turn, brought } = runPhonePage();
  turn({ scrolledTo: 1, width: 390 }); // the browser's bars alone move nothing
  assert.deepEqual(brought, []);
  turn({ scrolledTo: 1, width: 844 });
  assert.deepEqual(brought, [1]);
});

test('every file the phone page names is there and goes to the site', () => {
  const page = PAGE.match(/<main id="phone">[\s\S]*?<\/main>/)[0];
  const pictures = [...page.matchAll(/data-src="([^"]+)"/g)].map((m) => m[1]);
  assert.equal(pictures.filter((path) => path.startsWith('ui/stations/')).length, 24);
  const films = ['.jpg', '.mp4', '_h264.mp4'].map((end) => `ui/phone/film${end}`);
  for (const path of [...pictures, ...films]) {
    assert.ok(existsSync(new URL(`../../assets/${path}`, import.meta.url)), path);
    assert.ok(FIXED.includes(path), `${path} is not in scripts/site-files.mjs`);
  }
});

test('the phone page asks for a computer and keeps the line that BART has no part in it, and the credits', () => {
  const page = PAGE.match(/<main id="phone">[\s\S]*?<\/main>/)[0];
  assert.match(page, /<h2[^>]*>Play on a computer<\/h2>/);
  assert.match(page, /It is not affiliated with, sponsored by, or endorsed by the San Francisco Bay Area Rapid Transit District \(BART\)\./);
  assert.match(page, /<details>\s*<summary>Credits<\/summary>[\s\S]*OpenStreetMap[\s\S]*Open Sans[\s\S]*<\/details>/);
  assert.match(page, /<video id="phone-film"[^>]*\bmuted\b[^>]*\bloop\b[^>]*\bplaysinline\b/);
  assert.doesNotMatch(page, /\u2014/, 'no em dashes');
});

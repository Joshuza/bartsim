// The map on the screens by the doors names the stations in small type, its own line's in white and the rest in grey, as
// BART's screen does. Each name stands nearer to its own dot than to any other, or it is left out: at El Cerrito
// Plaza, North Berkeley stood under Ashby. The way the train runs turns the arrow only, so no name depends on it. Run with: npm test
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { screenWidth } from '../test/mapType.js';
import { screenNames } from '../src/trainSigns.js';

const map = JSON.parse(readFileSync(new URL('../../assets/map/bart_map.json', import.meta.url), 'utf8'));
const widthOf = screenWidth;
const meet = (a, b) => a.x0 < b.x1 && b.x0 < a.x1 && a.y0 < b.y1 && b.y0 < a.y1;

const away = (box, { x, y }) => Math.hypot(Math.max(box.x0 - x, 0, x - box.x1), Math.max(box.y0 - y, 0, y - box.y1));
const lines = [...new Set(map.legs.flatMap((leg) => leg.lines))];
const stopsOf = (line) => [...new Set(map.legs.filter((leg) => leg.lines.includes(line)).flatMap((leg) => [leg.a, leg.b]))];
const NO_ROOM = 'K10'; // 12th St: its dot is 2 to 3 pixels from 19th St and Lake Merritt, and to the left the name would cover West Oakland
const MAP_WIDTH = 326; // trainSigns.js
const MOST_LEFT_OUT = 3; // others on one screen, where the large name and the bubble of the next stop take their room

for (const line of lines) test(`${line} line, every next stop: each name is nearest its own dot, no two names meet, and few are left out`, () => {
  for (const next of stopsOf(line)) {
    const { names, onScreen, own, dots } = screenNames(map, line, next, widthOf);
    const at = `next stop ${map.stations[next].name}`;
    for (const n of names) {
      assert.equal(n.own, own.has(n.id), `${at}, ${n.text}: white only on the own line`);
      assert.ok(n.kind === 'next' || (n.x0 >= 0 && n.x1 <= MAP_WIDTH), `${at}: ${n.text} runs off the map`);
      if (n.kind !== 'small') continue;
      const mine = away(n, dots.find((dot) => dot.id === n.id));
      for (const dot of dots) if (dot.id !== n.id) assert.ok(away(n, dot) > mine, `${at}: ${n.text} is ${mine.toFixed(1)} px from its own dot and ${away(n, dot).toFixed(1)} px from ${map.stations[dot.id].name}`);
    }
    names.forEach((a, i) => names.slice(i + 1).forEach((b) => assert.ok(!meet(a, b), `${at}: ${a.text} meets ${b.text}`)));
    const left = onScreen.filter((id) => id !== NO_ROOM && !names.some((n) => n.id === id)).map((id) => map.stations[id].name);
    assert.ok(left.length <= MOST_LEFT_OUT, `${at}: left out ${left.join(', ')}`);
    assert.ok(names.some((n) => n.own) && names.some((n) => !n.own), `${at}: both kinds of name`);
  }
});

test('in small type the airports go by their codes, as on the screen in the cars', () => {
  const { names } = screenNames(map, 'green', 'S20', widthOf);
  const texts = names.map((n) => n.text);
  assert.ok(texts.includes('OAK') && texts.includes('SFO'), texts.join(', '));
  assert.ok(!texts.includes('Oakland International Airport'));
});

// Any key skips the walk to the other cab at SFO. One held since before the walk, which repeats by itself, does not.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { STOP } from '../src/config.js';
import { createRun, finishEndChange } from '../src/run.js';
import { createTrack } from '../src/track.js';

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8');
const track = createTrack(JSON.parse(read('../../assets/sf/centerline_red.json')));
const listener = read('../src/game.js').match(/window\.addEventListener\(\s*'keydown',\s*(\(event\) => \{[\s\S]*?finishEndChange\(run\)[\s\S]*?\n    \}),/)[1];

function skips(repeat) {
  const run = createRun(track, { operation: 'semi' });
  run.endChange = { station: track.stations[0], leftS: STOP.changeEndsS - 1 / 60, turned: true };
  const heard = new Function('run', 'menus', 'finishEndChange', 'swallowKey', `return ${listener};`)(run, { driving: () => true }, finishEndChange, () => {});
  heard({ code: 'ArrowLeft', key: 'ArrowLeft', repeat });
  return run.endChange === null;
}

test('a new key press skips the walk, a held key does not', () => {
  assert.equal(skips(false), true);
  assert.equal(skips(true), false);
});

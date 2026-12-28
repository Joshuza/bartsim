// The voices on board: their level, and how far the train dips under them.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { AUDIO, setTrain } from '../src/config.js';
import { LEGACY } from '../src/trains.js';

test('the voices on the train are 4 to 5 dB quieter than they were', () => {
  assert.ok(AUDIO.mixDb.train_voice <= 3);
  assert.ok(LEGACY.sound.levels.mixDb.train_voice <= 4);
});

test('the train dips further under a line on the legacy train', () => {
  const usual = AUDIO.speechDuckDb;
  try {
    setTrain('legacy');
    assert.equal(AUDIO.speechDuckDb, usual + 3);
  } finally {
    setTrain('fotf');
  }
  assert.equal(AUDIO.speechDuckDb, usual, 'the current train has its own back');
});

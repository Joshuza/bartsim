// The film grade (assets/grade/film.cube, made by pipeline/film_grade.py) must leave light greys grey.
// It once turned grey 180 into (202, 203, 192), so every grey station read beige. The table's grey axis is
// read straight from its entries: red, green and blue equal on the way in.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const LIGHT_FROM = 0.55; // darker greys keep the film's teal shadows
const MOST_OFF = 0.04; // red and blue within 4% of green: about what Cab Cam shows on a station's white walls

test('the film grade keeps light greys grey', () => {
  const text = readFileSync(new URL('../../assets/grade/film.cube', import.meta.url), 'utf8');
  const size = Number(text.match(/^LUT_3D_SIZE (\d+)/m)[1]);
  const rows = text.split('\n').filter((line) => /^[-\d]/.test(line)).map((line) => line.split(' ').map(Number));
  assert.equal(rows.length, size ** 3);
  for (let i = Math.ceil(LIGHT_FROM * (size - 1)); i < size; i++) {
    const [r, g, b] = rows[i + i * size + i * size * size]; // red varies fastest
    const grey = Math.round((255 * i) / (size - 1));
    assert.ok(Math.abs(r / g - 1) <= MOST_OFF, `grey ${grey}: red over green ${(r / g).toFixed(3)}`);
    assert.ok(Math.abs(b / g - 1) <= MOST_OFF, `grey ${grey}: blue over green ${(b / g).toFixed(3)}`);
  }
});

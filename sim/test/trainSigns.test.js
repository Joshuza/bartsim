import assert from 'node:assert/strict';
import { test } from 'node:test';
import { drawSillSign, otherService, otherWords, signWords } from '../src/trainSigns.js';

const stations = [{ name: 'Ashby' }, { name: 'Downtown Berkeley' }, { name: 'Richmond' }];

test('the signs inside the cars name the station the train stands at, then the next one', () => {
  assert.deepEqual(signWords({ phase: 'doors_closing', target: 1 }, stations), { heading: 'BOARDING', station: 'Ashby' });
  assert.deepEqual(signWords({ phase: 'running', target: 1 }, stations), { heading: 'NEXT STATION', station: 'Downtown Berkeley' });
  assert.deepEqual(signWords({ phase: 'dwell', target: 2 }, stations), { heading: 'BOARDING', station: 'Downtown Berkeley' });
});

test('the signs name the last station once the run has finished', () => {
  assert.equal(signWords({ phase: 'finished', target: 3 }, stations).station, 'Richmond');
});

test('a train on the other track has its own line, destination and next station', () => {
  const southbound = { line: 'Yellow-S', destination: 'SFO Airport', standing: true, stationName: 'Montgomery Street', nextStop: null };
  assert.deepEqual(otherService(southbound), { line: 'Yellow', destination: 'SFO Airport' });
  assert.deepEqual(otherWords(southbound), { heading: 'BOARDING', station: 'Montgomery St' });
  const running = { ...southbound, standing: false, stationName: null, nextStop: { name: 'Powell Street', toStopM: 300 } };
  assert.deepEqual(otherWords(running), { heading: 'NEXT STATION', station: 'Powell St' });
  assert.equal(otherWords({ ...running, nextStop: null }).station, 'SFO Airport');
});

test("another train's destination is written as BART writes it, not as the timetable does", () => {
  const green = { line: 'Green-N', destination: 'Berryessa / North San Jose', standing: false, stationName: null, nextStop: null };
  assert.equal(otherService(green).destination, 'Berryessa/North San Jose');
  assert.equal(otherWords(green).station, 'Berryessa/North San Jose');
  assert.equal(otherService({ ...green, destination: 'Dublin / Pleasanton' }).destination, 'Dublin/Pleasanton');
  assert.equal(otherService({ ...green, destination: 'Pittsburg / Bay Point' }).destination, 'Pittsburg/Bay Point');
});

// The station name on the panel above the end doors is centred.
test('the sign over the end doors centres the station; a sign with a line square starts after it', async () => {
  const { ledLayout } = await import('../src/trainSigns.js');
  const box = { x: 512, y: 128, w: 512, h: 80 };
  assert.deepEqual(ledLayout(box, null), { align: 'center', x: 768, width: 484 });
  const squared = ledLayout(box, '#ff0000');
  assert.equal(squared.align, 'left');
  assert.ok(squared.x >= box.x + box.h * 0.8);
});

// The screens list where the other lines at the next stop go, as the demo of BART's own screen code shows at
// MacArthur on a Yellow Line train to Millbrae: Richmond (red and orange), then Warm Springs (orange).
test('the map screen lists transfers by where the other lines go, past the own line ends, busiest first', async () => {
  const { terminals, transfersAt } = await import('../src/trainSigns.js');
  const at = (name) => ({ name, x: 0, y: 0 });
  const map = {
    stations: { R: at('Richmond'), M: at('MacArthur'), B: at('Millbrae'), W: at('Warm Springs/South Fremont'), A: at('Antioch') },
    legs: [
      { a: 'R', b: 'M', lines: ['red', 'orange'] },
      { a: 'M', b: 'B', lines: ['red', 'yellow'] },
      { a: 'M', b: 'W', lines: ['orange'] },
      { a: 'A', b: 'M', lines: ['yellow'] },
    ],
  };
  assert.deepEqual(terminals(map).yellow.sort(), ['Antioch', 'Millbrae']);
  assert.deepEqual(transfersAt(map, 'yellow', ['red', 'orange']), [
    { end: 'Richmond', along: ['red', 'orange'] },
    { end: 'Warm Springs/South Fremont', along: ['orange'] },
  ]);
});

// The records-request demo (r/Bart 1yhenu2, frames at 20, 60, 100, 140 s): the arrow in the
// position bubble points the way the train runs, down going south through Oakland, left at West Oakland.
test('the map bubble points along the own line toward where the train is going, and into the last stop', async () => {
  const { heading } = await import('../src/trainSigns.js');
  const map = {
    stations: { R: { x: 0, y: 10 }, M: { x: 0, y: 0 }, B: { x: -10, y: 0 }, A: { x: 10, y: 0 } },
    legs: [
      { a: 'R', b: 'M', lines: ['red'] },
      { a: 'M', b: 'B', lines: ['red'] },
      { a: 'M', b: 'A', lines: ['yellow'] },
    ],
  };
  assert.deepEqual(heading(map, 'red', 'M', 'B'), [-1, 0]);
  assert.deepEqual(heading(map, 'red', 'M', 'R'), [0, 1]);
  assert.deepEqual(heading(map, 'red', 'B', 'B'), [-1, 0]);
  assert.equal(heading(map, 'red', 'M', null), null);
});

// The legacy cars' sign on the sill had green capitals only.
test('a legacy car names the destination in capitals, without a square in the colour of its line', () => {
  const words = [];
  const fills = [];
  const g = { fillText: (text) => words.push(text), fillRect() { fills.push(this.fillStyle); } };
  drawSillSign({ getContext: () => g }, { line: 'Red', destination: 'Millbrae' });
  assert.deepEqual(words, ['MILLBRAE']);
  assert.ok(fills.every((colour) => colour === '#000'), 'nothing but black is filled');
});

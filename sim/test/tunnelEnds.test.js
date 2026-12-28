// No sky through the far end of the tunnel that is drawn.
import assert from 'node:assert/strict';
import test from 'node:test';
import { createTunnelEnds, tunnelEnd } from '../src/tunnelEnds.js';

const LINE = { start: -4000, length: 9000 };
const OPEN = [[1000, 2000], [5000, 6000]];

test('the panel stands at the end of what is drawn, inside the tunnel', () => {
  assert.equal(tunnelEnd(OPEN, 3000, 1, 600, LINE), 3595);
  assert.equal(tunnelEnd(OPEN, 3000, -1, 300, LINE), 2705);
});

test('where the drawn line ends in the open, the next mouth is closed', () => {
  assert.equal(tunnelEnd(OPEN, 1200, 1, 600, LINE), 2040);
  assert.equal(tunnelEnd(OPEN, 1500, -1, 300, LINE), 960);
  assert.equal(tunnelEnd(OPEN, 5990, -1, 300, LINE), 4960);
});

test('it stands past a station, never across its hall', () => {
  assert.equal(tunnelEnd(OPEN, 3000, 1, 600, LINE, [[3500, 3700]]), 3740);
  assert.equal(tunnelEnd(OPEN, 3000, -1, 300, LINE, [[2600, 2800]]), 2560);
});

test('it stands at the end of the piece drawn there, which is drawn whole', () => {
  const pastM = (place, dir) => (dir > 0 ? 3750 - place : place - 2500);
  assert.equal(tunnelEnd(OPEN, 3000, 1, 600, LINE, [], pastM), 3745);
  assert.equal(tunnelEnd(OPEN, 3000, -1, 300, LINE, [], pastM), 2505);
});

test('a line may start below zero', () => assert.equal(tunnelEnd([[1000, 2000]], -1000, 1, 600, LINE), -405));

test('none in open air, past the ends of the line or too far to see', () => {
  assert.equal(tunnelEnd([[0, 9000]], 3000, 1, 600, LINE), null);
  assert.equal(tunnelEnd(OPEN, 8800, 1, 600, LINE), null);
  assert.equal(tunnelEnd([[1000, 8000]], 1100, 1, 600, LINE), null);
});

test('a short tunnel keeps the daylight at its other end', () => {
  assert.equal(tunnelEnd([[1000, 2000], [2100, 6000]], 1300, 1, 600, LINE), null);
  assert.equal(tunnelEnd([[1000, 2000], [2100, 6000]], 1450, 1, 600, LINE), null);
});

test('the panel faces along the track, and is gone deep in a tunnel and beside the camera', () => {
  const track = { ...LINE, at: (s, out = []) => Object.assign(out, [s * 0.6, 3, -s * 0.8]) };
  const ends = createTunnelEnds(track, OPEN, []);
  const [ahead] = ends.group.children;
  ends.update(3000, 3000, 600, 300, true);
  assert.ok(ahead.visible);
  assert.ok(Math.abs(Math.sin(ahead.rotation.y) - 0.6) < 1e-6 && Math.abs(Math.cos(ahead.rotation.y) + 0.8) < 1e-6);
  ends.update(3000, 3590, 600, 300, true);
  assert.equal(ahead.visible, false);
  ends.update(3000, 3000, 600, 300, false);
  assert.ok(ends.group.children.every((m) => !m.visible));
});

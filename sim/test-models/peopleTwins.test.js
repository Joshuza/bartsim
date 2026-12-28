// The crowd at a busy stop, as the game places it (src/people.js): no one stands or sits near their double, and a
// platform side does not all face one way.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import * as THREE from 'three';
import { onStraightTrack, routeOf } from './peopleStage.js';

const APART_M = 8;
const STOPS = ['Embarcadero', 'Montgomery Street', 'Powell Street', 'Downtown Berkeley'];

for (const way of ['north', 'south']) {
  test(`going ${way} at 17:30, look-alikes wait ${APART_M} m apart and headings differ`, async () => {
    const route = routeOf(way);
    for (const name of STOPS) {
      const station = route.stations.find((s) => s.name === name);
      const { scene, people } = await onStraightTrack(station, route, '17:30');
      const run = { clock: 0, target: route.stations.indexOf(station) + 1, service: { line: 'Red' }, train: { s: route.stopPoint(station) - 100, v: 0 }, phase: 'running', doors: 'closed' };
      for (let i = 0; i <= 3 * 30; i++) people.update({ ...run, clock: i / 30 }, [], new THREE.PerspectiveCamera());

      const waiting = people.where().filter((p) => p.station === name && p.state === 'waiting');
      assert.ok(waiting.length > 60, `${name}: only ${waiting.length} wait, which tells little`);
      waiting.forEach((a, i) => waiting.slice(0, i).forEach((b) => {
        const off = Math.hypot(a.s - b.s, a.l - b.l);
        if (a.variant === b.variant) assert.ok(off >= APART_M, `${name}: look ${a.variant} twice, ${off.toFixed(1)} m apart at s ${a.s.toFixed(1)}`);
      }));

      for (const side of ['near', 'far']) {
        const yaws = waiting.filter((p) => p.side === side && !/sit/.test(p.clip)).map((p) => scene.getObjectById(p.id).rotation.y);
        if (yaws.length < 20) continue; // a few can face one way by chance
        const mean = (of) => yaws.reduce((sum, yaw) => sum + of(yaw), 0) / yaws.length;
        const together = Math.hypot(mean(Math.cos), mean(Math.sin)); // 1: all face exactly one way
        assert.ok(together > 0.4 && together < 0.87, `${name}, ${side} side: headings together ${together.toFixed(2)}`);
      }
    }
  });
}

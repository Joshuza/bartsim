// The real cab in both ends of every passing train, and in the player's own front seen from outside.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { DoubleSide, FrontSide, Group, Mesh, MeshStandardMaterial, Vector3 } from 'three';
import { createPassingCab } from '../src/passingCab.js';

const car = (z) => {
  const group = new Group();
  group.position.z = z;
  group.add(Object.assign(new Mesh(), { name: 'cab_from_outside' }));
  group.updateMatrixWorld();
  return group;
};
const at = () => ({ cabSetBackM: 0.075, cabNarrower: 0.04, cabBox: { depthM: 2.15 }, cabSky: 6 });
const standsIn = (group) => group.getObjectByName('cab_from_outside').visible;

test('each end car has its own whole cab for good, far or near, so nothing swaps in view, and nobody in it', () => {
  const interior = new Group();
  interior.add(Object.assign(new Mesh(), { name: 'cab_wiper' }), Object.assign(new Mesh(undefined, new MeshStandardMaterial()), { name: 'cab_body' }));
  const passing = createPassingCab(interior, at());
  const ends = [car(20), car(500)];
  for (const end of ends) passing.fit(end);

  const cabs = ends.map((end) => end.getObjectByName('passing_cab'));
  assert.ok(cabs[0] && cabs[1] && cabs[0] !== cabs[1]);
  assert.deepEqual(ends.map(standsIn), [false, false], 'the plain boxes are never seen');
  assert.ok(cabs.every((cab) => cab.children.length === interior.children.length) && !('operators' in passing), 'the cab and nothing else: nobody in it');
  const body = cabs.map((cab) => cab.getObjectByName('cab_body'));
  assert.ok(body[0].geometry === body[1].geometry, 'one shape on the graphics card');
  assert.ok(body[0].material === body[1].material, 'and one light for all');
  assert.equal(cabs[0].getObjectByName('cab_wiper').visible, false, 'the outside of the car has the wiper');
  assert.equal(interior.children[0].visible, true, 'our own cab is left as it is');
  assert.equal(passing.cab.parent, null);
});

test('the front of the cab is set back from the nose and its back wall stays', () => {
  const { cab } = createPassingCab(new Group(), at());
  cab.updateMatrixWorld();
  assert.ok(new Vector3(0, 0, -0.06).applyMatrix4(cab.matrixWorld).z < -0.13);
  assert.ok(Math.abs(new Vector3(0, 0, -2.15).applyMatrix4(cab.matrixWorld).z + 2.15) < 1e-9, 'or the lit wall of the saloon shows before it');
});

test('the cab is drawn from both sides and takes more of the sky, and the driven cab stays as it is', () => {
  const interior = new Group();
  const own = new MeshStandardMaterial({ name: 'legacy_cab_lit_baked', emissiveIntensity: 0.28, envMapIntensity: 0.2 });
  interior.add(new Mesh(undefined, own));
  const passing = createPassingCab(interior, at(), []);
  passing.showIn(car(20));
  const { material } = passing.cab.children[0];
  assert.ok(Number(material.defines.BEHIND_WINDSHIELD) < 0.2, 'our headlight does not make a white room of it');
  assert.equal(own.defines?.BEHIND_WINDSHIELD, undefined);
  assert.equal(material.side, DoubleSide);
  assert.equal(material.emissiveIntensity, 0.28);
  assert.ok(material.envMapIntensity > 0.2);
  assert.deepEqual([own.side, own.envMapIntensity], [FrontSide, 0.2]);
});

test('our own train has a cab at its tail as well as its front, each its own, and both go back in our own cab', () => {
  const lead = car(20), tail = car(-180), interior = new Group();
  const front = createPassingCab(interior, at()), back = createPassingCab(interior, at());
  front.showIn(lead);
  back.showIn(tail);
  assert.ok(lead.getObjectByName('passing_cab') && tail.getObjectByName('passing_cab'), 'through the tail windshield one sees a cab, not the seats behind it');
  assert.notEqual(front.cab, back.cab);
  assert.deepEqual([standsIn(lead), standsIn(tail)], [false, false]);
  const turned = car(-180); // after a change of ends another car is at the tail
  back.showIn(turned);
  assert.deepEqual([tail.getObjectByName('passing_cab'), standsIn(tail)], [undefined, true]);
  assert.ok(turned.getObjectByName('passing_cab'));
  front.showIn(null);
  back.showIn(null);
  assert.deepEqual([front.cab.parent, back.cab.parent], [null, null]);
});

test('back in our own cab the lead car has its plain boxes again', () => {
  const lead = car(20), passing = createPassingCab(new Group(), at(), []);
  passing.showIn(lead);
  assert.equal(standsIn(lead), false, 'the whole cab is seen from outside');
  passing.showIn(null);
  assert.equal(passing.cab.parent, null);
  assert.equal(standsIn(lead), true);
});

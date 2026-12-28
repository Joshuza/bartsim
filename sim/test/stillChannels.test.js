// scripts/still-channels.mjs: which animation channels of people.glb it drops, shortens or keeps.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { Document } from '@gltf-transform/core';
import { trimStill } from '../scripts/still-channels.mjs';

/** One node at rest scale 1 and rotation identity, and clips that each give it the keys asked for. */
function docWith(clips) {
  const doc = new Document();
  const buffer = doc.createBuffer();
  const node = doc.createNode('bone');
  const times = doc.createAccessor().setType('SCALAR').setArray(new Float32Array([0, 0.5, 1])).setBuffer(buffer);
  for (const [name, path, values] of clips) {
    const output = doc.createAccessor().setType(path === 'rotation' ? 'VEC4' : 'VEC3').setArray(new Float32Array(values)).setBuffer(buffer);
    const sampler = doc.createAnimationSampler().setInput(times).setOutput(output);
    const channel = doc.createAnimationChannel().setTargetNode(node).setTargetPath(path).setSampler(sampler);
    doc.createAnimation(name).addSampler(sampler).addChannel(channel);
  }
  return doc;
}
const keys = (doc, name) => doc.getRoot().listAnimations().find((a) => a.getName() === name).listChannels()
  .map((c) => c.getSampler().getInput().getCount());

test('a channel that only restates the rest pose goes', async () => {
  const doc = docWith([['idle', 'rotation', [0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1]]]);
  assert.deepEqual(await trimStill(doc), { dropped: 1, shortened: 0, kept: 0 });
  assert.deepEqual(keys(doc, 'idle'), []);
});

test('a still turn the bone does not rest in keeps two keys (a finger held in a grip)', async () => {
  const q = [0, 0, Math.sin(0.4), Math.cos(0.4)];
  const doc = docWith([['phone', 'rotation', [...q, ...q, ...q]]]);
  assert.deepEqual(await trimStill(doc), { dropped: 0, shortened: 1, kept: 0 });
  assert.deepEqual(keys(doc, 'phone'), [2]);
});

test('a rotation written as its negative still counts as rest', async () => {
  const doc = docWith([['idle', 'rotation', [0, 0, 0, -1, 0, 0, 0, -1, 0, 0, 0, -1]]]);
  assert.equal((await trimStill(doc)).dropped, 1);
});

test('a rest channel stays when another clip moves it away from rest (the phone shown in one clip only)', async () => {
  const doc = docWith([
    ['phone', 'scale', [1, 1, 1, 1, 1, 1, 1, 1, 1]],
    ['idle', 'scale', [0.001, 0.001, 0.001, 0.001, 0.001, 0.001, 0.001, 0.001, 0.001]],
  ]);
  assert.deepEqual(await trimStill(doc), { dropped: 0, shortened: 2, kept: 0 });
  assert.deepEqual(keys(doc, 'phone'), [2]);
});

test('a moving channel is left as it is', async () => {
  const doc = docWith([['walk', 'translation', [0, 0, 0, 0.1, 0, 0, 0.2, 0, 0]]]);
  assert.deepEqual(await trimStill(doc), { dropped: 0, shortened: 0, kept: 1 });
  assert.deepEqual(keys(doc, 'walk'), [3]);
});

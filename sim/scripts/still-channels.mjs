// Trims the animation channels of a glb exported with every bone kept, in place:
//   node sim/scripts/still-channels.mjs FILE.glb
// Blender's glTF exporter, in NLA_TRACKS mode, cannot tell a bone keyed still from one not keyed at all. Told to drop
// bones that never move, it also drops fingers held in a grip all through a clip, which then show their bind pose
// (flat hands); told to keep them, it writes a full channel for every bone of every clip (people.glb 7.9 MB to 11.3).
// So people.glb is exported with every bone kept and trimmed here: a channel that never moves and stands where its
// bone rests anyway goes, unless another clip moves it (a phone shown in one clip and shrunk in the others); one
// that never moves but holds another pose keeps two keys; the rest stay as they are. Test: test/stillChannels.test.js.
import { NodeIO, PropertyType } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
import { dedup, prune } from '@gltf-transform/functions';
import { pathToFileURL } from 'node:url';

const STILL = 1e-4; // as the exporter's own test: no value moves more than this through the clip
const near = (a, b) => a.every((v, k) => Math.abs(v - b[k]) <= STILL);
const rest = (node, path) => ({ translation: node.getTranslation(), rotation: node.getRotation(), scale: node.getScale() })[path];

/** Trim doc's channels in place (see above); returns the counts. */
export async function trimStill(doc) {
  // First what each channel does; a node's channel that some clip takes away from rest (a phone shrunk to nothing)
  // stays in every clip, else a player that keeps the last pose (Blender, the riders bake) carries it into the next clip.
  const channels = [];
  const away = new Set();
  for (const animation of doc.getRoot().listAnimations()) {
    for (const channel of animation.listChannels()) {
      const node = channel.getTargetNode(), path = channel.getTargetPath();
      const output = channel.getSampler().getOutput();
      const size = output.getElementSize(), count = output.getCount();
      const values = output.getArray();
      const first = Array.from(values.slice(0, size));
      let still = true;
      for (let i = 1; i < count && still; i++) still = near(Array.from(values.slice(i * size, (i + 1) * size)), first);
      // a rotation and its negative are the same turn
      const atRest = path !== 'weights' && node && (near(first, rest(node, path)) || (path === 'rotation' && near(first.map((v) => -v), rest(node, path))));
      if (!(still && atRest)) away.add(`${node?.getName()}|${path}`);
      channels.push({ animation, channel, node, path, still, atRest, first, count });
    }
  }

  let dropped = 0, shortened = 0, kept = 0;
  for (const { animation, channel, node, path, still, atRest, first, count } of channels) {
    const sampler = channel.getSampler();
    if (still && atRest && !away.has(`${node?.getName()}|${path}`)) {
      animation.removeChannel(channel);
      animation.removeSampler(sampler);
      dropped++;
    } else if (still && count > 2) {
      const input = sampler.getInput(), output = sampler.getOutput();
      const times = input.getArray();
      sampler.setInput(doc.createAccessor().setType('SCALAR').setArray(new Float32Array([times[0], times[times.length - 1]])).setBuffer(input.getBuffer()));
      sampler.setOutput(doc.createAccessor().setType(output.getType()).setArray(new Float32Array([...first, ...first])).setBuffer(output.getBuffer()));
      shortened++;
    } else if (still) shortened++;
    else kept++;
  }
  // only the accessors the removed or shortened channels left behind; nodes, meshes and pictures are not touched
  await doc.transform(prune({ propertyTypes: [PropertyType.ACCESSOR] }), dedup({ propertyTypes: [PropertyType.ACCESSOR] }));
  return { dropped, shortened, kept };
}

if (import.meta.url === pathToFileURL(process.argv[1]).href) {
  const file = process.argv[2];
  if (!file) throw new Error('usage: node sim/scripts/still-channels.mjs FILE.glb');
  const io = new NodeIO().registerExtensions(ALL_EXTENSIONS);
  const doc = await io.read(file);
  const { dropped, shortened, kept } = await trimStill(doc);
  await io.write(file, doc);
  console.log(`${file}: ${dropped} still channels at rest dropped, ${shortened} still ones kept as two keys, ${kept} moving`);
}

// The Peninsula's cross passage doors and the arrows to them: a model of their own, no longer boxes in the tunnels.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';

const SF = new URL('../../assets/sf/', import.meta.url);
const places = JSON.parse(readFileSync(new URL('cross_passages.json', SF)));

function glb(path) {
  const raw = readFileSync(new URL(path, SF)), size = raw.readUInt32LE(12);
  return { raw, blob: 28 + size, doc: JSON.parse(raw.subarray(20, 20 + size)) };
}

const along = (track) => places.filter((p) => (p.track ?? 'north') === track);

for (const track of ['north', 'south']) {
  test(`every ${track}bound arrow points to a door 93 feet away, as its plate says`, () => {
    const doors = along(track).filter((p) => p.kind === 'door');
    assert.ok(doors.length > 80, `${doors.length} doors`);
    for (const p of along(track).filter((q) => q.kind.startsWith('arrow'))) {
      const away = Math.min(...doors.map((d) => (d.s - p.s) * (p.kind === 'arrow_north' ? 1 : -1)).filter((d) => d > 0));
      assert.ok(Math.abs(away - 93 * 0.3048) < 1.5, `the arrow at ${p.s} has its door ${away} m on`);
    }
  });

  test(`one amber lamp hangs over each ${track}bound door`, () => {
    const [doors, lamps] = ['door', 'lamp'].map((kind) => along(track).filter((p) => p.kind === kind));
    assert.equal(lamps.length, doors.length);
    for (const d of doors) assert.ok(lamps.some((l) => Math.abs(l.s - d.s) < 1.6), `the door at ${d.s}`);
  });
}

/** The numbers of one accessor of a file. */
function numbers({ raw, blob, doc }, index, wide) {
  const a = doc.accessors[index], v = doc.bufferViews[a.bufferView], at = blob + (v.byteOffset ?? 0) + (a.byteOffset ?? 0);
  const [size, read] = { 5123: [2, 'readUInt16LE'], 5125: [4, 'readUInt32LE'], 5126: [4, 'readFloatLE'] }[a.componentType];
  return Array.from({ length: a.count * wide }, (_, k) => raw[read](at + k * size));
}

/** The strip lamps of a tunnel file: whether each is drawn, and where its middle is (x, y, up). Each lamp has its own points. */
function stripLamps(file) {
  const { doc } = file;
  return doc.nodes.flatMap((node) => doc.meshes[node.mesh].primitives.filter((p) => doc.materials[p.material].name === 'tunnel_lamp').flatMap((p) => {
    const index = numbers(file, p.indices, 1), points = numbers(file, p.attributes.POSITION, 3), drawn = new Set();
    for (let k = 0; k < index.length; k += 3) if (index[k] || index[k + 1] || index[k + 2]) for (const v of index.slice(k, k + 3)) drawn.add(v);
    const lamps = index.length / p.extras.lampIndices, each = points.length / 3 / lamps;
    return Array.from({ length: lamps }, (_, lamp) => {
      const mine = Array.from({ length: each }, (_v, v) => lamp * each + v);
      const middle = [0, 1, 2].map((axis) => { const v = mine.map((k) => points[3 * k + axis] + (node.translation?.[axis] ?? 0)); return (Math.min(...v) + Math.max(...v)) / 2; });
      return { drawn: mine.filter((v) => drawn.has(v)).length > 1, at: [middle[0], -middle[2], middle[1]] };
    });
  }));
}

test('a strip lamp is dark only where an amber one hangs in its place', () => {
  const amber = places.filter((p) => p.kind === 'lamp').map((p) => p.at);
  for (const name of readdirSync(new URL('tunnels/', SF)).filter((n) => /^tunnel_(millbrae|peninsula)_.*(?<!\.web)\.glb$/.test(n))) {
    const lost = stripLamps(glb(`tunnels/${name}`)).filter((l) => !l.drawn && !amber.some((a) => Math.hypot(a[0] - l.at[0], a[1] - l.at[1], a[2] - l.at[2]) < 0.3));
    assert.equal(lost.length, 0, `${name}: ${JSON.stringify(lost.slice(0, 3))}`);
  }
});

test('every wall lamp is a lens with round ends, not a plain box', () => {
  for (const name of readdirSync(new URL('tunnels/', SF)).filter((n) => n.endsWith('.glb') && !n.endsWith('.web.glb'))) {
    const { doc } = glb(`tunnels/${name}`);
    for (const p of doc.meshes.flatMap((m) => m.primitives).filter((q) => doc.materials[q.material].name === 'tunnel_lamp')) {
      assert.ok(p.extras?.lampIndices > 36, `${name}: run blender/round_wall_lamps.py after a tunnel is built anew`);
    }
  }
});

test('the southbound walkway runs past every southbound door', () => {
  const { doc } = glb('tunnels/south_walkway.glb');
  const spans = doc.nodes.filter((n) => n.name.startsWith('south_walkway')).map((n) => n.extras);
  for (const d of along('south').filter((p) => p.kind === 'door')) assert.ok(spans.some((e) => e.s0 <= d.s && d.s <= e.s1), `the door at ${d.s}`);
});

test('the model has a copy for every place', () => {
  const { doc } = glb('cross_passages/cross_passages.glb');
  const copies = (kind) => doc.nodes.filter((n) => new RegExp(`^cross_passage_${kind}_(south_track_)?-?\\d`).test(n.name))
    .reduce((sum, n) => sum + doc.accessors[n.extensions.EXT_mesh_gpu_instancing.attributes.TRANSLATION].count, 0);
  for (const kind of ['door', 'lamp', 'arrow_north', 'arrow_south']) assert.equal(copies(kind), places.filter((p) => p.kind === kind).length, kind);
});

test('the paint gives off as much light as the wall beside it, and is not taken for a lamp', () => {
  const { doc } = glb('cross_passages/cross_passages.glb');
  for (const m of doc.materials.filter((x) => /^cross_passage(_south)?$/.test(x.name))) {
    assert.deepEqual(m.emissiveFactor, [1, 1, 1], m.name); // its picture holds the light: at 3 times a hundredth of it the doors went dark outside the headlights
    assert.ok((m.extensions?.KHR_materials_emissive_strength?.emissiveStrength ?? 1) <= 1, m.name);
    assert.notEqual(m.emissiveTexture.index, m.pbrMetallicRoughness.baseColorTexture.index);
  }
});

test('no plain yellow door or arrow is left in a Peninsula tunnel', () => {
  for (const name of readdirSync(new URL('tunnels/', SF)).filter((n) => /^tunnel_(millbrae|peninsula)_.*(?<!\.web)\.glb$/.test(n))) {
    const { raw, blob, doc } = glb(`tunnels/${name}`);
    for (const part of doc.meshes.flatMap((m) => m.primitives)) {
      if (!/tunnel_(sign_yellow|amber_light)/.test(doc.materials[part.material].name)) continue;
      const a = doc.accessors[part.indices], v = doc.bufferViews[a.bufferView], at = blob + (v.byteOffset ?? 0) + (a.byteOffset ?? 0);
      assert.ok(raw.subarray(at, at + a.count * (a.componentType === 5125 ? 4 : 2)).every((b) => b === 0), `${name} still draws them`);
    }
  }
});

test('no face of a wall lamp or its plate is longer than the lamp', () => {
  const LAMP_M = 1.4; // a corner once went to a signal box 57 m on, and the plate stood across the Oakland wye
  for (const name of readdirSync(new URL('tunnels/', SF)).filter((n) => n.endsWith('.glb') && !n.endsWith('.web.glb'))) {
    const file = glb(`tunnels/${name}`);
    for (const p of file.doc.meshes.flatMap((m) => m.primitives).filter((q) => /^tunnel_(lamp|housing)$/.test(file.doc.materials[q.material].name))) {
      const index = numbers(file, p.indices, 1), at = numbers(file, p.attributes.POSITION, 3);
      let longest = 0;
      index.forEach((a, k) => {
        const b = index[k % 3 === 2 ? k - 2 : k + 1];
        longest = Math.max(longest, Math.hypot(at[3 * a] - at[3 * b], at[3 * a + 1] - at[3 * b + 1], at[3 * a + 2] - at[3 * b + 2]));
      });
      assert.ok(longest < LAMP_M, `${name}: a face ${longest.toFixed(2)} m long`);
    }
  }
});

// The passengers' and staff's models for the tests, read in node.
import { readFileSync } from 'node:fs';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';

const FOLDER = process.env.PEOPLE_DIR ? `file://${process.env.PEOPLE_DIR}` : new URL('../../assets/people/', import.meta.url);

/** The people a model's list describes. */
export const readPeople = (name) => JSON.parse(readFileSync(new URL(`${name}.json`, FOLDER))).people;

globalThis.self ??= globalThis; // which the loader looks for
/** A model without its pictures, which node cannot read. */
export function loadModel(name) {
  const bytes = readFileSync(new URL(`${name}.glb`, FOLDER));
  const length = bytes.readUInt32LE(12);
  const gltf = JSON.parse(bytes.subarray(20, 20 + length));
  for (const key of ['images', 'textures', 'materials', 'extensionsUsed', 'extensionsRequired']) delete gltf[key];
  for (const mesh of gltf.meshes) for (const part of mesh.primitives) delete part.material;
  const text = JSON.stringify(gltf);
  const json = Buffer.from(text.padEnd(Math.ceil(text.length / 4) * 4));
  const rest = bytes.subarray(20 + length);
  const head = Buffer.alloc(20);
  head.write('glTF', 0);
  [2, 20 + json.length + rest.length, json.length].forEach((n, k) => head.writeUInt32LE(n, 4 + 4 * k));
  head.write('JSON', 16);
  const whole = Buffer.concat([head, json, rest]);
  return new GLTFLoader().parseAsync(whole.buffer.slice(whole.byteOffset, whole.byteOffset + whole.length), '');
}

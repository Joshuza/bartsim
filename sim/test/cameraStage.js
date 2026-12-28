// What the camera tests share (cameras.test.js, views.test.js): enough of a page for the cameras, and straight lines to ride along.
import { createTrack } from '../src/track.js';

const element = () => ({ addEventListener() {}, removeEventListener() {}, style: {}, clientWidth: 1440, clientHeight: 900 });
globalThis.window ??= { innerWidth: 1440, innerHeight: 900, addEventListener() {}, location: { search: '', href: 'http://localhost/' } };
globalThis.document ??= { createElement: element, addEventListener() {}, removeEventListener() {} };
globalThis.Worker ??= class { postMessage() {} addEventListener() {} }; // fastRays.js makes one
export const { createCameras } = await import('../src/cameras.js');

const usual = { front: [[0, 8, 8]], rear: [[0, 8, 8]] }; // Outside's angle with nothing in its way (views/pathTable.js)

/**
 * The cameras over a straight level line, with a canvas that takes real events and a clock the test turns.
 * @param {{type: string, s0: number, s1: number}[]} sections as in sections.json
 * @param {object[]} [stations] extra ones besides those at the two ends
 * openingTable: how far ahead the opening starts at each station (views/opening.js aheadHere), in place of the measured one
 */
export function stage(sections, stations = [], { calm = false, openingTable } = {}) {
  const lengthM = sections.at(-1).s1;
  const points = [];
  for (let s = 0; s <= lengthM; s += 2) points.push([s, s, 0, 0]);
  const stop = (name, s0, s1) => ({ name, s_center: (s0 + s1) / 2, s_platform_start: s0, s_platform_end: s1 });
  const data = { points, stations: [stop('A', 0, 213), ...stations, stop('B', lengthM - 213, lengthM)] };
  const canvas = new EventTarget();
  Object.assign(canvas, { style: {}, clientWidth: 1440, clientHeight: 900 });
  const clock = { t: 0 };
  const track = createTrack(data);
  const cameras = createCameras(canvas, track, { sections }, data, { now: () => clock.t, calm: () => calm, openingTable, path: { north: usual, south: usual } });
  return {
    cameras,
    canvas,
    track,
    /** Draw frames with the front at s, hz a second. */
    frames(n, s, change = null, hz = 60) {
      for (let i = 0; i < n; i++) {
        clock.t += 1 / hz;
        cameras.update(s, null, change);
      }
    },
    /** Where the camera is from the front of the train: x to its left, y over the rail, z ahead. */
    at: () => cameras.rig.worldToLocal(cameras.camera.position.clone()),
  };
}

export const open = (lengthM) => [{ type: 'at_grade', s0: 0, s1: lengthM }];

/** A block of a model, in the train's own directions. */
export async function block(cameras, [w, h, d], [x, y, z]) {
  const { BoxGeometry, Mesh, MeshBasicMaterial, Vector3 } = await import('three');
  const mesh = new Mesh(new BoxGeometry(w, h, d), new MeshBasicMaterial({ side: 2 }));
  mesh.position.copy(cameras.rig.localToWorld(new Vector3(x, y, z)));
  mesh.quaternion.copy(cameras.rig.quaternion);
  mesh.updateMatrixWorld();
  return mesh;
}

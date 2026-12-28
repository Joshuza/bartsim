// The passengers' and staff's clips as their files describe them, so a walker's standing foot keeps its place.
// The models' clips start a thirtieth of a second late, which held everyone still for that long at each turn of the loop,
// and run a quarter faster than people.json says. And some walks go off at an angle to the way the game takes the walker
// (31 degrees for the women, 46 for most of the staff), so the feet slid sideways under a body turned aside.
import * as THREE from 'three';

const UP = new THREE.Vector3(0, 1, 0);

/** Moves the times of a clip's keys, to start at 0 and end at `seconds`. */
function retime(tracks, seconds) {
  let first = Infinity;
  let last = 0;
  for (const { times } of tracks) {
    first = Math.min(first, times[0]);
    last = Math.max(last, times[times.length - 1]);
  }
  const rate = seconds / (last - first || 1); // one key alone stays at 0
  const made = new Map(); // tracks may share their times
  for (const track of tracks) {
    let times = made.get(track.times);
    if (!times) {
      times = new Float32Array(track.times.length);
      for (let i = 0; i < times.length; i++) times[i] = (track.times[i] - first) * rate;
      made.set(track.times, times);
    }
    track.times = times;
  }
}

/** The turn, in the space of the hips' parent, that makes a body face straight ahead (+z) over a whole clip. */
function straightens(hips, turns) {
  const legs = ['LeftUpLeg', 'RightUpLeg'].map((leg) => hips.getObjectByName(hips.name.replace('Hips', leg)));
  if (!legs.every(Boolean)) return new THREE.Quaternion(); // a body without them stays as it is, so the others still come
  const parent = hips.parent.getWorldQuaternion(new THREE.Quaternion());
  const q = new THREE.Quaternion();
  const [left, right] = legs.map((leg) => leg.getWorldPosition(new THREE.Vector3()));
  const across = left.sub(right).applyQuaternion(hips.getWorldQuaternion(q).invert()); // from the right leg to the left, seen from the hips
  const side = new THREE.Vector3();
  const sum = new THREE.Vector3();
  for (let i = 0; i < turns.values.length; i += 4) sum.add(side.copy(across).applyQuaternion(q.fromArray(turns.values, i)).applyQuaternion(parent));
  const back = q.setFromAxisAngle(UP, Math.atan2(sum.z, sum.x)); // +x is the left of one who faces +z
  return parent.clone().invert().multiply(back).multiply(parent);
}

/**
 * Puts a loaded clip right: as long as its file says, starting at once, and for a walk or a run with the body facing the way it goes.
 * @param {THREE.AnimationClip} clip changed in place; the arrays it may share with other clips are not
 * @param {{ duration_s: number, speed_mps?: number }} info its entry in people.json or staff.json
 * @param {THREE.Object3D} [hips] the body's top bone
 */
export function clipAsTold(clip, info, hips) {
  retime(clip.tracks, info.duration_s);
  clip.duration = info.duration_s;
  const [turns, places] = ['quaternion', 'position'].map((path) => clip.tracks.find((t) => t.name === `${hips?.name}.${path}`));
  if (!info.speed_mps || !turns) return clip;
  const turn = straightens(hips, turns);
  const q = new THREE.Quaternion();
  const at = new THREE.Vector3();
  turns.values = turns.values.slice();
  for (let i = 0; i < turns.values.length; i += 4) q.fromArray(turns.values, i).premultiply(turn).toArray(turns.values, i);
  if (!places) return clip;
  places.values = places.values.slice();
  for (let i = 0; i < places.values.length; i += 3) at.fromArray(places.values, i).applyQuaternion(turn).toArray(places.values, i);
  return clip;
}

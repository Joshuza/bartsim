// How one view gives way to another. Between two that fly round the train the camera glides across; for
// the rest the picture goes dark for a moment and comes back in the new place, which also hides the train's
// parts changing over. A player who asks for less motion gets the dark moment every time.
import * as THREE from 'three';

const GLIDE_S = 0.7;
const DARKEN_S = 0.12;
const LIGHTEN_S = 0.22;

/**
 * @param {{now: () => number, show: (share: number) => void, calm: () => boolean}} io
 *   now: seconds; show: how much of the picture is seen, 0 to 1; calm: less motion is asked for
 */
export function createMoves({ now, show, calm }) {
  const from = { position: new THREE.Vector3(), quaternion: new THREE.Quaternion(), zoom: 1 }; // in the lead car's frame
  const car = new THREE.Quaternion();
  let glideAt = null; // when the glide began
  let act = null; // what to do once it is dark
  let light = 1;
  let last = now();

  return {
    get waiting() {
      return act !== null;
    },
    /** Go dark, do this, and come back. One still waiting gives way to it. */
    fade(change) {
      act = change;
      glideAt = null;
    },
    /** Leave this change, if the picture is still going dark for it, and come back. */
    drop(change) {
      if (act === change) act = null;
    },
    /** Do this now, and slide the camera over from where it was. */
    glide(change, camera, rig, zoom) {
      if (calm()) return this.fade(change);
      rig.getWorldQuaternion(car).invert();
      from.position.copy(rig.worldToLocal(camera.position.clone()));
      from.quaternion.copy(camera.quaternion).premultiply(car);
      from.zoom = zoom;
      glideAt = now();
      act = null;
      change();
      return undefined;
    },
    cut() {
      act = null;
      glideAt = null;
      light = 1;
      show(1);
    },
    /** Once a frame, before the view is posed. */
    step() {
      const t = now();
      const passed = Math.min(Math.max(t - last, 0), 0.1);
      last = t;
      if (act === null && light === 1) return;
      light = act ? Math.max(light - passed / DARKEN_S, 0) : Math.min(light + passed / LIGHTEN_S, 1);
      if (light === 0 && act) {
        const change = act;
        act = null;
        change();
      }
      show(light);
    },
    /** Once a frame, after: what is left of a glide. Returns the zoom to draw with. */
    blend(camera, rig, zoom) {
      if (glideAt === null) return zoom;
      const p = Math.min((now() - glideAt) / GLIDE_S, 1);
      if (p === 1) glideAt = null;
      const left = 1 - p * p * (3 - 2 * p);
      camera.position.lerp(rig.localToWorld(from.position.clone()), left);
      camera.quaternion.slerp(rig.getWorldQuaternion(car).multiply(from.quaternion), left);
      return zoom + (from.zoom - zoom) * left;
    },
  };
}

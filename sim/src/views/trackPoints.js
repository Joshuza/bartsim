// Points beside the track for the views: from metres ahead, left and up to the world, and back.
import * as THREE from 'three';

const UP = new THREE.Vector3(0, 1, 0);

/** @param {object} track from createTrack */
export function createTrackPoints(track) {
  const tangent = new THREE.Vector3(); // along the track where a point was last asked for, level
  const left = new THREE.Vector3(); // and to its left
  const middle = new THREE.Vector3();
  const away = new THREE.Vector3();
  const point = [0, 0, 0];

  /** The track at arclength s, leaving its directions in tangent and left. */
  function frameAt(s, out) {
    tangent.fromArray(track.at(s + 1, point)).sub(out.fromArray(track.at(s - 1, point)));
    tangent.y = 0;
    left.crossVectors(UP, tangent.normalize()).normalize();
    return out.fromArray(track.at(s, point));
  }

  return {
    tangent,
    left,
    frameAt,

    /**
     * The world point a metres ahead of the front at s, l metres left of the track centre, h above
     * rail. Past the end of the track ahead it carries on straight: beyond a reversal's fold the
     * chained centerline runs back the way it came, so a point there would be behind the train.
     */
    at(s, [a, l, h], out) {
      const last = track.endAhead(s) - 1; // a metre short, so the tangent does not span the fold
      frameAt(Math.min(s + a, last), out).addScaledVector(left, l).addScaledVector(UP, h);
      return s + a > last ? out.addScaledVector(tangent, s + a - last) : out;
    },

    /** Metres left of the track at s and above its rail, of a world position. Leaves left and tangent at s. */
    off(position, s) {
      frameAt(s, middle);
      away.subVectors(position, middle);
      return [away.dot(left), away.y];
    },
  };
}

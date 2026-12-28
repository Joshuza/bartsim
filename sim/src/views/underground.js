// Where Outside stands in a tunnel: over the track, past an end of the train, which fills the rest of it.
// At an underground stop it stands on the platform (places.js). It has ROOM_M free round it everywhere, to the walls, the
// ceiling, the columns and the train (test/cameraRoom.test.js). There is no room to go round the train in either, so a drag
// looks round from where it stands.
import * as THREE from 'three';
import { TRAIN } from '../config.js';
import { softZoom } from './orbit.js';

/** Free round the camera wherever it stands underground. */
export const ROOM_M = 1;
/** How far it stands past the end of the train: at first, and as near and as far as a scroll takes it. */
// From 60 m the train's end is in sight at 99 of 100 places. Farther off it is a speck, and from 86 m the tunnel is not drawn (config.js MODELS).
export const PAST_END_M = { first: 15, nearest: 5, farthest: 60 };
/** Over the rail: the camera's height, and what it looks at on the end of the train. Montgomery's ceiling, the lowest, leaves 2.5 m. */
export const EYE_M = 2.2;

/** @param {ReturnType<import('./trackPoints.js').createTrackPoints>} points */
export function createUnderground(track, points) {
  const target = new THREE.Vector3();
  let pastEndM = PAST_END_M.first;
  return {
    /** Look at one end of the train, its front or its rear, from over the track past it. Returns the track under the camera. */
    stand(camera, front, ahead) {
      const [end, side] = ahead ? [front, 1] : [front - TRAIN.lengthM, -1];
      const s = Math.min(Math.max(end + side * pastEndM, track.start + 1), track.length - 1);
      points.at(s, [0, 0, EYE_M], camera.position);
      camera.lookAt(points.at(end, [0, 0, EYE_M], target));
      return s;
    },
    zoomBy(times) {
      pastEndM = softZoom(pastEndM, times, [PAST_END_M.nearest, PAST_END_M.farthest]);
    },
    reset() {
      pastEndM = PAST_END_M.first;
    },
  };
}

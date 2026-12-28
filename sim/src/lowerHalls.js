// The lower halls of 12th St and 19th St, which have a platform on each of two floors. A station's probe
// (stationProbe.js) hangs in the upper hall, so the polished floor downstairs had the wrong hall's picture to mirror. Each
// of these has a second probe over its lower track, and the whole station mirrors the one of the floor the camera is on:
// the other floor is out of sight but for the stairs.
// below: the height between the two; spot and hall as in stationProbeSpots.js and stationHalls.js. Measured by
// scripts/lowerHalls.mjs.
import { SPOTS } from './stationProbeSpots.js';

export const LOWER_HALLS = {
  'red_12th_street_oakland_city_center': { below: 1.8, spot: [14418.3, -0.9, -7387.3], hall: { along: [-0.4417, 0.8972], min: [-9.2, -1.5, -119.4], max: [2.2, 2.2, 117.5] } },
  'red_19th_street_oakland': { below: -3.7, spot: [14676.3, -6.4, -7909], hall: { along: [-0.4431, 0.8965], min: [-9.2, -1.4, -119.5], max: [2.3, 2.2, 118.2] } },
};

/** The lower hall of the station whose probe hangs at `spot` (an entry of SPOTS), or null. @param {number[] | null} spot */
export function lowerHallFor(spot) {
  const key = Object.keys(LOWER_HALLS).find((k) => SPOTS[k] === spot);
  return key ? LOWER_HALLS[key] : null;
}

/**
 * The hall a station mirrors with the camera at this height, its probe's picture given to the station's materials.
 * @param {import('three').Object3D} root the station's model, after stationProbe.js @param {number} y the camera's height
 * @returns {{probe: object, probeAt: object, hallBox: object | null}}
 */
export function hallInUse(root, y) {
  const { lower } = root.userData;
  if (!lower) return root.userData;
  const hall = lower.taken && y < lower.below ? lower : root.userData;
  if (lower.shown !== hall) {
    for (const m of lower.materials) m.envMap = hall.probe.texture; // the same kind and size of texture: no new shader
    lower.shown = hall;
  }
  return hall;
}

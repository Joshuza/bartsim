// The hall round each station's reflection probe, for the stations with a polished floor: where its picture is
// mirrored from (placeLight.js). along: the way along the track there, level, [x, z]; min and max: the box's sides as
// [across, up, along] in metres from the probe's spot (stationProbeSpots.js), across = up x along.
// Written by scripts/stationHalls.mjs, which says how they are measured. A station not listed keeps placeLight.js HALL_BOX.
import { SPOTS } from './stationProbeSpots.js';

export const HALLS = {
  'embarcadero': { along: [0.7089, -0.7054], min: [-6.3, -1.5, -103.7], max: [8.6, 2.1, 102.6] },
  'glen_park': { along: [0.7684, -0.6399], min: [-1.9, -2.9, -107.2], max: [5, 5.7, 108.2] },
  'montgomery': { along: [0.7087, -0.7055], min: [-9.5, -1.5, -115.6], max: [9.5, 2.3, 99.2] },
  'red_12th_street_oakland_city_center': { along: [0.4417, -0.8972], min: [-6.5, -1.5, -120.4], max: [9.5, 2.2, 116.5] },
  'red_19th_street_oakland': { along: [0.4432, -0.8964], min: [-6.5, -1.9, -132.4], max: [8.9, 5.5, 105.3] },
  'red_ashby': { along: [0.288, -0.9576], min: [-8.2, -1.5, -117.1], max: [7.7, 5.7, 117.2] },
  'red_downtown_berkeley': { along: [-0.0962, -0.9954], min: [-8.8, -1.5, -102.5], max: [8, 6, 110.4] },
  'red_north_berkeley': { along: [-0.8844, -0.4668], min: [-8.7, -1.1, -109.6], max: [6.1, 1.7, 110] },
  'red_san_francisco_international_airport_concourse': { along: [-0.9563, 0.2923], min: [-7.7, -1.5, -12], max: [13.8, 2.7, 11.4] },
};

/** The box of the station whose probe hangs at `spot` (an entry of SPOTS), or null. @param {number[] | null} spot */
export function hallFor(spot) {
  const key = Object.keys(SPOTS).find((k) => SPOTS[k] === spot);
  return (key && HALLS[key]) ?? null;
}

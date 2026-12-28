// Where each station's reflection probe hangs (stationProbe.js): [x, y, z] in the scene, by the model's file name.
// Written by scripts/stationProbeSpots.mjs: the middle of the station where that is open air, else the nearest place
// along the track that is. In the plain middle the probes of eight stations stood in a stair, a room or a floor, saw only
// the backs of faces, which draw as nothing, and the platform reflected a black room.
export const SPOTS = {
  '16th_mission': [1364.6, 1.2, -3158.6],
  '24th_mission': [1471.6, 13.8, -1753.8],
  'balboa_park': [-1081.4, 63.5, 1682.9],
  'civic_center': [1885.3, 0.9, -4727.5],
  'embarcadero': [3381.3, -10.6, -6211.3],
  'glen_park': [144.9, 36.2, 409.2],
  'montgomery': [2977.5, -4.6, -5814.0],
  'powell': [2467.2, -2.5, -5305.9],
  'red_12th_street_oakland_city_center': [14412.7, 4.6, -7393.3],
  'red_19th_street_oakland': [14675.7, -0.9, -7925.2],
  'red_ashby': [14583.5, 28.6, -12885.0],
  'red_colma': [-2739.8, 49.5, 5791.8],
  'red_daly_city': [-2972.5, 88.8, 3400.9],
  'red_downtown_berkeley': [14720.8, 48.6, -14798.1],
  'red_el_cerrito_del_norte': [10399.8, 28.6, -20941.9],
  'red_el_cerrito_plaza': [12038.7, 23.7, -18348.5],
  'red_macarthur': [14819.4, 32.6, -10200.9],
  'red_millbrae': [4239.3, 11.5, 15172.7],
  'red_north_berkeley': [13361.1, 25.0, -15218.1],
  'red_richmond': [7239.9, 16.0, -22183.0],
  'red_san_bruno': [1677.1, 4.9, 11030.3],
  'red_san_francisco_international_airport': [3861.0, 11.6, 13379.3],
  'red_san_francisco_international_airport_concourse': [3921.9, 11.6, 13368.2],
  'red_south_san_francisco': [-764.3, 15.3, 8074.5],
  'west_oakland': [12343.8, 14.8, -7546.4],
};

const OWN_M = 150; // a spot farther off than this belongs to another station

/** The spot of the station whose model has its middle at (x, z), or null for a model that is not in the table. */
export function probeSpot(x, z) {
  const far = ([sx, , sz]) => Math.hypot(sx - x, sz - z);
  const near = Object.values(SPOTS).reduce((a, b) => (a && far(a) <= far(b) ? a : b), null);
  return near && far(near) < OWN_M ? near : null;
}

// A station's meshes are named for the stretch they fill: station_powell_s08825_s08855. The ground round West Oakland
// and El Cerrito del Norte is named station_west_oakland and station_del_norte, and has no hall to mirror.
const STATION_MESH = /^station_.+_s-?\d+_s-?\d+/;

/** @param {{traverse: (visit: (o: {name: string}) => void) => void}} root a loaded model */
export const isStation = (root) => {
  let found = false;
  root.traverse((o) => { if (STATION_MESH.test(o.name)) found = true; });
  return found;
};

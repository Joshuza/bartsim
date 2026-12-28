// Measures the lower halls of the two stations with a platform on each of two floors, 12th St and 19th St, for
// src/lowerHalls.js: a spot for a second probe over the lower track and the hall's box round it, found as
// stationProbeSpots.mjs and stationHalls.mjs find the upper ones, and the height between the two.
//   node sim/scripts/lowerHalls.mjs      from the repo root, after either station's model changed; prints the table's lines
import { readFileSync } from 'node:fs';
import { STATION_PROBE } from '../src/config.js';
import { readGlb } from './clearance.mjs';
import { directions, findMove, look, readStation, stationFiles } from './stationProbeSpots.mjs';
import { measureHall, probeFaces } from './stationHalls.mjs';
import { SPOTS } from '../src/stationProbeSpots.js';

const LOWER = ['red_12th_street_oakland_city_center', 'red_19th_street_oakland'];
const { points } = JSON.parse(readFileSync(new URL('../../assets/sf/centerline_red_toward_millbrae.json', import.meta.url))); // it takes the lower floor there
const dirs = directions(400);
for (const { key, file } of stationFiles().filter((f) => LOWER.includes(f.key))) {
  const { triangles, centre: [x, , z] } = readStation(file);
  const far = (p) => Math.hypot(p[1] - x, -p[2] - z); // a point of the line is [s, east, north, up, ...]
  const at = points.reduce((best, p, i) => (far(p) < far(points[best]) ? i : best), 0);
  const [a, p, b] = [points[at - 1], points[at], points[at + 1]];
  const long = Math.hypot(b[1] - a[1], b[2] - a[2]), along = [(b[1] - a[1]) / long, -(b[2] - a[2]) / long];
  const place = (m) => [p[1] + m * along[0], p[3] + STATION_PROBE.heightM, -p[2] + m * along[1]].map((v) => +v.toFixed(1));
  const move = findMove(triangles, place, dirs);
  if (move === null) throw new Error(`${key}: no open air over the lower track`);
  const spot = place(move), below = +((spot[1] + SPOTS[key][1]) / 2).toFixed(1);
  const faces = probeFaces(readGlb(file)), floor = faces.floor.filter((q) => q[1] < below);
  const hall = measureHall({ ...faces, floor }, spot, along);
  // The spot is over the trackway, by the hall's side: down it sees the trackbed, and toward the platform the stairs that stand
  // on it. The box's floor and that side are the platform's own instead, to its back edge.
  const up = floor.map((q) => q[1] - spot[1]).sort((u, v) => u - v), across = floor.map((q) => (q[0] - spot[0]) * along[1] - (q[2] - spot[2]) * along[0]);
  hall.min[1] = +up[up.length >> 1].toFixed(1);
  hall.min[0] = +Math.min(hall.min[0], ...across).toFixed(1);
  hall.max[0] = +Math.max(hall.max[0], ...across).toFixed(1);
  console.log(`// moved ${move} m, ${JSON.stringify(look(triangles, spot, dirs))}`);
  console.log(`  '${key}': { below: ${below}, spot: ${JSON.stringify(spot)}, hall: ${JSON.stringify(hall)} },`);
}

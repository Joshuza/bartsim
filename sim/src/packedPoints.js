// The track's points and the road lanes', small enough to send: a trip's two centerlines were 0.87 MB of the first visit,
// gzipped, and take 0.05 MB this way, and the lanes 0.15 MB where they took 0.48. Points along a track or a road
// lie evenly and bend gently, so each column of them is kept as whole numbers (millimetres for the track, centimetres
// for the roads), and of those how much each step differs from the step before: mostly 0, 1 and -1. Nothing is lost.
// scripts/site-files.mjs packs them for the published site; the sim unpacks them as they load. No three.js in here.
const TRACK_PARTS = 1000; // millimetres
const LANE_PARTS = 100; // centimetres, and hundredths of a mile an hour
const LANE_ROW = 4; // x, y, z and the speed of each point of a lane (pipeline/road_traffic.py)

const GROUND_ROW = 3; // metres along, height and lean of the street under a lane, in whole numbers (pipeline/car_ground.py)

const fits = (parts) => (v) => Math.round(v * parts) / parts === v;

/** How much each step along a column differs from the step before it, in whole parts. */
function bendsOf(column, parts) {
  let [last, step] = [0, 0];
  return column.map((v) => {
    const now = Math.round(v * parts);
    const bend = now - last - step;
    step = now - last;
    last = now;
    return bend;
  });
}

/** The column that bendsOf() was given. */
function columnOf(bends, parts) {
  let [last, step] = [0, 0];
  return bends.map((bend) => {
    step += bend;
    last += step;
    return last / parts;
  });
}

/** Each whole number of a column less the one before it, and back. */
const stepsOf = (column) => column.map((v, i) => v - (i ? column[i - 1] : 0));
const sumsOf = (steps) => {
  let sum = 0;
  return steps.map((step) => (sum += step));
};

/** The centerline with its points packed, or as it was where they are finer than a millimetre or uneven. */
export function packPoints(data) {
  const { points, ...rest } = data;
  const width = points?.[0]?.length;
  if (!width || points.some((p) => p.length !== width || !p.every(fits(TRACK_PARTS)))) return data;
  return { ...rest, pointsPacked: points[0].map((_, c) => bendsOf(points.map((p) => p[c]), TRACK_PARTS)) };
}

/** A centerline as the sim reads it, whether it came packed or not. */
export function unpackPoints(data) {
  if (!data?.pointsPacked) return data;
  const { pointsPacked, ...rest } = data;
  const columns = pointsPacked.map((bends) => columnOf(bends, TRACK_PARTS));
  return { ...rest, points: columns[0].map((_, i) => columns.map((column) => column[i])) };
}

/** road_traffic.json with its lanes' points packed, but for a lane finer than a centimetre, and the ground under them. */
export function packLanes(traffic) {
  const packGround = ({ ground, ...lane }) => (ground ? { ...lane, groundPacked: Array.from({ length: GROUND_ROW }, (_, c) => stepsOf(ground.filter((_, i) => i % GROUND_ROW === c))) } : lane);
  const pack = ({ points, ...lane }) =>
    (points.every(fits(LANE_PARTS)) ? { ...lane, packed: Array.from({ length: LANE_ROW }, (_, c) => bendsOf(points.filter((_, i) => i % LANE_ROW === c), LANE_PARTS)) } : { points, ...lane });
  return { ...traffic, lanes: traffic.lanes.map((lane) => packGround(pack(lane))) };
}

/** road_traffic.json as the sim reads it, whether its lanes came packed or not. */
export function unpackLanes(traffic) {
  const unpackGround = ({ groundPacked, ...lane }) => {
    if (!groundPacked) return lane;
    const columns = groundPacked.map(sumsOf);
    return { ...lane, ground: columns[0].flatMap((_, i) => columns.map((column) => column[i])) };
  };
  const unpack = ({ packed, ...lane }) => {
    if (!packed) return lane;
    const columns = packed.map((bends) => columnOf(bends, LANE_PARTS));
    return { ...lane, points: columns[0].flatMap((_, i) => columns.map((column) => column[i])) };
  };
  return { ...traffic, lanes: traffic.lanes.map((lane) => unpackGround(unpack(lane))) };
}

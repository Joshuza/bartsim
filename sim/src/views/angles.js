// Trackside's angles beside the usual one, which has the train coming (trackside.js): beside it, behind it and across from it.
// Each has some ways to stand, the best one first: in what space, metres left of the track (on a platform: toward it), and metres
// over the rail. scripts/camera-angles.mjs measured which of them is clear where, in anglesTable.js.
// A fourth number is the least from another track's centre, where less than the script's own will do.
import { ANGLES } from './anglesTable.js';
import { BEHIND_SEES } from './behindTable.js';

export const WAYS = {
  // Low and side on. On a platform as far back from the edge as it is free, along the lane Outside goes back in (places.js LANE) at least.
  beside: [
    ['open', -6, 2.2], ['open', -5, 2.2], ['open', -4.2, 2.4], ['open', -3.4, 2.4], ['open', 6, 2.2], ['open', 4.5, 2.4],
    ['platform', 5, 2.3], ['platform', 4.4, 2.3], ['platform', 3.8, 2.3], ['platform', 3.2, 2.3], ['platform', 2.62, 2.25], ['platform', 2.62, 2.18],
  ],
  // Looking after it. In a tunnel from the walkway, as when it comes.
  behind: [
    ['open', -4.2, 3], ['open', -3.2, 2.7], ['open', 2.05, 3, 1.9], ['open', -6, 4.5],
    ['platform', 2.62, 2.25], ['platform', 3.2, 2.3], ['platform', 2.62, 2.18],
    // nearer than 1.95 m the cars pass within the lens's near distance
    ['tunnel', 2.2, 2.4], ['tunnel', -2.2, 2.4], ['tunnel', 2.4, 2.8], ['tunnel', 2.1, 2.2], ['tunnel', -2.1, 2.2], ['tunnel', 1.95, 2.2], ['tunnel', -1.95, 2.2],
  ],
  // From the far side of the other track, or high up.
  across: [['open', 11, 4], ['open', 9, 4.5], ['open', 14, 6], ['open', 12, 9], ['open', -11, 9], ['open', -9, 8], ['platform', -8, 4], ['platform', -11, 6]],
};

/** How far along the track from the camera it likes to look, for one this far from the track. */
const fromSide = (l) => 0.3 + 0.6 * (l - 1.75); // 1.75 m: the side of a car
export const AIM_ALONG = { beside: fromSide, across: fromSide, behind: () => 45 };

const NEAR_REAR_M = [5, 45]; // how far behind the last car the one behind the train stands
const FROM_ENDS_M = 15; // and how far from either end those beside it do
const WIDER_IS_WORTH = 30; // beside the train, a place this much farther along is as good if it stands 1 m farther back from it

/**
 * Where Trackside can stand for those angles along a track.
 * @param {object} track from createTrack
 * @param {object} [table] anglesTable.js, which goes by the forward line's arclength as the models do
 * @param {object} [lost] behindTable.js: how far past the train is when a place behind it loses sight of it
 */
export function createAngles(track, table = ANGLES, lost = BEHIND_SEES) {
  const way = track.modelDir < 0 ? 'south' : 'north';
  const rows = table[way];
  const places = new Map(); // each one is made once, so that the view can tell whether it is there already

  /** The track's own arclength beside metre m of the models, from one close by. */
  function ownNear(m, s) {
    for (let i = 0; i < 4; i++) s += track.modelDir * (m - track.modelS(s));
    return s;
  }

  function placeAt(kind, k, near) {
    const stands = WAYS[kind][(rows[kind].charCodeAt(k - rows.from) || 0) - 97];
    if (!stands) return null;
    const key = `${kind} ${k}`;
    if (!places.has(key)) {
      const s = ownNear(k * table.every, near);
      const [space, left, h] = stands;
      const right = space === 'platform' && track.stations.some((st) => st.platform_side === 'right' && s > st.s_platform_start && s < st.s_platform_end);
      places.set(key, { kind, k, s, from: s, at: [0, right ? -left : left, h], platform: space === 'platform', losesM: kind === 'behind' ? lost[way]?.[k] : undefined });
    }
    return places.get(key);
  }

  /** The best one near `want`, between s0 and s1, or null. */
  function near(kind, s0, s1, want) {
    const middle = Math.min(Math.max(want, track.start), track.length);
    const k = Math.round(track.modelS(middle) / table.every);
    const reach = Math.ceil((s1 - s0) / table.every) + 1;
    const cost = (place) => Math.abs(place.s - want) - (kind === 'beside' ? WIDER_IS_WORTH * Math.abs(place.at[1]) : 0);
    let best = null;
    for (let i = -reach; i <= reach; i++) {
      const place = placeAt(kind, k + i, middle);
      if (place && place.s >= s0 && place.s <= s1 && (!best || cost(place) < cost(best))) best = place;
    }
    return best;
  }

  return {
    near,
    /** The one for a train standing with its front at `front`: behind its last car, or beside its middle. */
    standing(kind, front, lengthM) {
      const rear = front - lengthM;
      return kind === 'behind' ? near(kind, rear - NEAR_REAR_M[1], rear - NEAR_REAR_M[0], rear) : near(kind, rear + FROM_ENDS_M, front - FROM_ENDS_M, front - lengthM / 2);
    },
  };
}

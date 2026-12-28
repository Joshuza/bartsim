// The station roofs beside and over open track, for Outside's camera once the player has turned it. At the
// player's angle a roof can come between the camera and the train. From higher up it still covers the car sides, so the
// camera goes under the eaves instead, where someone on the platform would see the train from. It goes under on the side
// it is on, and far enough to the side to look along the train and not into it. The angle nobody has turned has places of
// its own under these roofs (places.js).
import { smoothstep } from '../outsideView.js';

// Measured in the station models, in metres, to the nearest 8 along the track: from and to along it from the stopping point, and
// how high over the rail the roof is. A canopy with an edge beside the track also has its side of the train (1 the left) and how
// far that edge is from the middle of the track, and out: how far its other edge is, where the camera can be past it and still low.
// The others go right over the train. only: the one side of the train with room under the roof, where a wall stands on the other.
// The two directions stop on different tracks, so a roof is on another side, or nearer, or farther along.
const HALF = -0.4; // the edge of a canopy that covers half the car: from anywhere on its side it hides the train
const WEST_OAKLAND = [{ from: -134, to: -44, side: -1, edge: 1, top: 4.65 }, { from: -154, to: -24, side: 1, edge: 5.3, top: 4.65 }];
const RICHMOND = [{ from: -132, to: -38, side: 1, edge: 1, top: 5.17 }];
const EL_CERRITO = [{ from: -140, to: -36, top: 5.1 }]; // both stops there: open over one half of the train, but for the beams across
// The track ends under it, and the train goes back out the way it came. There is no wall or roof before it, and the train runs in
// and out on a bend at 15 m/s: over EASE_M the picture swung 14 degrees one way and back within 3 s.
const SFO = [{ from: -214, to: 60, top: 5.5, ease: 120 }];
const ROOFS = {
  north: {
    'West Oakland': WEST_OAKLAND,
    Richmond: RICHMOND,
    'El Cerrito Plaza': EL_CERRITO,
    'El Cerrito Del Norte': EL_CERRITO,
    'San Francisco International Airport': SFO,
    Millbrae: [{ from: -120, to: -32, top: 7.5 }, { from: -190, to: 24, side: 1, edge: 4, top: 5.5 }],
    Colma: [{ from: -150, to: -26, side: 1, edge: HALF, only: 1, top: 5.5 }], // on the right a wall 3 m off hides the train from under the roof too
    'Daly City': [{ from: -134, to: -26, side: 1, edge: HALF, top: 4.8 }],
    MacArthur: [{ from: -102, to: -10, side: 1, edge: HALF, only: 1, top: 4.8 }],
  },
  south: {
    'West Oakland': WEST_OAKLAND,
    Richmond: RICHMOND,
    'El Cerrito Plaza': EL_CERRITO,
    'El Cerrito Del Norte': EL_CERRITO,
    'San Francisco International Airport': SFO,
    Millbrae: [{ from: -134, to: -50, top: 7.5 }, { from: -190, to: 8, side: -1, edge: 4, top: 5.5 }],
    Colma: [{ from: -118, to: -42, top: 5.5 }, { from: -142, to: -18, side: 1, edge: HALF, top: 5.5 }, { from: -142, to: -18, side: -1, edge: 5, top: 5.5 }],
    'Daly City': [{ from: -142, to: -42, side: 1, edge: HALF, top: 4.8 }, { from: -142, to: -42, side: -1, edge: 4, out: 9.5, top: 4.8 }], // that edge is 5 m out, but from over it only the tops of the windows show
    MacArthur: [{ from: -158, to: -82, side: 1, edge: HALF, only: 1, top: 4.8 }],
  },
};
// How close to the middle of the track the camera stands where it looks along the train. Boxes, columns and stairs stand on these
// platforms from about 3 to 6 m out, and up to here there is next to nothing at eye height from one end to the other.
const LANES = { 'San Francisco International Airport': 2.6, Colma: 2.4, 'Daly City': 3, MacArthur: 3.2, Millbrae: 3.8, 'El Cerrito Plaza': 3.2, 'El Cerrito Del Norte': 3.2 };
const CLOSE_BESIDE = ['Millbrae']; // and as close beside the car it watches: from IN_M out a block of stairs is between them at the stop
const LANE_ENDS_M = 60; // past where the roof stops mattering it still holds for a camera on its way out
const UNDER_M = 4.55; // over the rail: lower than this the camera is under the roof, and sees the train from there
export const EYE_M = 3.2; // over the rail: a person's eye on the platform (about 1.1 m up), well under the eaves
export const IN_M = 7; // from the middle of the track: in past West Oakland's parapet (11 m out), on the far platform
const BESIDE_M = 3.2; // and no closer than this: beside the cars, as on the platform in places.js
const CAR_ROOF = { l: -0.4, h: 3.4 }; // it has to see the train's roof this far past the middle: a strip 1 m wide
const CAR_SIDE = { l: 1.65, h: 2.5 }; // and where the canopy's edge is past the car, the windows on the side it is on
const EASE_M = 40; // of track to go down before the roof comes between, and to come back up after it
const NEAR_M = [36, 44]; // from this far off the track, to the side or up, the train shows past the ends of the roof

/**
 * How far from the middle of the track the camera stands under a roof: IN_M where it is beside what it watches, and closer in
 * where it looks along the train.
 * @param {number} l how far to the left of the track the player's angle is
 * @param {number} along and how far along the track from what it watches
 */
export function asideUnder(l, along) {
  const least = Math.max(Math.sqrt(Math.max(IN_M ** 2 - along ** 2, 0)), BESIDE_M);
  return Math.min(Math.max(Math.abs(l), least), IN_M);
}

/** @param {object} track from createTrack */
export function createRoofs(track) {
  const table = ROOFS[track.modelDir < 0 ? 'south' : 'north'];
  const roofs = track.stations.flatMap((station) => (table[station.name] ?? []).flatMap((roof) => {
    const mark = track.stopPoint(station);
    const here = { ...roof, lane: LANES[station.name], beside: CLOSE_BESIDE.includes(station.name) ? LANES[station.name] : IN_M, from: mark + roof.from, to: mark + roof.to };
    if (!station.reverse) return [here];
    const back = (s) => 2 * station.reverse.fold_s - s; // the way back out of a reversal, under the same roof
    return [here, { ...here, from: back(here.to), to: back(here.from) }];
  }));

  const near = (watched) => roofs.find(({ from, to, ease = EASE_M }) => watched > from - ease - LANE_ENDS_M && watched < to + ease + LANE_ENDS_M) ?? {};

  return {
    /** The only side of the train with room for the camera under the roof here (1 the left), or 0 with room on both. */
    onlySide: (watched) => near(watched).only ?? 0,
    /**
     * How far from the middle of the track the camera stands under the roof here
     * @param {number} l @param {number} along as in asideUnder
     * @param {number} movedIn 0..1, from beside what it watches to where it looks along the train
     * @param {number} watched as in hides
     */
    aside(l, along, movedIn, watched) {
      const { lane, beside } = near(watched);
      return lane ? beside + (lane - beside) * movedIn : asideUnder(l, along);
    },
    /**
     * How fully a roof stands between the camera and the train, 0..1: 1 where the line from it to the train
     * meets a roof, easing to 0 over EASE_M (or its own ease) past its ends and over NEAR_M off the track.
     * @param {{s: number, l: number, h: number}} eye the camera: along the track, to its left, over the rail
     * @param {number} watched the arclength of what it looks at
     */
    hides({ s, l, h }, watched) {
      if (h < UNDER_M) return 0;
      let hidden = 0;
      for (const { from, to, side, edge, out = Infinity, top, ease = EASE_M } of roofs) {
        const aim = edge > CAR_SIDE.l ? CAR_SIDE : CAR_ROOF;
        const share = Math.min((top - aim.h) / (h - aim.h), 1); // of the way from the train to the camera: where the line is as high as the roof
        const across = aim.l + share * (l * side - aim.l); // and how far from the middle of the track it is there
        if (side && (across < edge || across > out)) continue; // short of the roof or past it, in the open
        const at = watched + (s - watched) * share;
        const near = (m) => smoothstep(from - ease, from, m) * (1 - smoothstep(to, to + ease, m));
        const beside = Math.max(near(at), near(s)); // until the camera itself is past the end too, or it comes up through the roof
        hidden = Math.max(hidden, beside);
      }
      return hidden * (1 - smoothstep(...NEAR_M, Math.hypot(l, h)));
    },
  };
}

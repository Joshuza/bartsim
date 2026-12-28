// The shots of the reel behind the main menu, in the order they play (scripts/reel.mjs films them).
//
// A shot:
//   name, seconds    4 to 8 s each, 9 for one from high up
//   s                where the front of the train is in the first frame: metres along the Red line
//                    northbound, as in ?s= (assets/sf/centerline_red.json; its stations list gives the platforms)
//   runUpM           the train starts this far back and drives itself here (300 m unless given)
//   meets            a train on the other track passes the front of ours this many seconds into the shot
//   doorsFor         instead of a place: wait until the train has stood this many seconds at the next station,
//                    counted from its doors starting to open
//   from             with doorsFor: the s the camera's points are measured from, when they belong to the station
//                    and not to where the train happens to stop
//   time             when the train leaves Millbrae, as in ?time=. It sets the crowds in the stations. The light, the sky,
//                    the other trains and the road traffic follow the clock at the place, which is later: 4 minutes at
//                    SFO, 46 at West Oakland, 69 at El Cerrito. The shots in the open are set to be there at 3 pm
//   train            'legacy' films the old train (?train=, trains.js); left out, the current one
//   camera           'cab', or a move. Points are [metres ahead, metres left, metres above the rail]:
//     rides: true    measured from the front of the train, so the camera travels with it;
//                    otherwise from the track at the shot's s (at a station, at from, or where the front stands)
//     from, to       where the camera starts and ends
//     look, lookTo   what it looks at, likewise; or the id of a landmark (assets/landmarks/landmarks.json)
//     onMap: true    the points are [metres east, metres north, metres up] on the game's map instead: for a view from high up
//     fov, fovTo     its angle of view in degrees, top to bottom
//   reach            how much further than in play the scenery is shown: 1.5, or 1 underground, where the dark ends the view
//   screen           'map': the system map instead of the train, drifting by [x, y] pixels in all
//   held: true       a station or the cab: these come first, and behind the screens after the title only they play,
//                    so a first ride never waits over a view from high up (src/ui/reel.js HELD_S)
//
// The Port of Oakland from high up by the Transbay Tube (bay) is out: its flat boxes and round trees looked unfinished
// to a first-time player behind the first ride's question and the loading screen.
export const SHOTS = [
  {
    // Downtown Berkeley at its busiest hour: the round opening, the brick and the name over the train. It opens the film,
    // and its first frame is the menu's still.
    name: 'berkeley', held: true, seconds: 6.5, s: 29873, runUpM: 848, reach: 1, from: 29965, time: '17:00',
    camera: { from: [-62, 5, 2.7], to: [-59.5, 4.7, 2.7], look: [-38, 2, 2.6], fov: 50 },
  },
  // From the cab on the straight Ohlone viaduct north of the Westbrae mouth, at 68 mph in the afternoon. It replaced a run
  // along Powell Street's platform, where the posters and the name plaque showed separate copies of their text even at
  // 8 mph; here the near trees smear as speed does, at 12 drawings a frame.
  { name: 'cab', held: true, seconds: 5, shutter: 12, s: 34000, runUpM: 800, reach: 1, time: '15:00', camera: 'cab' },
  {
    // Montgomery Street, from the platform: the train runs in past the posters. It ends before the car fills the left,
    // where the menu is.
    name: 'montgomery', held: true, seconds: 4.5, s: 9599, runUpM: 414, reach: 1, from: 9665, time: '17:11',
    // Over the trackway by the edge: a step further onto the platform, a waiting rider stood 1 m from the lens, cut by the frame;
    // here the nearest one the camera sees is 8.7 m off (reel.mjs RIDER_CLEAR_M).
    camera: { from: [4.8, 1.2, 2.6], to: [4.3, 1.1, 2.6], look: [-9, -4.6, 2.3], fov: 46 },
  },
  {
    // 19th Street at its busiest hour, from the platform: the train runs in past the blue stair. It ends at 4.2 s, before a far car's numbers switch on at 4.3 s.
    name: 'arriving', held: true, seconds: 4.2, s: 22735, runUpM: 400, // from just past 12th Street's platform, not in it
    reach: 1, from: 22789, time: '17:00',
    camera: { from: [-40, 4.2, 2.7], to: [-37, 4, 2.7], look: [-18, 1.2, 2.4], fov: 50 },
  },
  {
    // Embarcadero at twenty past five, when most people board at the doors in the picture: the doors open, people get off and on. It starts half a second after the doors begin to open,
    // so the take shows them opening: started at 3 s, the first ones off had already stepped out (about 2 s in) and the take
    // showed open doors with nobody at them. People getting off start in the aisle, out of the open doorway's sight, since;
    // a sliver of one can show behind a window, which mayArrive lets pass.
    // From over the heads and turned toward the track: at eye height riders walked past the lens (0.7 m), and the nearest one
    // the camera sees is now 6 m off (reel.mjs RIDER_CLEAR_M); turned far enough that none stands cut by the frame's edge.
    name: 'doors', held: true, seconds: 5.5, s: 9800, doorsFor: 0.5, from: 10236, reach: 1, time: '17:20', mayArrive: /^person\d\d_body </,
    camera: { from: [-25.5, 7.8, 3.7], to: [-27.8, 7.1, 3.7], look: [-34, -0.4, 2.4], fov: 42 },
  },
  {
    // In Berkeley's concrete box between Ashby and Downtown Berkeley, from the middle of the trackway: the train comes out
    // of the distance at 48 mph, its run-up starting just past Ashby's platform. It replaced a view in the steel bore before
    // 24th Street, whose ribs kink where they meet the flanges.
    name: 'tunnel', seconds: 4, s: 29250, runUpM: 1030, reach: 1, from: 29360, time: '17:30',
    camera: { from: [0, 0.25, 2.3], look: [-40, 0.25, 1.9], fov: 50 },
  },
  {
    // SFO: from behind the train on the curve over the freeway, up to the view of the whole airport. West of the
    // AirTrain, whose deck hides our track from about 3320 m east.
    name: 'sfo', seconds: 8.5, s: -16420, runUpM: 900, reach: 3, time: '14:51',
    camera: { onMap: true, from: [2930, -13600, 85], to: [2880, -13300, 190], look: [3900, -13330, 10], lookTo: [3950, -13580, 0], fov: 42 },
  },
  // The shot straight down on the Adeline aerial (s 26300, from 220 m) is not in the cut: from above, the street's
  // lane dashes did not follow each other and its edge lines kinked. Its camera stays here for when the paint is mended.
  {
    // Out of the Berkeley tunnel (its mouth is at 32401), from beside the track, over its fence.
    name: 'portal', seconds: 5, s: 32348, runUpM: 591, from: 32401, time: '13:51',
    camera: { from: [50, -4.5, 7.6], to: [48, -4, 7], look: [0, 1.2, 2], fov: 26 },
  },
  {
    // Towards the towers of downtown Oakland, another train coming from there. It starts 10 m on from 20512, after a tree
    // beside the line has left the bottom of the frame.
    name: 'oakland', seconds: 5, s: 20522, runUpM: 532, meets: 1.5, time: '14:11',
    camera: { rides: true, from: [-52, -13, 7.5], to: [-40, -13, 7.5], look: [30, 13, 7.5], lookTo: [42, 13, 7.5], fov: 25 },
  },
  {
    // High over West Oakland: the train goes into the station, downtown Oakland and the port behind.
    name: 'city', seconds: 7.5, s: 19430, runUpM: 810, reach: 3, time: '14:11',
    camera: { onMap: true, from: [11960, 7780, 70], to: [12005, 7755, 66], look: [12500, 7480, 12], fov: 45 },
  },
];

/** The share of a move done at share t of the time: one speed throughout, as the cuts come in the middle of a move. */
export const eased = (t) => t;

const between = (a, b, t) => a.map((value, i) => value + (b[i] - value) * t);

/** A smooth way through every point (Catmull-Rom), each stretch between two of them an even share of the time. */
function through(points, t) {
  const n = points.length - 1;
  const k = Math.min(n - 1, Math.floor(t * n));
  const u = t * n - k;
  const [a, b, c, d] = [k - 1, k, k + 1, k + 2].map((i) => points[Math.max(0, Math.min(n, i))]);
  return b.map((_, i) => 0.5 * (2 * b[i] + (c[i] - a[i]) * u + (2 * a[i] - 5 * b[i] + 4 * c[i] - d[i]) * u ** 2 + (3 * b[i] - a[i] - 3 * c[i] + d[i]) * u ** 3));
}

/**
 * Where the camera is at share t (0 to 1) of a shot.
 * @returns {{at: number[], look: number[] | string, fov: number}}
 */
// path and lookPath, lists of points, take the camera and where it looks along a curve through them (the trailer's moves);
// ease starts and ends the move gently, for a take whose whole move is seen.
export function pose({ from, to = from, look, lookTo = look, fov = 40, fovTo = fov, path, lookPath, ease }, t) {
  const done = ease ? t * t * (3 - 2 * t) : eased(t);
  return {
    at: path ? through(path, done) : between(from, to, done),
    look: typeof look === 'string' ? look : lookPath ? through(lookPath, done) : between(look, lookTo, done),
    fov: fov + (fovTo - fov) * done,
  };
}

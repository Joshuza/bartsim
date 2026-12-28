// Banks and rows of houses beside open track that go on for more than 120 m, for Outside's camera once the player has turned it.
// A building or a bridge passes by and the camera goes through it. In these it would be inside
// the ground or a house for up to 15 s. Here it comes in closer to the train, in front of them, and goes back out after.
import { smoothstep } from '../outsideView.js';

// Measured in the models, in metres: from and to along the track from the stopping point of a station near by, the side of it
// (1 the left), how far from the middle of the track the camera is clear of it and sees the train, and how high over the rail
// it goes. Where that is too near to the cars, up is how high over the rail the camera goes there, to look down on the train
// The two directions run on different tracks.
const WALLS = {
  north: [
    { by: 'Daly City', from: -1235, to: -947, side: -1, clear: 4, up: 12, top: 14 }, // the cut's side south of Daly City
    { by: 'San Francisco International Airport', from: 1066, to: 1398, side: 1, clear: 3.8, top: 8, ease: 220 }, // the other tracks' viaduct, passed at full speed on a bend
    { by: 'Daly City', from: 369, to: 553, side: -1, clear: 11.2, top: 6 },
    { by: 'Balboa Park', from: -852, to: -564, side: 1, clear: 6, top: 8 },
    { by: 'Balboa Park', from: 276, to: 464, side: 1, clear: 7.8, top: 6 },
    { by: 'Balboa Park', from: 552, to: 912, side: -1, clear: 3, top: 13 }, // the houses over the cut toward Glen Park
    // Balboa Park's own walls: the station lies in a cut, and outside them the camera was under the street
    { by: 'Balboa Park', from: -185, to: 30, side: 1, clear: 10.2, top: 13 },
    { by: 'Balboa Park', from: -185, to: 30, side: -1, clear: 1.5, up: 12, top: 14 },
  ],
  south: [
    // Balboa Park's own walls: the station lies in a cut, and outside them the camera was under the street
    { by: 'Balboa Park', from: -185, to: 30, side: 1, clear: 10.2, top: 13 },
    { by: 'Balboa Park', from: -185, to: 30, side: -1, clear: 1.5, up: 12, top: 14 },
    { by: 'Glen Park', from: 1210, to: 1402, side: -1, clear: 4, up: 12, top: 14 },
    { by: 'Balboa Park', from: 393, to: 685, side: -1, clear: 4, up: 12, top: 14 },
    { by: 'Glen Park', from: 706, to: 1178, side: 1, clear: 7.8, top: 10.5 }, // the same houses
    { by: 'Daly City', from: 790, to: 1078, side: 1, clear: 12.2, top: 8 },
  ],
};
const EASE_M = 40; // of track to come in before it, and to go back out after
const OVER_M = 2; // from this far over its top the camera sees past it
const FAR_M = [36, 44]; // from this far off the train shows past its ends (roofs.js)

/** @param {object} track from createTrack */
export function createLongWalls(track) {
  const walls = WALLS[track.modelDir < 0 ? 'south' : 'north'].flatMap((wall) => {
    const station = track.stations.find(({ name }) => name === wall.by);
    const mark = station && track.stopPoint(station);
    return station ? [{ ...wall, from: mark + wall.from, to: mark + wall.to }] : [];
  });
  return {
    /**
     * The wall the camera would be in or behind: how far from the middle of the track and how high over the rail it is clear, and how much of it there is, 0..1.
     * @param {{s: number, l: number, h: number}} eye the camera: along the track, to its left, over the rail
     */
    at({ s, l, h }) {
      const wall = walls.find(({ from, to, side, ease = EASE_M }) => side * l > 0 && s > from - ease && s < to + ease);
      if (!wall) return { clear: Infinity, up: 0, share: 0 };
      const { from, to, clear, up = 0, top, ease = EASE_M } = wall;
      const along = smoothstep(from - ease, from, s) * (1 - smoothstep(to, to + ease, s));
      return { clear, up, share: along * (1 - smoothstep(top, top + OVER_M, h)) * (1 - smoothstep(...FAR_M, Math.hypot(l, h))) };
    },
  };
}

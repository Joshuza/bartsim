// The far end of the tunnel that is drawn. The line is drawn MODELS.showAheadM ahead of the train and some way behind it, in
// pieces of about 250 m. Looking into a tunnel mouth along a straight, one can see farther than that, and the sky showed
// through the last piece as a pale square: south through the mouth at Westbrae the line runs straight for a kilometre.
// A dark panel closes the tunnel just inside each end. It is wide enough for both tracks' bores, and
// lower at its sides, where the ground falls away beside a mouth, so that it never stands out of a hillside.
import { Color, Group, Mesh, MeshBasicMaterial, Shape, ShapeGeometry, Vector2 } from 'three';
import { distanceToOpen } from './environment.js';
import { platformEnd } from './track.js';

// Half its outline, [metres to the side, metres over the rail]. The top is just under a bored tunnel's crown, and the foot reaches
// down to the other track where that lies lower, as under Oakland. Held against the ground at every mouth of the line.
const HALF = [[6, 4.2], [18, -0.5], [18, -8]];
const END_M = 5; // this far short of the end of what is drawn
const INSIDE_M = 40; // this far inside a mouth, where the ground covers it, or past a platform, whose hall is longer
const MOUTH_REACH_M = 1500; // a mouth farther than this shows as a point (MODELS.sceneryM)
const SHORT_M = 250; // daylight at the other end of a tunnel shorter than this may show through it
const NEAR_M = 30; // never this close to the camera
const DARK = new Color(0.012, 0.014, 0.016); // linear: a tunnel's unlit wall from far away

/**
 * Where to close the tunnel, looking from s in direction dir: at the end of what is drawn, or, where that lies in the open
 * or in a station, just inside the tunnel past it. null where there is none near.
 * @param {number[][]} stretches open air, sorted [s0, s1] (environment.js openStretches)
 * @param {number} s the front of the train
 * @param {1 | -1} dir
 * @param {number} drawnM how far the line is drawn that way
 * @param {{ start: number, length: number }} track where the line begins and ends
 * @param {number[][]} halls the stations' [s0, s1]
 * @param {(place: number, dir: 1 | -1) => number} pastM how far the tunnel piece there goes on: a piece is drawn whole
 */
export function tunnelEnd(stretches, s, dir, drawnM, track, halls = [], pastM = () => 0) {
  let place = s + dir * drawnM;
  place += dir * (pastM(place, dir) - END_M);
  const passed = [...stretches, ...halls].sort((p, q) => dir * (p[0] - q[0]));
  for (const [a, b] of passed) {
    if (place > a - INSIDE_M && place < b + INSIDE_M) place = dir > 0 ? b + INSIDE_M : a - INSIDE_M;
  }
  const daylightNear = stretches.some(([a, b]) => (dir > 0 ? a > place && a < place + SHORT_M : b < place && b > place - SHORT_M));
  const isThere = !daylightNear && place > track.start && place < track.length && Math.abs(place - s) < MOUTH_REACH_M && distanceToOpen(stretches, place) >= END_M;
  return isThere ? place : null;
}

/** The two panels, ahead of the train and behind it. @param {{ at: (s: number) => number[], start: number, length: number }} track @param {object[]} stations of the whole line @param {(place: number, dir: 1 | -1) => number} [pastM] */
export function createTunnelEnds(track, stretches, stations, pastM) {
  const halls = stations.map((st) => [st.s_platform_start, platformEnd(st)]);
  const group = new Group();
  const shape = new ShapeGeometry(new Shape([...HALF, ...HALF.map(([x, y]) => [-x, y]).reverse()].map(([x, y]) => new Vector2(x, y))));
  const material = new MeshBasicMaterial({ color: DARK, side: 2 });
  const panels = [1, -1].map((dir) => {
    const mesh = new Mesh(shape, material);
    mesh.name = 'tunnel end';
    mesh.visible = false;
    group.add(mesh);
    return { mesh, dir };
  });
  const here = [0, 0, 0];
  const next = [0, 0, 0];
  return {
    group,
    /** @param {number} s the front of the train @param {number} cameraS @param {number} aheadM drawn ahead @param {number} behindM and behind */
    update(s, cameraS, aheadM, behindM, openInView) {
      for (const { mesh, dir } of panels) {
        const place = openInView ? tunnelEnd(stretches, s, dir, dir > 0 ? aheadM : behindM, track, halls, pastM) : null;
        mesh.visible = place !== null && Math.abs(place - cameraS) > NEAR_M;
        if (!mesh.visible) continue;
        track.at(place, here);
        track.at(place + 1, next);
        mesh.position.fromArray(here);
        mesh.rotation.y = Math.atan2(next[0] - here[0], next[2] - here[2]);
      }
    },
  };
}

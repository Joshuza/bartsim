// The operator's wiper, built here as it really is instead of the car models' box bars. Every BART cab
// car has one, on the operator's pane, and it is a pantograph wiper: two parallel rods hang from two pivots at
// the top of the pane, and the blade, held between their ends, stays upright as they swing it across.
//   [PHOTO] D car: commons 63270197 (head-on at Dublin/Pleasanton, Oct 2016): an oval pivot housing on the frame
//   top, twin rods hanging down and outward, the blade upright along the pane's outer edge; the D3236 cab ride
//   (youtube 82G814cy1-s) shows the same
//   two rods from inside, top right.
//   [PHOTO] A car: commons 67073193 (car 1275 at West Oakland, Feb 2018): the pivot on the moulding above the
//   pane, twin rods down to its outer corner, the blade upright there.
//   [PHOTO] C car: commons BART_C1_car_front: one wiper,
//   top mounted, parked across the operator window, laid out like the A car's (blender/legacy_c_nose.py).
// What a rail pantograph wiper is made of: a drive spindle with its nut and cap, the arm's head clamped on it with
// a hinge and a spring that presses the blade to the glass, a tapered channel arm, a plain second rod, a short
// coupler joining their ends, and a straight blade holder whose claws hold a rubber blade; the rubber's lip leans
// back from the way it moves and flips over at each turn.
//
// The parts are made in the car's frame (x to the car's left, y up, z ahead) on the outside of the car's own
// surface, read from its triangles, so the blade lies on the curved glass wherever it is in the sweep. The
// cab's copy (cab_wiper) is posed again whenever it moves (cabRain.js); the outside's stays parked.
// The car models' wipers are replaced as the models load (car.js), so no model is rebuilt.
import * as THREE from 'three';

const STEP_M = 0.005; // the car's surface is kept as its depth at points this far apart
const SIDES = 6; // round parts: a hexagon is as round as a part 1 cm across needs to be from the seat
const BLADE_STATIONS = 9; // the blade follows the glass at this many points along it
const ROD_STATIONS = 5; // and the rods, which stay this far clear of the car's surface at least
const ROD_CLEAR_M = 0.012;
const ROD_REACH_M = 0.008; // a rod's half width, with a little over
const LIP_LEAN_M = 0.004; // how far the rubber's edge trails behind its root

// Heights over the car's surface, in metres.
const BASE = { r: 0.022, top: 0.008 }; // the pivot housing's round plate
const SPINDLE = { r: 0.007, top: 0.034 };
const HEAD = { w: 0.026, end: 0.085, low: 0.018, high: 0.032 }; // the arm's head, clamped on the spindle: across, how far along
const NUT = { r: 0.0095, low: 0.032, high: 0.039 };
const CAP = { r: 0.011, low: 0.036, high: 0.047 };
const SPRING = { r: 0.0045, from: 0.022, to: 0.15, ribs: 8 }; // along the arm from the spindle
const ARM = { w: [0.016, 0.01], t: [0.011, 0.007] }; // the driven arm's width and thickness, at its head and at its end
const ROD = { r: 0.0045 }; // the second rod
const SPINE = { w: 0.011, low: 0.009, high: 0.019 }; // the blade's straight holder
const CLAW = { w: 0.017, len: 0.014, low: 0.006, high: 0.016, at: [0.08, 0.36, 0.64, 0.92] };
const RUBBER = { w: 0.006, edge: 0.0008 };
const COUPLER = { w: 0.012, low: 0.019, high: 0.029 };

const sub = (a, b) => [a[0] - b[0], a[1] - b[1]];
const len2 = (a) => Math.hypot(a[0], a[1]);
const wrap = (a) => Math.atan2(Math.sin(a), Math.cos(a));

/**
 * The wiper's layout in the plan of its pane, from trains.js car.wiper: where the rods hang from and how long they are,
 * and the blade, which moves with the rods' ends and keeps its direction.
 * @param {{pivot: number[], parked: number[], blade: number[][], rodsM: number, sweepRad: number}} wiper
 */
export function layoutOf(wiper) {
  const { pivot, parked, blade: [e0, e1], rodsM } = wiper;
  const arm = sub(parked, pivot);
  const lengthM = len2(arm);
  const rest = Math.atan2(arm[1], arm[0]);
  const along = sub(e1, e0);
  const bladeM = len2(along);
  const b = [along[0] / bladeM, along[1] / bladeM];
  const side = [-arm[1] / lengthM, arm[0] / lengthM]; // across the rods, toward the way they swing
  const second = [pivot[0] - side[0] * rodsM, pivot[1] - side[1] * rodsM]; // the second rod's pivot, behind the first in the swing
  return { pivot, second, lengthM, rest, b, bladeM, foot: sub(e0, parked), sweepRad: wiper.sweepRad };
}

/** The end of the driven rod at `angle` from rest, in the pane's plan. */
export function tipAt(layout, angle) {
  const { pivot, lengthM, rest } = layout;
  return [pivot[0] + lengthM * Math.cos(rest + angle), pivot[1] + lengthM * Math.sin(rest + angle)];
}

/** A point of the blade at `angle`, `s` metres up it from its foot. */
export function bladeAt(layout, angle, s) {
  const tip = tipAt(layout, angle);
  return [tip[0] + layout.foot[0] + s * layout.b[0], tip[1] + layout.foot[1] + s * layout.b[1]];
}

/**
 * Where the blade passes over a point of the pane's plan: the angle the rods stand at then and how far up the blade it is,
 * or null if the blade never reaches it. The blade keeps its direction, so the point lies on it where the rods' end is
 * one rod's length from the pivot: two answers, of which the one within the sweep counts.
 */
export function sweptBy(layout, x, y, slack = 0) {
  const { pivot, lengthM, rest, b, bladeM, foot, sweepRad } = layout;
  const dx = x - pivot[0] - foot[0], dy = y - pivot[1] - foot[1];
  const k = (b[0] * dy - b[1] * dx) / lengthM;
  if (k < -1 || k > 1) return null;
  const tb = Math.atan2(b[1], b[0]);
  for (let n = 0; n < 2; n++) {
    const phi = n ? tb + Math.PI - Math.asin(k) : tb + Math.asin(k);
    const angle = wrap(phi - rest);
    if (angle < -slack || angle > sweepRad + slack) continue;
    const s = (dx - lengthM * Math.cos(phi)) * b[0] + (dy - lengthM * Math.sin(phi)) * b[1];
    if (s >= 0 && s <= bladeM) return { angle, s };
  }
  return null;
}

const f = (x) => x.toFixed(5);

/** sweptBy in GLSL: the angle the rods stand at as the blade passes over car-frame point p, or -1. */
export function sweptGlsl(layout) {
  const { pivot, lengthM, rest, b, bladeM, foot, sweepRad } = layout;
  const tb = Math.atan2(b[1], b[0]);
  return /* glsl */ `
float bladeTurn(float phi, vec2 d) {
  float angle = atan(sin(phi - ${f(rest)}), cos(phi - ${f(rest)}));
  float s = dot(d - ${f(lengthM)} * vec2(cos(phi), sin(phi)), vec2(${f(b[0])}, ${f(b[1])}));
  return angle >= 0.0 && angle <= ${f(sweepRad)} && s >= 0.0 && s <= ${f(bladeM)} ? angle : -1.0;
}
float sweptAngle(vec2 p) {
  vec2 d = p - vec2(${f(pivot[0] + foot[0])}, ${f(pivot[1] + foot[1])});
  float k = (${f(b[0])} * d.y - ${f(b[1])} * d.x) / ${f(lengthM)};
  if (abs(k) > 1.0) return -1.0;
  float a = bladeTurn(${f(tb)} + asin(k), d);
  return a >= 0.0 ? a : bladeTurn(${f(tb + Math.PI)} - asin(k), d);
}`;
}

/**
 * The outermost of some triangles, seen from ahead, as a depth at each point of a box of the plan: the car's surface where
 * the wiper is. `each` calls back with every triangle's corners in the car's frame.
 * @param {(fn: (a: number[], b: number[], c: number[]) => void) => void} each
 * @param {{x0: number, y0: number, x1: number, y1: number}} box
 */
export function surfaceOf(each, box) {
  const cols = Math.ceil((box.x1 - box.x0) / STEP_M) + 1, rows = Math.ceil((box.y1 - box.y0) / STEP_M) + 1;
  const depth = new Float32Array(cols * rows).fill(NaN);
  each((a, b, c) => {
    const area = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1]);
    if (Math.abs(area) < 1e-10) return; // seen edge on
    const k0 = Math.max(0, Math.ceil((Math.min(a[0], b[0], c[0]) - box.x0) / STEP_M)), k1 = Math.min(cols - 1, Math.floor((Math.max(a[0], b[0], c[0]) - box.x0) / STEP_M));
    const w0 = Math.max(0, Math.ceil((Math.min(a[1], b[1], c[1]) - box.y0) / STEP_M)), w1 = Math.min(rows - 1, Math.floor((Math.max(a[1], b[1], c[1]) - box.y0) / STEP_M));
    for (let w = w0; w <= w1; w++) {
      for (let k = k0; k <= k1; k++) {
        const x = box.x0 + k * STEP_M, y = box.y0 + w * STEP_M;
        const sb = ((x - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (y - a[1])) / area;
        const sc = ((b[0] - a[0]) * (y - a[1]) - (x - a[0]) * (b[1] - a[1])) / area;
        if (sb < -1e-6 || sc < -1e-6 || sb + sc > 1 + 1e-6) continue;
        const z = a[2] + sb * (b[2] - a[2]) + sc * (c[2] - a[2]);
        if (!(z <= depth[w * cols + k])) depth[w * cols + k] = z;
      }
    }
  });
  /** The depth here and its slopes across and up into out; false where there is no surface. */
  const lie = (x, y, out) => {
    const u = (x - box.x0) / STEP_M, v = (y - box.y0) / STEP_M;
    if (!(u >= 0 && v >= 0 && u < cols - 1 && v < rows - 1)) return false;
    const k = Math.floor(v) * cols + Math.floor(u);
    const here = depth[k], across = depth[k + 1] - here, up = depth[k + cols] - here;
    const sum = here + across + up + depth[k + cols + 1];
    if (sum !== sum) return false; // a corner has no surface
    out[0] = here + across * (u - Math.floor(u)) + up * (v - Math.floor(v));
    out[1] = across / STEP_M;
    out[2] = up / STEP_M;
    return true;
  };
  return { lie, box };
}

/** The box of the plan the wiper can reach, with room for its parts. */
export function reachBox(layout) {
  const xs = [layout.pivot[0], layout.second[0]], ys = [layout.pivot[1], layout.second[1]];
  for (let i = 0; i <= 8; i++) {
    for (const s of [0, layout.bladeM]) {
      const [x, y] = bladeAt(layout, (layout.sweepRad * i) / 8, s);
      xs.push(x);
      ys.push(y);
    }
  }
  const pad = 0.08;
  return { x0: Math.min(...xs) - pad, y0: Math.min(...ys) - pad, x1: Math.max(...xs) + pad, y1: Math.max(...ys) + pad };
}

/**
 * The car's outermost surface under a point of the plan (the body's, which has the glass in it: the A car's pane runs on
 * under its frame, 16 cm behind it); off it, the body a little toward the reach's middle.
 */
function surfaceAt(layout, body, x, y, lie) {
  if (body.lie(x, y, lie)) return;
  const [cx, cy] = bladeAt(layout, layout.sweepRad / 2, layout.bladeM / 2);
  for (let t = 0.02; t <= 1; t += 0.02) if (body.lie(x + (cx - x) * t, y + (cy - y) * t, lie)) return;
  lie.fill(0);
}

/**
 * Writes the wiper's corners, and the first time its triangles, for the rods at `angle` and the rubber leaning `lean`
 * (1 or -1, against the way it last moved). Each part is laid on the car's surface: `on` puts a point of the plan
 * `h` metres out from it, along its normal.
 */
function build(out, layout, body, angle, lean) {
  const lie = [0, 0, 0];
  const at = (x, y) => {
    surfaceAt(layout, body, x, y, lie);
    return { z: lie[0], n: new THREE.Vector3(-lie[1], -lie[2], 1).normalize() };
  };
  /** The highest the surface comes within a rod's reach of a point of the plan, over a moulding's steep curve. */
  const highest = (x, y) => {
    let z = -Infinity;
    for (const dx of [-ROD_REACH_M, 0, ROD_REACH_M]) for (const dy of [-ROD_REACH_M, 0, ROD_REACH_M]) z = Math.max(z, at(x + dx, y + dy).z);
    return z;
  };
  const on = (x, y, h) => {
    const { z, n } = at(x, y);
    return new THREE.Vector3(x, y, z).addScaledVector(n, h);
  };
  const v = (p) => {
    out.pos[out.n * 3] = p.x;
    out.pos[out.n * 3 + 1] = p.y;
    out.pos[out.n * 3 + 2] = p.z;
    out.tag[out.n] = out.paint;
    return out.n++;
  };
  const quad = (a, b, c, d) => out.idx && out.idx.push(a, b, c, a, c, d);
  const tri = (a, b, c) => out.idx && out.idx.push(a, b, c);

  /** A ring of `sides` corners round a point, square to `axis`, starting toward `ref`. */
  const ring = (centre, axis, ref, r, sides) => {
    const u = new THREE.Vector3().crossVectors(axis, ref).normalize();
    const w = new THREE.Vector3().crossVectors(u, axis).normalize();
    const first = out.n;
    for (let i = 0; i < sides; i++) {
      const t = (2 * Math.PI * i) / sides;
      v(centre.clone().addScaledVector(w, r * Math.cos(t)).addScaledVector(u, r * Math.sin(t)));
    }
    return first;
  };
  const joinRings = (a, b, sides) => {
    for (let i = 0; i < sides; i++) quad(a + i, a + ((i + 1) % sides), b + ((i + 1) % sides), b + i);
  };
  const capRing = (r, sides, flip) => {
    for (let i = 1; i + 1 < sides; i++) (flip ? tri(r, r + i + 1, r + i) : tri(r, r + i, r + i + 1));
  };
  /** A round part along a line of centres, radii at each, closed at both ends. */
  const tube = (centres, radii, ref, sides = SIDES) => {
    const rings = centres.map((c, i) => {
      const next = centres[Math.min(i + 1, centres.length - 1)], prev = centres[Math.max(i - 1, 0)];
      return ring(c, next.clone().sub(prev).normalize(), ref, radii[i], sides);
    });
    for (let i = 0; i + 1 < rings.length; i++) joinRings(rings[i], rings[i + 1], sides);
    capRing(rings[0], sides, false);
    capRing(rings.at(-1), sides, true);
  };
  /** A flat-sided part along a line of centres: width across and thickness out at each, square ends. */
  const bar = (centres, widths, thicks, outward) => {
    const corners = centres.map((c, i) => {
      const next = centres[Math.min(i + 1, centres.length - 1)], prev = centres[Math.max(i - 1, 0)];
      const along = next.clone().sub(prev).normalize();
      const across = new THREE.Vector3().crossVectors(outward, along).normalize();
      const up = new THREE.Vector3().crossVectors(along, across).normalize();
      const first = out.n;
      for (const [s, t] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) v(c.clone().addScaledVector(across, (s * widths[i]) / 2).addScaledVector(up, (t * thicks[i]) / 2));
      return first;
    });
    for (let i = 0; i + 1 < corners.length; i++) joinRings(corners[i], corners[i + 1], 4);
    quad(corners[0] + 3, corners[0] + 2, corners[0] + 1, corners[0]);
    const e = corners.at(-1);
    quad(e, e + 1, e + 2, e + 3);
  };

  const u = new THREE.Vector3(Math.cos(layout.rest + angle), Math.sin(layout.rest + angle), 0);
  const [px, py] = layout.pivot;
  const base = at(px, py);
  const axis = base.n;
  const origin = new THREE.Vector3(px, py, base.z);
  const up = (h) => origin.clone().addScaledVector(axis, h);
  const armWay = u.clone().addScaledVector(axis, -u.dot(axis)).normalize();
  const across = new THREE.Vector3().crossVectors(axis, armWay).normalize();
  const headMid = (HEAD.low + HEAD.high) / 2;

  out.paint = 0; // satin black metal
  tube([up(-0.004), up(BASE.top * 0.6), up(BASE.top)], [BASE.r, BASE.r, BASE.r * 0.8], armWay, 8); // the housing
  tube([up(BASE.top), up(SPINDLE.top)], [SPINDLE.r, SPINDLE.r], armWay);
  bar([up(headMid).addScaledVector(armWay, -0.012), up(headMid).addScaledVector(armWay, HEAD.end)], [HEAD.w, ARM.w[0] + 0.004], [HEAD.high - HEAD.low, HEAD.high - HEAD.low - 0.002], axis);
  tube([up(NUT.low), up(NUT.high)], [NUT.r, NUT.r], armWay, 6); // the hexagon nut
  out.paint = 1; // the cap's top, rubbed bright
  tube([up(CAP.low), up(CAP.high - 0.004), up(CAP.high)], [CAP.r, CAP.r * 0.85, CAP.r * 0.35], armWay, 8);
  out.paint = 0;
  // The hinge pin across the head's end, and the spring from the head along the arm.
  const knuckle = up(HEAD.high - 0.003).addScaledVector(armWay, HEAD.end - 0.006);
  tube([knuckle.clone().addScaledVector(across, -0.016), knuckle.clone().addScaledVector(across, 0.016)], [0.004, 0.004], axis);
  const springs = Array.from({ length: SPRING.ribs * 2 + 1 }, (_, i) => up(HEAD.high + 0.006).addScaledVector(armWay, SPRING.from + ((SPRING.to - SPRING.from) * i) / (SPRING.ribs * 2)));
  tube(springs, springs.map((_, i) => (i % 2 ? SPRING.r * 0.7 : SPRING.r)), axis, 5);

  // The rods, from the head and from the second pivot to the coupler at their ends, clear of the car's surface.
  const tip = tipAt(layout, angle);
  const tip2 = [tip[0] + layout.second[0] - px, tip[1] + layout.second[1] - py];
  const endH = (COUPLER.low + COUPLER.high) / 2;
  const rodLine = (from, to) => Array.from({ length: ROD_STATIONS }, (_, i) => {
    const t = i / (ROD_STATIONS - 1);
    const straight = from.clone().lerp(on(to[0], to[1], endH), t);
    straight.z = Math.max(straight.z, highest(straight.x, straight.y) + ROD_CLEAR_M); // out ahead, square to the plan: a push along a steep surface's normal slides it into the surface
    return straight;
  });
  const arm = rodLine(knuckle.clone().addScaledVector(armWay, 0.004).addScaledVector(axis, -0.002), tip);
  const taper = (ends) => arm.map((_, i) => ends[0] + ((ends[1] - ends[0]) * i) / (arm.length - 1));
  out.paint = 1; // the arm's edges, rubbed bright
  bar(arm, taper(ARM.w), taper(ARM.t), axis);
  out.paint = 0;
  const second = at(layout.second[0], layout.second[1]);
  const pin = new THREE.Vector3(layout.second[0], layout.second[1], second.z);
  tube([pin.clone().addScaledVector(second.n, -0.003), pin.clone().addScaledVector(second.n, 0.024)], [0.009, 0.007], armWay, 6);
  tube(rodLine(pin.clone().addScaledVector(second.n, 0.02), tip2), Array(ROD_STATIONS).fill(ROD.r), axis);

  // The coupler joining the rods' ends, the link down from it, and the blade held under that.
  const out1 = at(tip[0], tip[1]).n;
  const c0 = on(tip[0], tip[1], endH), c1 = on(tip2[0], tip2[1], endH);
  const way = c1.clone().sub(c0).normalize();
  bar([c0.clone().addScaledVector(way, -0.01), c1.clone().addScaledVector(way, 0.01)], [COUPLER.w, COUPLER.w], [COUPLER.high - COUPLER.low, COUPLER.high - COUPLER.low], out1);
  const foot = bladeAt(layout, angle, 0);
  const held = Math.max(0, Math.min(layout.bladeM, (tip[0] - foot[0]) * layout.b[0] + (tip[1] - foot[1]) * layout.b[1]));
  const [hx, hy] = bladeAt(layout, angle, held);
  bar([on(tip[0], tip[1], COUPLER.low), on(hx, hy, SPINE.high)], [0.009, 0.009], [0.008, 0.008], out1);

  const stations = Array.from({ length: BLADE_STATIONS }, (_, i) => bladeAt(layout, angle, (layout.bladeM * i) / (BLADE_STATIONS - 1)));
  bar(stations.map(([x, y]) => on(x, y, (SPINE.low + SPINE.high) / 2)), Array(BLADE_STATIONS).fill(SPINE.w), Array(BLADE_STATIONS).fill(SPINE.high - SPINE.low), out1);
  for (const share of CLAW.at) {
    const s = layout.bladeM * share;
    const [a, b] = [bladeAt(layout, angle, s - CLAW.len / 2), bladeAt(layout, angle, s + CLAW.len / 2)];
    bar([on(a[0], a[1], (CLAW.low + CLAW.high) / 2), on(b[0], b[1], (CLAW.low + CLAW.high) / 2)], [CLAW.w, CLAW.w * 0.8], [CLAW.high - CLAW.low, CLAW.high - CLAW.low], out1);
  }
  // The rubber: a thin wedge from the holder down to the glass, its edge trailing behind the way it moves.
  out.paint = 2;
  const blade = new THREE.Vector3(layout.b[0], layout.b[1], 0);
  const rows = stations.map(([x, y]) => {
    const side = new THREE.Vector3().crossVectors(at(x, y).n, blade).normalize().multiplyScalar(lean);
    const first = v(on(x, y, SPINE.low).addScaledVector(side, -RUBBER.w / 2));
    v(on(x, y, SPINE.low).addScaledVector(side, RUBBER.w / 2));
    v(on(x, y, RUBBER.edge).addScaledVector(side, LIP_LEAN_M));
    return first;
  });
  for (let i = 0; i + 1 < rows.length; i++) {
    const [a, b] = [rows[i], rows[i + 1]];
    quad(a, b, b + 2, a + 2);
    quad(a + 1, a + 2, b + 2, b + 1);
  }
  tri(rows[0], rows[0] + 2, rows[0] + 1);
  tri(rows.at(-1), rows.at(-1) + 1, rows.at(-1) + 2);
}

const MAX_CORNERS = 900;
const PAINT = [new THREE.Color(0.022, 0.024, 0.027), new THREE.Color(0.085, 0.087, 0.09), new THREE.Color(0.008, 0.008, 0.009)]; // satin black, worn, rubber

/**
 * A wiper's geometry in a mesh's frame, and the way to pose it again.
 * @param {object} wiper trains.js car.wiper
 * @param {{lie: Function}} body the car's whole outside there, which the rods and the pivot keep clear of
 * @param {THREE.Matrix4} fromCar the mesh's frame from the car's
 * @param {boolean} painted with corner colours for the worn edges and the rubber (the cab's copy, which has a material of its own)
 */
export function createWiper(wiper, body, fromCar, painted) {
  const layout = layoutOf(wiper);
  const out = { pos: new Float32Array(MAX_CORNERS * 3), tag: new Uint8Array(MAX_CORNERS), n: 0, idx: [], paint: 0 };
  build(out, layout, body, 0, -1); // at rest after the stroke back
  const geometry = new THREE.BufferGeometry();
  const position = new THREE.BufferAttribute(out.pos.slice(0, out.n * 3), 3);
  geometry.setAttribute('position', position);
  geometry.setIndex(out.idx);
  if (painted) {
    const colour = new Float32Array(out.n * 3);
    for (let i = 0; i < out.n; i++) PAINT[out.tag[i]].toArray(colour, i * 3);
    geometry.setAttribute('color', new THREE.BufferAttribute(colour, 3));
  }
  position.applyMatrix4(fromCar);
  geometry.computeVertexNormals();
  const normal = geometry.attributes.normal;
  let table = null; // worked out on the first pose: only the player's cab moves its wiper (cabRain.js does it as the game loads)
  return {
    geometry,
    layout,
    /** In the car's frame, the corners as posed last (for the checks). */
    corners: () => position.clone().applyMatrix4(fromCar.clone().invert()),
    /**
     * Pose it with the rods at `angle` from rest, the rubber leaning against the way it moves (1 or -1): a blend of the two
     * poses worked out ahead nearest it, written into the same buffers, so a moving wiper makes no garbage.
     */
    pose(angle, lean) {
      table ??= posesOf(geometry, out, layout, body, fromCar);
      const at = Math.min(Math.max(angle / layout.sweepRad, 0), 1) * POSE_STEPS;
      const step = Math.min(Math.floor(at), POSE_STEPS - 1), t = at - step;
      const row = (lean > 0 ? POSE_STEPS + 1 : 0) + step;
      blend(position, table.positions, row, t);
      blend(normal, table.normals, row, t);
    },
  };
}

/** Write into an attribute the share t of the way from one row of poses to the next. */
function blend(attribute, poses, row, t) {
  const array = attribute.array, size = array.length, a = row * size, b = a + size;
  for (let k = 0; k < size; k++) array[k] = poses[a + k] + (poses[b + k] - poses[a + k]) * t;
  attribute.needsUpdate = true;
}

/** How many steps of the sweep the moving wiper's poses are worked out at, each way: 1.5 degrees on the A car's sweep, the widest. */
const POSE_STEPS = 48;

/** The corners and their normals at every step of the sweep, leaning back (rows 0 to POSE_STEPS) and forward (the rest). */
function posesOf(geometry, out, layout, body, fromCar) {
  const scratch = geometry.clone();
  const size = scratch.attributes.position.array.length;
  const positions = new Float32Array(size * (POSE_STEPS + 1) * 2), normals = new Float32Array(positions.length);
  const again = { ...out, idx: null };
  let row = 0;
  for (const lean of [-1, 1]) {
    for (let i = 0; i <= POSE_STEPS; i++, row++) {
      again.n = 0;
      build(again, layout, body, (layout.sweepRad * i) / POSE_STEPS, lean);
      scratch.attributes.position.array.set(again.pos.subarray(0, size));
      scratch.attributes.position.applyMatrix4(fromCar);
      scratch.computeVertexNormals();
      positions.set(scratch.attributes.position.array, row * size);
      normals.set(scratch.attributes.normal.array, row * size);
    }
  }
  scratch.dispose();
  return { positions, normals };
}

/** The triangles of some meshes, in `frame`'s coordinates, for surfaceOf. */
function trianglesOf(meshes, frame) {
  return (fn) => {
    const toFrame = new THREE.Matrix4();
    const p = new THREE.Vector3();
    for (const mesh of meshes) {
      toFrame.copy(frame.matrixWorld).invert().multiply(mesh.matrixWorld);
      const { position } = mesh.geometry.attributes;
      const index = mesh.geometry.index;
      const count = index ? index.count : position.count;
      const corner = (i) => p.fromBufferAttribute(position, index ? index.getX(i) : i).applyMatrix4(toFrame).toArray();
      for (let i = 0; i + 2 < count; i += 3) fn(corner(i), corner(i + 1), corner(i + 2));
    }
  };
}

const OLD_WIPER = /^(wiper|wiper_and_camera)$/;
const GLASS = /^windshield_glass_/;

/**
 * The surfaces a car model's wiper lies on, from the model: its operator's pane, and its whole outside there.
 * @param {THREE.Object3D} root a car model as loaded, standing at its own origin
 * @param {object} wiper trains.js car.wiper
 */
export function surfacesOf(root, wiper) {
  root.updateMatrixWorld(true);
  const exterior = root.getObjectByName('exterior') ?? root;
  const box = reachBox(layoutOf(wiper));
  const toRoot = new THREE.Matrix4();
  const near = [];
  exterior.traverse((mesh) => {
    if (!mesh.isMesh || OLD_WIPER.test(mesh.name)) return;
    if (!mesh.geometry.boundingBox) mesh.geometry.computeBoundingBox();
    const b = mesh.geometry.boundingBox.clone().applyMatrix4(toRoot.copy(root.matrixWorld).invert().multiply(mesh.matrixWorld));
    if (b.max.x > box.x0 && b.min.x < box.x1 && b.max.y > box.y0 && b.min.y < box.y1) near.push(mesh);
  });
  return {
    glass: surfaceOf(trianglesOf(near.filter((mesh) => GLASS.test(mesh.name)), root), box),
    body: surfaceOf(trianglesOf(near, root), box),
  };
}

/**
 * Put the built wiper in place of a loaded car model's box bars: in the outside's own wiper mesh, which keeps its name,
 * material and attributes so it still joins the car's batch (carBatch.js), and in the cab's copy, cab_wiper, which
 * cabRain.js poses as it moves (userData.wiper). The D car's outside wiper shares its mesh with the camera dome and the
 * anticlimber: only the triangles the cab's copy also has, the old wiper's, are taken out of it.
 * @param {THREE.Object3D} root a car model as loaded, standing at its own origin
 * @param {object} wiper trains.js car.wiper
 */
export function fitWipers(root, wiper) {
  if (!wiper?.blade) return;
  const { body } = surfacesOf(root, wiper);
  const exterior = root.getObjectByName('exterior') ?? root;
  const outside = [];
  exterior.traverse((o) => o.isMesh && OLD_WIPER.test(o.name) && outside.push(o));
  const cab = root.getObjectByName('cab_wiper');
  const fromCar = (mesh) => new THREE.Matrix4().copy(mesh.matrixWorld).invert().multiply(root.matrixWorld);
  const oldCorners = cab?.isMesh ? cornersOf(cab, root) : null;
  for (const mesh of outside) {
    const built = createWiper(wiper, body, fromCar(mesh), false).geometry;
    mesh.geometry = mesh.name === 'wiper' || !oldCorners ? built : withoutOld(mesh, root, oldCorners, built);
  }
  if (!cab?.isMesh) return;
  const built = createWiper(wiper, body, fromCar(cab), true);
  cab.geometry = built.geometry;
  const material = cab.material.clone(); // its own: satin metal, with its worn edges and rubber in the corners' colours
  Object.assign(material, { vertexColors: true, metalness: 0.55, roughness: 0.5 });
  material.color.setRGB(1, 1, 1);
  cab.material = material;
  cab.castShadow = false; // outside the glass: its shadow would fall on the cab's walls
  cab.userData.wiper = built;
}

const key = (x, y, z) => `${x},${y},${z}`;
/** Whether a corner of the old wiper lies within a millimetre and a half of p (the two meshes are quantized apart). */
const isOld = (old, p) => {
  const [x, y, z] = [p.x, p.y, p.z].map((m) => Math.round(m * 1000));
  for (let i = -1; i <= 1; i++) for (let j = -1; j <= 1; j++) for (let k = -1; k <= 1; k++) if (old.has(key(x + i, y + j, z + k))) return true;
  return false;
};

/** A mesh's corners in `frame`'s coordinates, to the millimetre. */
function cornersOf(mesh, frame) {
  const toFrame = new THREE.Matrix4().copy(frame.matrixWorld).invert().multiply(mesh.matrixWorld);
  const set = new Set();
  const p = new THREE.Vector3();
  const { position } = mesh.geometry.attributes;
  for (let i = 0; i < position.count; i++) {
    p.fromBufferAttribute(position, i).applyMatrix4(toFrame);
    set.add(key(Math.round(p.x * 1000), Math.round(p.y * 1000), Math.round(p.z * 1000)));
  }
  return set;
}

/** A mesh's own triangles but those whose corners are all the old wiper's, and the built wiper with them. */
function withoutOld(mesh, frame, old, built) {
  const toFrame = new THREE.Matrix4().copy(frame.matrixWorld).invert().multiply(mesh.matrixWorld);
  const { position } = mesh.geometry.attributes;
  const index = mesh.geometry.index;
  const count = index ? index.count : position.count;
  const p = new THREE.Vector3();
  const kept = [];
  for (let i = 0; i + 2 < count; i += 3) {
    const corners = [0, 1, 2].map((k) => (index ? index.getX(i + k) : i + k));
    if (!corners.every((c) => isOld(old, p.fromBufferAttribute(position, c).applyMatrix4(toFrame)))) kept.push(...corners);
  }
  const positions = new Float32Array((position.count + built.attributes.position.count) * 3);
  for (let i = 0; i < position.count; i++) p.fromBufferAttribute(position, i).toArray(positions, i * 3);
  positions.set(built.attributes.position.array, position.count * 3);
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.BufferAttribute(positions, 3));
  geometry.setIndex([...kept, ...Array.from(built.index.array, (i) => i + position.count)]);
  geometry.computeVertexNormals();
  geometry.userData.oldTriangles = count / 3 - kept.length / 3;
  return geometry;
}

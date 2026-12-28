// Ambient occlusion: the darkening where surfaces meet (station corners, under the platform edge,
// round the rail seats in the ballast, at the foot of a building), worked out from the depth of
// the finished frame.
//
// A pass after the scene is drawn reads the frame's depth, rebuilds each pixel's position and
// facing from it, and looks out along a few directions on the screen for the highest nearby
// surface in each (the horizon, within OCCLUSION.radiusM, as horizon-based and ground-truth
// ambient occlusion do): the higher the horizons round a point, the darker it is. It works in
// a buffer of its own, at most one texel per screen pixel (Render quality sets how coarse), from a
// copy of the depth at that size as distances (a texture a quarter the size of a retina frame's
// depth reads far faster for the many lookups each texel makes: 3.5 ms a frame at 1512x945 x2
// with the frame's own depth), then
// blurs that buffer without crossing depth edges. The tone-map pass (grade.js) reads the result
// back at full size, picking the texels whose depth matches the pixel's, and multiplies it in
// before tone mapping, so it adds no full-screen copy of its own.
//
// Tunnels and stations carry their light baked in, and the bake already darkened their corners,
// so the occlusion is lighter there than in the open air (`daylight`, from environment.js).
//
// The same pass darkens the ground under the train (CONTACT): the trackbed between and round the
// rails under each car gets little of the station's or the sky's light, and screen-space occlusion
// can't see that far under a car body. Each car is a soft box under its floor, in the car's own
// frame, tested against each pixel's position; nothing is drawn for it.
import { FullScreenQuad, Pass } from 'three/addons/postprocessing/Pass.js';
import { FloatType, HalfFloatType, LinearFilter, Matrix4, NearestFilter, RedFormat, RGBAFormat, ShaderMaterial, Vector2, Vector3, Vector4, WebGLRenderTarget } from 'three';
import { createFarShadow, createSunShadow, drawFarShadow, drawSunShadow, FAR_SHADOW, setSunShadowLevel, SUN_SHADOW } from './sunShadows.js';
import { DAY_GLSL, PLACE } from './placeLight.js';

export const OCCLUSION = {
  radiusM: 1, // how far round a point geometry can darken it
  maxRadiusPx: 64, // close to the camera the radius is capped at this many buffer texels
  // A horizon counts by the sine of its height over the surface, less this, so a flat floor
  // (heights near 0, from depth steps) never darkens itself. Angles, not metres, so the cab's
  // corners at 1 m and a building's foot at 50 m darken alike.
  sineBias: 0.1,
  // A horizon fades out from this share of the radius to the full radius.
  fadeFromShare: 0.6,
  fadeFromM: 70, // past this the haze and fog carry the picture, and the occlusion fades out
  fadeToM: 180,
  // How much of the occlusion shows: in tunnels and stations (daylight 0), in the open air (1).
  strengthBaked: 0.75,
  carFloor: 0.45, // the least light a car's corner keeps by day, whose own lamps light it
  strengthOpen: 1,
  // The share of the sky's light a horizon keeps from a point is the square of its sine: a wall's foot loses half, a point as far
  // from a trim as the trim is deep loses 0.15. Summed as plain sines it was three times that, a black smudge round every trim
  // and pipe on a pale wall. A little over the true 1, as the bounced light in a corner is less too.
  intensity: 1.5,
  // Per effects level (renderQuality.js): texels per screen pixel, and directions and steps along
  // each per texel.
  levels: {
    best: { scale: 1, directions: 8, steps: 6 },
    high: { scale: 1, directions: 6, steps: 4 },
    balanced: { scale: 0.5, directions: 4, steps: 3 },
    performance: null, // off
    phone: null,
  },
};

const REACH_M = FAR_SHADOW.fadeM[1]; // past this there is neither occlusion nor shadow

const FULL_SCREEN_VERTEX = /* glsl */ `
  varying vec2 vUv;
  void main() { vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }`;

// View-space position from the depth buffer. Shared with the tone-map pass (OCCLUSION_GLSL), a
// GLSL 1 shader, so three's packing chunk (GLSL 3 only) can't be included: viewDepth is its
// perspectiveDepthToViewZ written out.
export const DEPTH_GLSL = /* glsl */ `
  uniform sampler2D tDepth;
  uniform vec2 cameraNearFar; // far before near where the depth is reversed: the same sum then holds
  uniform vec2 unproject; // 1 / projection[0][0], 1 / projection[1][1]
  float viewDepth(vec2 uv) {
    float n = cameraNearFar.x, f = cameraNearFar.y;
    return (n * f) / ((f - n) * texture2D(tDepth, uv).x - f);
  }
  vec3 viewPosition(vec2 uv, float z) { return vec3((uv * 2.0 - 1.0) * unproject * -z, z); }`;

// The frame's depth as distances from the camera, at the occlusion buffer's size. On a retina screen,
// and at Balanced, that is half the frame's: every texel's middle falls on the border of two depth
// pixels, and reading the nearest took one or the other row by row, so a flat floor seemed to step and
// dark bands ran across the ground. Depth is linear across the screen on a flat surface, so the
// four pixels round the point are mixed, except across an object's edge, where the nearest one holds.
const DISTANCE_FRAGMENT = /* glsl */ `
  ${DEPTH_GLSL}
  varying vec2 vUv;
  void main() {
    vec2 size = vec2(textureSize(tDepth, 0));
    vec2 at = vUv * size - 0.5;
    vec2 f = fract(at);
    vec2 base = (floor(at) + 0.5) / size;
    vec2 t = 1.0 / size;
    vec4 depth = vec4(texture2D(tDepth, base).x, texture2D(tDepth, base + vec2(t.x, 0.0)).x,
      texture2D(tDepth, base + vec2(0.0, t.y)).x, texture2D(tDepth, base + t).x);
    float n = cameraNearFar.x, far = cameraNearFar.y;
    vec4 distance = (n * far) / (far - (far - n) * depth);
    float mixed = mix(mix(depth.x, depth.y, f.x), mix(depth.z, depth.w, f.x), f.y);
    vec2 lowHigh = vec2(min(min(distance.x, distance.y), min(distance.z, distance.w)), max(max(distance.x, distance.y), max(distance.z, distance.w)));
    float nearest = f.y < 0.5 ? (f.x < 0.5 ? distance.x : distance.y) : (f.x < 0.5 ? distance.z : distance.w);
    bool oneSurface = lowHigh.y - lowHigh.x < 0.05 * lowHigh.x;
    gl_FragColor = vec4(oneSurface ? (n * far) / (far - (far - n) * mixed) : nearest, 0.0, 0.0, 1.0);
  }`;

const OCCLUSION_FRAGMENT = /* glsl */ `
  uniform sampler2D tDistance; // DISTANCE_FRAGMENT's output
  uniform vec2 unproject;
  float viewDepth(vec2 uv) { return -texture2D(tDistance, uv).x; }
  vec3 viewPosition(vec2 uv, float z) { return vec3((uv * 2.0 - 1.0) * unproject * -z, z); }
  uniform vec2 depthTexel; // one texel of tDistance, in uv
  uniform vec2 bufferSize; // the occlusion buffer, in texels
  uniform float pixelsPerMetre; // a metre at 1 m from the camera, in buffer texels
  varying vec2 vUv;

  // The sun's shadow (sunShadows.js): how much of the light stays on the point, 1 in the sun.
  uniform sampler2DShadow tSunShadow; // both cascades side by side
  uniform mat4 sunFromView[2]; // a view-space point to the maps' uv and depth, per cascade
  uniform vec4 sunCascade[2]; // each cascade's begin, end and fade start, in distance from the camera
  uniform vec3 sunView; // towards the sun, in view space
  uniform float sunUp; // the sine of its height
  uniform float sunShare; // 1 with the shadow on, 0 deep in a tunnel
  uniform float inCab; // 1 in the cab view, 0 outside: only the cab keeps its light near the camera (SUN_SHADOW.fromM)
  uniform vec2 sunTexel; // one map texel, in uv
  uniform float sunBias; // towards the sun, below 0 where the depth is reversed
  uniform sampler2DShadow tFarShadow; // the still scenery out to FAR_SHADOW.rangeM
  uniform mat4 farFromView;
  uniform vec4 mouthA, mouthB; // the nearest tunnel mouths (placeLight.js), in view space
  uniform vec3 beyondA, beyondB; // and the tunnels behind them
  uniform float inTunnel;
  ${DAY_GLSL}
  float farLit(vec3 p, float noise) {
    vec3 s = (farFromView * vec4(p + sunView * ${FAR_SHADOW.towardSunM.toFixed(2)}, 1.0)).xyz;
    if (any(lessThan(s, vec3(0.0))) || any(greaterThan(s, vec3(1.0)))) return 1.0;
    vec2 a = vec2(cos(6.2831853 * noise), sin(6.2831853 * noise)) * ${(1.2 / FAR_SHADOW.mapSize).toFixed(6)}, b = vec2(-a.y, a.x);
    return 0.25 * (texture(tFarShadow, vec3(s.xy + a, s.z)) + texture(tFarShadow, vec3(s.xy - a, s.z))
      + texture(tFarShadow, vec3(s.xy + b, s.z)) + texture(tFarShadow, vec3(s.xy - b, s.z)));
  }
  // x: the light left where the sun's shadow falls, an open-air surface's share (sunToSky); y: the share of the sun's own
  // light left, for a car's pixel, which says itself how much of its light is the sun's.
  vec2 sunLit(vec3 p, vec3 n, float distance, float noise) {
    if (sunShare <= 0.0) return vec2(1.0);
    float level = smoothstep(${FAR_SHADOW.facingFadeM[0].toFixed(1)}, ${FAR_SHADOW.facingFadeM[1].toFixed(1)}, distance);
    float facing = mix(dot(n, sunView), sunUp, level);
    if (facing <= 0.0) return vec2(1.0); // turned from the sun: it is not lit by it anyway
    float day = dayBetween(dot(mouthA.xyz, p) + mouthA.w, dot(mouthB.xyz, p) + mouthB.w, inTunnel);
    if (day <= 0.0) return vec2(1.0); // in a tunnel, which has no sun to lose
    vec4 q = vec4(p + n * ${SUN_SHADOW.normalBiasM.toFixed(2)}, 1.0);
    vec2 r = ${SUN_SHADOW.radiusTexels.toFixed(1)} * sunTexel;
    vec2 a = vec2(cos(6.2831853 * noise), sin(6.2831853 * noise)) * r, b = vec2(-a.y, a.x);
    float lit = distance > sunCascade[1].z ? farLit(p, noise) : 1.0;
    for (int i = 1; i >= 0; i--) { // far to near, so each fade band blends into the cascade behind it
      vec4 c = sunCascade[i];
      if (distance < c.x || distance >= c.y) continue;
      vec3 s = (sunFromView[i] * q).xyz;
      if (any(lessThan(s, vec3(0.0))) || any(greaterThan(s, vec3(1.0)))) continue;
      s.z -= sunBias;
      float cascade = 0.25 * (texture(tSunShadow, vec3(s.xy + a, s.z)) + texture(tSunShadow, vec3(s.xy - a, s.z))
        + texture(tSunShadow, vec3(s.xy + b, s.z)) + texture(tSunShadow, vec3(s.xy - b, s.z)));
      lit = mix(cascade, lit, smoothstep(c.z, c.y, distance));
    }
    float near = max(1.0 - inCab, smoothstep(${SUN_SHADOW.fromM[0].toFixed(1)}, ${SUN_SHADOW.fromM[1].toFixed(1)}, distance));
    float sun = ${SUN_SHADOW.sunToSky.toFixed(2)} * facing;
    float past = 1.0 - smoothstep(${FAR_SHADOW.fadeM[0].toFixed(1)}, ${FAR_SHADOW.fadeM[1].toFixed(1)}, distance);
    float lost = sunShare * day * (1.0 - lit) * near * past; // the share of the sun's light that does not reach the point
    return vec2(1.0 - sun / (sun + 1.0) * lost, 1.0 - lost);
  }

  // The neighbour on the side nearer in depth, so a normal at an object's outline is not
  // made from the background behind it.
  vec3 nearerStep(vec3 p, vec2 uv, vec2 step) {
    vec3 a = viewPosition(uv + step, viewDepth(uv + step));
    vec3 b = viewPosition(uv - step, viewDepth(uv - step));
    return abs(a.z - p.z) < abs(p.z - b.z) ? a - p : p - b;
  }

  void main() {
    float z = viewDepth(vUv);
    float distance = -z;
    if (distance > ${REACH_M.toFixed(1)}) { // far off, or the sky
      gl_FragColor = vec4(1.0, distance, 1.0, 1.0);
      return;
    }
    vec3 p = viewPosition(vUv, z);
    vec3 n = normalize(cross(nearerStep(p, vUv, vec2(depthTexel.x, 0.0)), nearerStep(p, vUv, vec2(0.0, depthTexel.y))));
    if (dot(n, p) > 0.0) n = -n;
    float noise = fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715))));
    if (distance > ${OCCLUSION.fadeToM.toFixed(1)}) { // too far for corners to show, but not for shadows
      gl_FragColor = vec4(1.0, distance, sunLit(p, n, distance, noise));
      return;
    }

    float radiusPx = clamp(${OCCLUSION.radiusM.toFixed(2)} * pixelsPerMetre / distance, 2.0, ${OCCLUSION.maxRadiusPx.toFixed(1)});
    float radiusM = radiusPx * distance / pixelsPerMetre; // what the capped radius covers
    // Each pixel turns the directions and shifts the steps by its own amount (interleaved
    // gradient noise, above); the blur evens it out. The two amounts differ, and the shift covers
    // a whole step, or the gaps between the steps show as rings on a pale wall.
    float shift = fract(52.9829189 * fract(dot(gl_FragCoord.yx + 5.588238, vec2(0.06711056, 0.00583715))));
    float covered = 0.0;
    for (int d = 0; d < DIRECTIONS; d++) {
      float angle = 6.2831853 * (float(d) + noise) / float(DIRECTIONS);
      vec2 toward = vec2(cos(angle), sin(angle)) * radiusPx / bufferSize;
      float horizon = 0.0; // the sine of the highest surface seen this way, faded with distance
      for (int i = 0; i < STEPS; i++) {
        vec2 uv = vUv + toward * (float(i) + 0.05 + 0.95 * shift) / float(STEPS);
        vec3 v = viewPosition(uv, viewDepth(uv)) - p;
        float length_ = length(v);
        float fade = 1.0 - smoothstep(${OCCLUSION.fadeFromShare.toFixed(2)}, 1.0, length_ / radiusM);
        float off = dot(v, n); // how far it stands off this surface
        horizon = max(horizon, fade * (off / max(length_, 1e-6) - ${OCCLUSION.sineBias.toFixed(2)}));
      }
      covered += horizon * horizon;
    }
    float occlusion = max(0.0, 1.0 - ${OCCLUSION.intensity.toFixed(2)} * covered / float(DIRECTIONS));
    occlusion = mix(occlusion, 1.0, smoothstep(${OCCLUSION.fadeFromM.toFixed(1)}, ${OCCLUSION.fadeToM.toFixed(1)}, distance));
    gl_FragColor = vec4(occlusion, distance, sunLit(p, n, distance, noise));
  }`;

// One direction of a 9-tap blur of the occlusion (x) and the sunlight (z and w), each tap weighted down
// by how far its depth (y) is from the centre's.
const BLUR_FRAGMENT = /* glsl */ `
  uniform sampler2D tOcclusion;
  uniform vec2 step; // one texel along the blur, in uv
  varying vec2 vUv;
  void main() {
    vec3 centre = texture2D(tOcclusion, vUv).xyz;
    float tolerance = 0.03 * centre.y + 0.05;
    vec3 sum = vec3(0.0);
    float weights = 0.0;
    for (int i = -4; i <= 4; i++) {
      vec4 tap = texture2D(tOcclusion, vUv + float(i) * step);
      float w = max(0.0, 1.0 - abs(tap.y - centre.y) / tolerance) * (1.0 - abs(float(i)) / 5.0);
      sum += tap.xzw * w;
      weights += w;
    }
    sum /= max(weights, 1e-4);
    gl_FragColor = vec4(sum.x, centre.y, sum.yz);
  }`;

// The shadow under each car of the player's train.
export const CONTACT = {
  maxCars: 10, // a full-length train; the sim runs 8 (config.js CARS)
  floorM: 0.99, // the car floor over the top of rail (config.js CAR.eye: 39 in per Wikipedia)
  halfWidthM: 1.45, // inside the 3.2 m (10.5 ft) body, so the body's own sides are not darkened
  softM: 0.35, // the edge of the shadow fades over this much either side
  fromBelowM: 0.05, // darkening starts this far under the floor, so the cab floor stays clear...
  fullBelowM: 0.25,
  fadeBelowM: 1.5, // ...and fades out from this far under the floor to fadeToM (the ground under an aerial)
  fadeToM: 4,
  strength: 0.6, // the darkening right under a car
  reachM: 250, // no pixel farther than this from the camera is tested
};

const CONTACT_GLSL = /* glsl */ `
  uniform mat4 contactFromView[${CONTACT.maxCars}]; // each car's frame from the camera's
  uniform vec2 contactLength[${CONTACT.maxCars}]; // each car's rear and front ends along its z
  uniform float contactCars;
  float contactAt(vec2 uv) {
    if (contactCars < 0.5) return 1.0;
    float z = viewDepth(uv);
    if (-z > ${CONTACT.reachM.toFixed(1)}) return 1.0;
    vec4 p = vec4(viewPosition(uv, z), 1.0);
    float lit = 1.0;
    for (int i = 0; i < ${CONTACT.maxCars}; i++) {
      if (float(i) >= contactCars) break;
      vec3 q = (contactFromView[i] * p).xyz;
      float below = ${CONTACT.floorM.toFixed(2)} - q.y;
      float out_ = max(abs(q.x) - ${CONTACT.halfWidthM.toFixed(2)}, max(contactLength[i].x - q.z, q.z - contactLength[i].y));
      float under = smoothstep(${CONTACT.fromBelowM.toFixed(2)}, ${CONTACT.fullBelowM.toFixed(2)}, below) * (1.0 - smoothstep(${CONTACT.fadeBelowM.toFixed(2)}, ${CONTACT.fadeToM.toFixed(2)}, below));
      float inside = 1.0 - smoothstep(-${CONTACT.softM.toFixed(2)}, ${CONTACT.softM.toFixed(2)}, out_);
      lit = min(lit, 1.0 - ${CONTACT.strength.toFixed(2)} * inside * under);
    }
    return lit;
  }`;

/**
 * The occlusion read back in the tone-map pass: `occlusionAt(uv)` gives 1 (open) to 0 (covered)
 * for the full-size pixel at uv, from the four buffer texels round it, each weighted by how
 * close its depth is to the pixel's, so the darkening keeps to the surface it belongs to.
 */
export const OCCLUSION_GLSL = /* glsl */ `
  ${DEPTH_GLSL}
  uniform sampler2D tOcclusion;
  uniform vec2 occlusionTexel;
  uniform float occlusionStrength; // 0 turns it off
  uniform vec2 frameTexel; // one pixel of the frame, in uv
  uniform float occlusionShown; // 1 draws the occlusion alone, in grey, for tuning (grade.showOcclusion); 2 to 4 its inputs
  // mark: the frame's alpha. A car's pixel gives -1 - the share of its light that came straight from the sun (placeLight.js),
  // and its shadow takes just that. Every other pixel loses an open-air surface's share in shade.
  // A car's corners never go darker than in a tunnel, as the saloon's own lamps light them: by day a passenger's
  // side was black beside the seat.
  const vec3 SUN_OVER_SKY = vec3(1.158, 0.976, 0.772); // each channel's sun to sky against the grey one
  vec3 occlusionAt(vec2 uv, float mark) {
    if (occlusionStrength <= 0.0) return vec3(1.0);
    float distance = -viewDepth(uv);
    if (distance > ${REACH_M.toFixed(1)}) return vec3(1.0); // the sky and far off: nothing to read
    vec2 base = (floor(uv / occlusionTexel - 0.5) + 0.5) * occlusionTexel;
    vec2 f = fract(uv / occlusionTexel - 0.5);
    float sum = 0.0, sun = 0.0, sunOwn = 0.0, weights = 0.0;
    for (int j = 0; j < 2; j++) {
      for (int i = 0; i < 2; i++) {
        vec4 tap = texture2D(tOcclusion, base + vec2(float(i), float(j)) * occlusionTexel);
        float bilinear = (i == 0 ? 1.0 - f.x : f.x) * (j == 0 ? 1.0 - f.y : f.y);
        float w = (bilinear + 1e-3) / (abs(tap.y - distance) / (0.02 * distance + 0.05) + 0.1);
        sum += tap.x * w;
        sun += tap.z * w;
        sunOwn += tap.w * w;
        weights += w;
      }
    }
    float open = mix(1.0, sum / weights, occlusionStrength);
    if (mark < -0.5) open = max(open, ${OCCLUSION.carFloor.toFixed(2)});
    float lost = 1.0 - sunOwn / weights; // the share of the sun's light that does not reach the point
    if (lost < 1e-3) return vec3(open);
    // A marked pixel's shade has the same colour as an open one's, or a shadow changes colour where the cover of a roof begins.
    float share = clamp(mark < -0.5 ? -1.0 - mark : (1.0 - sun / weights) / lost, 0.0, 0.95); // the sun's share of the light, as stored: sun / (sun + sky)
    vec3 sunToSky = share / (1.0 - share) * SUN_OVER_SKY;
    return open * (1.0 - sunToSky / (sunToSky + 1.0) * lost);
  }
  ${CONTACT_GLSL}
  vec3 occlusionShownAs(vec2 uv) {
    if (occlusionShown < 1.5) return vec3(occlusionAt(uv, 1.0));
    if (occlusionShown < 2.5) return vec3(fract(-viewDepth(uv) / 5.0)); // the frame's depth, a band every 5 m
    if (occlusionShown > 6.5) return vec3(texture2D(tOcclusion, uv).z); // 7: the sunlight left by the sun's shadow
    if (occlusionShown < 3.5 || occlusionShown > 5.5) return vec3(texture2D(tOcclusion, uv).x); // the buffer, not upsampled (6: nor blurred)
    if (occlusionShown < 4.5) return vec3(fract(texture2D(tOcclusion, uv).y / 5.0)); // the buffer's depth
    // 5: the facing rebuilt from depth (view space, x red, y green, z blue)
    float z = viewDepth(uv);
    vec3 p = viewPosition(uv, z);
    vec2 t = frameTexel;
    vec3 dx = viewPosition(uv + vec2(t.x, 0.0), viewDepth(uv + vec2(t.x, 0.0))) - p;
    vec3 dy = viewPosition(uv + vec2(0.0, t.y), viewDepth(uv + vec2(0.0, t.y))) - p;
    vec3 n = normalize(cross(dx, dy));
    if (dot(n, p) > 0.0) n = -n;
    return n * 0.5 + 0.5;
  }`;

/** The uniforms OCCLUSION_GLSL reads, for the tone-map pass. */
export function occlusionUniforms() {
  return {
    tDepth: { value: null },
    cameraNearFar: { value: new Vector2(0.1, 1000) },
    unproject: { value: new Vector2(1, 1) },
    tOcclusion: { value: null },
    occlusionTexel: { value: new Vector2(1, 1) },
    occlusionStrength: { value: 0 },
    occlusionShown: { value: 0 },
    frameTexel: { value: new Vector2(1, 1) },
    contactFromView: { value: Array.from({ length: CONTACT.maxCars }, () => new Matrix4()) },
    contactLength: { value: Array.from({ length: CONTACT.maxCars }, () => new Vector2()) },
    contactCars: { value: 0 },
  };
}

/**
 * @param {import('three').Scene} scene drawn into the sun's shadow maps (sunShadows.js)
 * @param {import('three').PerspectiveCamera} camera
 * @param {object} composite the tone-map pass's uniforms, with occlusionUniforms() in them
 */
export class OcclusionPass extends Pass {
  constructor(scene, camera, composite) {
    super();
    this.sunShadow = createSunShadow(scene);
    this.farShadow = createFarShadow(scene);
    this.sunUniforms = {
      tSunShadow: { value: null },
      sunBias: { value: SUN_SHADOW.bias },
      sunFromView: { value: [new Matrix4(), new Matrix4()] },
      sunCascade: { value: [new Vector4(), new Vector4()] },
      sunView: { value: new Vector3() },
      sunUp: { value: 0.5 },
      sunShare: { value: 0 },
      inCab: { value: 1 },
      sunTexel: { value: new Vector2(1, 1) },
      tFarShadow: { value: null },
      farFromView: { value: new Matrix4() },
      mouthA: { value: new Vector4() },
      mouthB: { value: new Vector4() },
      beyondA: { value: PLACE.beyondA },
      beyondB: { value: PLACE.beyondB },
      inTunnel: { value: 0 },
    };
    this.worldToView = new Matrix4(); // for the tunnel mouths' planes (placeSun)
    this.sunDirection = new Vector3();
    setSunShadowLevel(this.sunShadow, 'high'); // this.level, until setLevel
    this.needsSwap = false; // it only reads the frame; the tone-map pass applies the result
    this.camera = camera;
    this.composite = composite;
    this.level = 'high';
    this.daylight = 0;
    this.sunInView = true; // false while no sunlit pixel can be in the picture: deep in a tunnel, every mouth out of it
    this.bodies = []; // the train's cars, for the shadow under them (setBodies)
    // Occlusion, distance, the sunlight the sun's shadow leaves
    const options = { type: HalfFloatType, format: RGBAFormat, depthBuffer: false, minFilter: LinearFilter, magFilter: LinearFilter };
    this.raw = new WebGLRenderTarget(1, 1, options);
    // Distances to 180 m need more than a half float's 11 bits for normals made from neighbours.
    this.distances = new WebGLRenderTarget(1, 1, { type: FloatType, format: RedFormat, depthBuffer: false, minFilter: NearestFilter, magFilter: NearestFilter });
    this.blurred = new WebGLRenderTarget(1, 1, options);
    this.size = new Vector2(1, 1); // the frame, in drawing-buffer pixels
    this.pixelRatio = 1;
    this.depthUniforms = { tDepth: composite.tDepth, cameraNearFar: composite.cameraNearFar, unproject: composite.unproject };
    this.materials = {}; // one per sample count, compiled when first used (see compile())
    const blur = new ShaderMaterial({
      uniforms: { tOcclusion: { value: null }, step: { value: new Vector2() } },
      vertexShader: FULL_SCREEN_VERTEX,
      fragmentShader: BLUR_FRAGMENT,
      depthTest: false,
      depthWrite: false,
    });
    this.blurQuad = new FullScreenQuad(blur);
    this.distanceQuad = new FullScreenQuad(new ShaderMaterial({
      uniforms: this.depthUniforms,
      vertexShader: FULL_SCREEN_VERTEX,
      fragmentShader: DISTANCE_FRAGMENT,
      depthTest: false,
      depthWrite: false,
    }));
    this.occlusionQuad = new FullScreenQuad();
    this.wet = null; // the wet ground's reflection (wetReflection.js), drawn after the occlusion when it is set
  }

  occlusionMaterial({ directions, steps }) {
    this.materials[`${directions}x${steps}`] ??= new ShaderMaterial({
      defines: { DIRECTIONS: directions, STEPS: steps },
      uniforms: {
        tDistance: { value: this.distances.texture },
        unproject: this.depthUniforms.unproject,
        depthTexel: { value: new Vector2(1, 1) },
        bufferSize: { value: new Vector2(1, 1) },
        pixelsPerMetre: { value: 1 },
        ...this.sunUniforms,
      },
      vertexShader: FULL_SCREEN_VERTEX,
      fragmentShader: OCCLUSION_FRAGMENT,
      depthTest: false,
      depthWrite: false,
    });
    return this.materials[`${directions}x${steps}`];
  }

  /** Every level's shaders, compiled now (behind the loading screen) rather than when Auto switches. */
  compile(renderer) {
    const previous = renderer.getRenderTarget();
    renderer.setRenderTarget(this.distances);
    this.distanceQuad.render(renderer);
    renderer.setRenderTarget(this.raw);
    for (const level of Object.values(OCCLUSION.levels)) {
      if (!level) continue;
      this.occlusionQuad.material = this.occlusionMaterial(level);
      this.occlusionQuad.render(renderer);
    }
    this.blurQuad.render(renderer);
    renderer.setRenderTarget(previous);
  }

  setSize(width, height) {
    this.size.set(width, height);
    this.resizeBuffers();
  }

  resizeBuffers() {
    const level = OCCLUSION.levels[this.level];
    // At most one texel per screen pixel (a CSS pixel): on a retina screen that is already a
    // quarter of the frame's pixels, and finer shows no difference in a soft darkening.
    // With the occlusion off they shrink to a pixel, so a lower level gives their memory back (30 MB at full-screen retina).
    const scale = level ? level.scale / Math.max(1, this.pixelRatio) : 0;
    const w = Math.max(1, Math.round(this.size.x * scale));
    const h = Math.max(1, Math.round(this.size.y * scale));
    if (this.raw.width === w && this.raw.height === h) return;
    this.raw.setSize(w, h);
    this.blurred.setSize(w, h);
    this.distances.setSize(w, h);
  }

  /** @param {'best' | 'high' | 'balanced' | 'performance'} level @param {number} pixelRatio */
  setLevel(level, pixelRatio) {
    this.level = level;
    setSunShadowLevel(this.sunShadow, level, this.farShadow);
    this.pixelRatio = pixelRatio;
    this.resizeBuffers();
  }

  /**
   * The cars to shadow the ground under: car.js bodies. A car that is hidden (the train behind the
   * cab in the cab view) is left out.
   * @param {{object: import('three').Object3D, zFrom: number, zTo: number}[]} bodies
   */
  setBodies(bodies) {
    this.bodies = bodies.slice(0, CONTACT.maxCars);
  }

  /** Each shown car's frame as seen from the camera, for CONTACT_GLSL. No allocations. */
  placeBodies() {
    const c = this.composite;
    let n = 0;
    for (const { object, zFrom, zTo } of this.bodies) {
      if (!object.visible) continue;
      c.contactFromView.value[n].copy(object.matrixWorld).invert().multiply(this.camera.matrixWorld);
      c.contactLength.value[n].set(zFrom, zTo);
      n += 1;
    }
    c.contactCars.value = n;
  }

  /** Whether the picture is the driver's: there the sun's shadow fades out close to the camera, outside it does not. */
  set inCab(value) {
    this.sunUniforms.inCab.value = value ? 1 : 0;
  }

  /** Draw the sun's shadow maps when due, and set what the occlusion shader reads of them. */
  placeSun(renderer) {
    const u = this.sunUniforms;
    const caster = this.sunShadow;
    // 0 deep in a tunnel, where no ground in daylight can be seen, and once the sun is down. A low sun's share of the light shrinks with it.
    const inView = PLACE.dayLevels[1] * Math.min(1, PLACE.hour[2] / Math.max(PLACE.hour[0], 0.01));
    // The first drawing makes the maps and the shaders that draw them, 50 to 470 ms: drawn at once, in a
    // tunnel too (where sunShare stays 0), that comes with the loading and not as the train leaves the tunnel.
    // With no sunlit pixel in the picture the maps would be read nowhere; the next drawing makes both cascades anew (drawSunShadow).
    const lit = drawSunShadow(renderer, this.camera, caster, caster.shadow.map ? inView * Number(this.sunInView) : 1, this.ridesTrain);
    u.sunShare.value = lit ? Math.min(1, inView) : 0;
    if (!this.sunInView) caster.userData.stale = true; // the view may have turned meanwhile, which the cascades are fitted to
    if (!lit) return;
    drawFarShadow(renderer, this.camera, this.farShadow);
    u.tFarShadow.value = this.farShadow.shadow.map.depthTexture;
    u.farFromView.value.multiplyMatrices(this.farShadow.shadow.matrix, this.camera.matrixWorld);
    u.inTunnel.value = PLACE.dayLevels[0];
    // A plane's numbers turn with the space they are in: dot(mouth, world point) = dot(mouth * cameraWorld, view point).
    this.worldToView.copy(this.camera.matrixWorld).transpose();
    u.mouthA.value.fromArray(PLACE.mouthA).applyMatrix4(this.worldToView);
    u.mouthB.value.fromArray(PLACE.mouthB).applyMatrix4(this.worldToView);
    const { shadow } = caster;
    u.tSunShadow.value = shadow.map.depthTexture;
    u.sunTexel.value.set(1 / shadow.map.width, 1 / shadow.map.height);
    u.sunBias.value = this.camera.reversedDepth ? -SUN_SHADOW.bias : SUN_SHADOW.bias;
    for (let i = 0; i < 2; i++) {
      u.sunFromView.value[i].multiplyMatrices(shadow.getMatrix(i), this.camera.matrixWorld);
      u.sunCascade.value[i].copy(shadow._cascadeData[i]); // three r187 SunLightShadow: begin, end, fade start
    }
    u.sunUp.value = PLACE.sunToward[1];
    u.sunView.value.copy(this.sunDirection.fromArray(PLACE.sunToward)).transformDirection(this.camera.matrixWorldInverse);
  }

  render(renderer, writeBuffer, readBuffer) {
    const c = this.composite;
    this.placeBodies();
    const level = OCCLUSION.levels[this.level];
    const depth = readBuffer.depthTexture;
    c.tDepth.value = depth;
    const { near, far, reversedDepth } = this.camera;
    c.cameraNearFar.value.set(...(reversedDepth ? [far, near] : [near, far]));
    const e = this.camera.projectionMatrix.elements;
    c.unproject.value.set(1 / e[0], 1 / e[5]);
    c.frameTexel.value.set(1 / this.size.x, 1 / this.size.y);
    const strength = OCCLUSION.strengthBaked + (OCCLUSION.strengthOpen - OCCLUSION.strengthBaked) * this.daylight;
    c.occlusionStrength.value = level && depth ? strength : 0;
    this.wet?.render(renderer, readBuffer, this);
    if (!c.occlusionStrength.value) return;
    this.placeSun(renderer);

    const { width, height } = this.raw;
    const material = this.occlusionMaterial(level);
    material.uniforms.depthTexel.value.set(1 / width, 1 / height);
    material.uniforms.bufferSize.value.set(width, height);
    material.uniforms.pixelsPerMetre.value = 0.5 * height * e[5];
    this.occlusionQuad.material = material;
    const previous = renderer.getRenderTarget();
    renderer.setRenderTarget(this.distances);
    this.distanceQuad.render(renderer);
    renderer.setRenderTarget(this.raw);
    this.occlusionQuad.render(renderer);
    c.tOcclusion.value = this.raw.texture;
    c.occlusionTexel.value.set(1 / width, 1 / height);
    if (c.occlusionShown.value === 6) {
      renderer.setRenderTarget(previous);
      return; // debug: the buffer before its blur (shown as mode 3)
    }
    // Blur across, into the second buffer, then down, back into the first.
    const blur = this.blurQuad.material.uniforms;
    blur.tOcclusion.value = this.raw.texture;
    blur.step.value.set(1 / width, 0);
    renderer.setRenderTarget(this.blurred);
    this.blurQuad.render(renderer);
    blur.tOcclusion.value = this.blurred.texture;
    blur.step.value.set(0, 1 / height);
    renderer.setRenderTarget(this.raw);
    this.blurQuad.render(renderer);
    renderer.setRenderTarget(previous);
    c.tOcclusion.value = this.raw.texture;
    c.occlusionTexel.value.set(1 / width, 1 / height);
  }

  dispose() {
    this.sunShadow.dispose();
    this.farShadow.dispose();
    this.raw.dispose();
    this.blurred.dispose();
    this.distances.dispose();
    this.distanceQuad.material.dispose();
    this.distanceQuad.dispose();
    for (const m of Object.values(this.materials)) m.dispose();
    this.blurQuad.dispose();
    this.occlusionQuad.dispose();
    this.wet?.dispose();
  }
}
